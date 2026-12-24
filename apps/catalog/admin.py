from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import models
from django.forms.models import BaseInlineFormSet
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.html import format_html

from apps.documents.imagenes import ImagenWebPField
from apps.documents.models import SubidaPendiente
from apps.documents.services import is_s3_pdf_key
from apps.media_video.models import DIAS_RESTAURABLE
from apps.media_video.services import contar_videos
from core.soft_delete_admin import SoftDeleteAdminMixin

from .forms import ResourceAdminForm
from .models import (
    CURSO_CON_MATRICULAS,
    CURSO_SIN_MODULOS,
    ULTIMO_MODULO_PUBLICADO,
    VIDEO_YA_PUBLICADO,
    Course,
    Module,
    Resource,
)
from .video_admin import EstadoVideoMixin, SubidaVideoMixin


class ResourceInlineFormSet(BaseInlineFormSet):
    """Un solo vídeo publicado por módulo, mirando todas las filas del formulario.

    Resource.clean() no ve las filas nuevas sin guardar ni los cambios de otras
    filas (p. ej. desactivar el vídeo actual y publicar otro en el mismo envío).
    """

    def _construct_form(self, i, **kwargs):
        form = super()._construct_form(i, **kwargs)
        form.instance._video_rule_in_formset = True
        return form

    def clean(self):
        super().clean()
        if any(self.errors):
            return

        pks_en_formulario = {f.instance.pk for f in self.forms if f.instance.pk}
        publicados = []  # (titulo, formulario o None si no está en el formulario)
        if self.instance.pk:
            fuera = Resource.objects.filter(
                module=self.instance, tipo=Resource.Tipo.VIDEO, is_published=True,
            ).exclude(pk__in=pks_en_formulario)
            publicados += [(r.titulo_es, None) for r in fuera]

        ya_publicados, nuevos = [], []
        for form in self.forms:
            data = getattr(form, 'cleaned_data', None)
            if not data or self._should_delete_form(form):
                continue
            if data.get('tipo') != Resource.Tipo.VIDEO or not data.get('is_published'):
                continue
            destino = ya_publicados if form.instance.was_published_video() else nuevos
            destino.append((data.get('titulo_es', ''), form))
        publicados += ya_publicados + nuevos

        if len(publicados) < 2:
            return
        actual, primero = publicados[0]
        for _titulo, form in nuevos:
            if form is not primero:
                form.add_error('is_published', VIDEO_YA_PUBLICADO.format(titulo=actual))


class EstadoPdfMixin:
    """SPEC 12 · columna de solo lectura con el estado del PDF y el enlace "Ver PDF"."""

    @admin.display(description='PDF')
    def estado_pdf(self, obj):
        if obj is None or not is_s3_pdf_key(obj.pdf_ref):
            return 'Sin PDF'
        estado = 'PDF subido'
        if SubidaPendiente.esta_pendiente(obj.pdf_ref):
            estado = 'PDF subido (pendiente de subir a S3)'
        if not obj.pk:
            return estado
        url = reverse('curso:pdf_download', kwargs={
            'course_slug': obj.module.course.slug,
            'module_slug': obj.module.slug,
            'resource_id': obj.pk,
        })
        return format_html('{} · <a href="{}" target="_blank" rel="noopener">Ver PDF</a>', estado, url)


class ResourceInline(EstadoPdfMixin, EstadoVideoMixin, admin.TabularInline):
    model = Resource
    form = ResourceAdminForm
    formset = ResourceInlineFormSet
    extra = 1
    fields = (
        'tipo',
        'order',
        'titulo_es',
        'titulo_en',
        'texto_es',
        'texto_en',
        'estado_video',
        'archivo_pdf',
        'estado_pdf',
        'is_published',
    )
    readonly_fields = ('estado_pdf', 'estado_video')


class ModuleInlineFormSet(BaseInlineFormSet):
    """SPEC 09: un curso publicado tiene al menos un módulo publicado, mirando todas las filas del envío.

    Cuenta altas, bajas, cambios de is_published y filas marcadas para borrar.
    self.instance es el curso con los valores enviados en el mismo formulario.
    """

    def _construct_form(self, i, **kwargs):
        form = super()._construct_form(i, **kwargs)
        form.instance._publicacion_en_formset = True
        return form

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        course = self.instance
        if not course.is_published:
            return

        pks_en_formulario = {f.instance.pk for f in self.forms if f.instance.pk}
        publicados = 0
        if course.pk:
            publicados += (
                Module.objects.filter(course=course, is_published=True)
                .exclude(pk__in=pks_en_formulario)
                .count()
            )
        for form in self.forms:
            data = getattr(form, 'cleaned_data', None)
            if not data or self._should_delete_form(form):
                continue
            if data.get('is_published'):
                publicados += 1
        if publicados:
            return

        estaba_publicado = bool(course.pk) and Course.all_objects.filter(
            pk=course.pk, is_published=True,
        ).exists()
        raise ValidationError(ULTIMO_MODULO_PUBLICADO if estaba_publicado else CURSO_SIN_MODULOS)


class ModuleInline(admin.TabularInline):
    model = Module
    formset = ModuleInlineFormSet
    extra = 1
    fields = ('order', 'slug', 'titulo_es', 'titulo_en', 'is_published')
    prepopulated_fields = {'slug': ('titulo_es',)}
    show_change_link = True


class AvisoVideosMixin:
    """SPEC 14 · la confirmación de eliminar avisa de los vídeos que se borrarán de Bunny.

    El texto lo muestran las plantillas de `templates/admin/catalog/`.
    """

    def recursos_que_se_eliminan(self, objs):
        raise NotImplementedError

    def aviso_videos(self, objs):
        total = contar_videos(self.recursos_que_se_eliminan(objs))
        if not total:
            return ''
        return (
            f'{total} vídeo(s) se borrarán de Bunny dentro de {DIAS_RESTAURABLE} días. '
            'Hasta entonces puedes restaurarlos.'
        )

    def render_delete_form(self, request, context):
        context['aviso_videos'] = self.aviso_videos([context['object']])
        return super().render_delete_form(request, context)

    def response_action(self, request, queryset):
        response = super().response_action(request, queryset)
        # La confirmación de «Eliminar seleccionados»; aún no se ha pintado.
        if isinstance(response, TemplateResponse) and 'deletable_objects' in response.context_data:
            response.context_data['aviso_videos'] = self.aviso_videos(
                list(response.context_data['queryset']),
            )
        return response


@admin.register(Course)
class CourseAdmin(AvisoVideosMixin, SoftDeleteAdminMixin, admin.ModelAdmin):
    formfield_overrides = {models.ImageField: {'form_class': ImagenWebPField}}
    list_display = ('titulo_es', 'slug', 'is_published')
    list_filter = ('is_published',)
    search_fields = ('titulo_es', 'titulo_en', 'slug')
    prepopulated_fields = {'slug': ('titulo_es',)}
    fields = (
        'slug',
        'titulo_es',
        'titulo_en',
        'descripcion_es',
        'descripcion_en',
        'image',
        'is_published',
    )
    inlines = [ModuleInline]

    def recursos_que_se_eliminan(self, objs):
        return Resource.objects.filter(module__course__in=objs, module__deleted_at__isnull=True)

    def motivos_no_eliminable(self, objs):
        motivos = []
        for course in objs:
            vigentes = course.matriculas_vigentes()
            if vigentes:
                motivos.append(f'{course}: {CURSO_CON_MATRICULAS.format(n=vigentes)}')
        return motivos


@admin.register(Module)
class ModuleAdmin(AvisoVideosMixin, SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = ('titulo_es', 'course', 'order', 'is_published')
    list_filter = ('course', 'is_published')
    search_fields = ('titulo_es', 'slug', 'course__titulo_es')
    prepopulated_fields = {'slug': ('titulo_es',)}
    autocomplete_fields = ('course',)
    inlines = [ResourceInline]

    def recursos_que_se_eliminan(self, objs):
        return Resource.objects.filter(module__in=objs)

    def motivos_no_eliminable(self, objs):
        """El último módulo publicado de un curso publicado, contando todos los elegidos a la vez."""
        elegidos = {}
        for module in objs:
            if module.is_published and module.deleted_at is None:
                elegidos.setdefault(module.course_id, []).append(module)
        motivos = []
        for course_id, modules in elegidos.items():
            course = modules[0].course
            if not course.is_published:
                continue
            quedan = (
                Module.objects.filter(course_id=course_id, is_published=True)
                .exclude(pk__in=[m.pk for m in modules])
                .exists()
            )
            if not quedan:
                motivos.extend(f'{m}: {ULTIMO_MODULO_PUBLICADO}' for m in modules)
        return motivos


@admin.register(Resource)
class ResourceAdmin(
    EstadoPdfMixin, SubidaVideoMixin, AvisoVideosMixin, SoftDeleteAdminMixin, admin.ModelAdmin,
):
    form = ResourceAdminForm
    list_display = ('titulo_es', 'tipo', 'module', 'order', 'is_published')
    list_filter = ('tipo', 'is_published', 'module__course')
    search_fields = ('titulo_es', 'module__titulo_es')
    autocomplete_fields = ('module',)
    fields = (
        'module',
        'tipo',
        'order',
        'titulo_es',
        'titulo_en',
        'texto_es',
        'texto_en',
        'panel_video',
        'archivo_pdf',
        'estado_pdf',
        'is_published',
    )
    readonly_fields = ('estado_pdf', 'panel_video')

    def recursos_que_se_eliminan(self, objs):
        return Resource.objects.filter(pk__in=[obj.pk for obj in objs])
