from django.contrib import admin
from django.forms.models import BaseInlineFormSet

from core.soft_delete_admin import SoftDeleteAdminMixin

from .models import VIDEO_YA_PUBLICADO, Course, Module, Resource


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


class ResourceInline(admin.TabularInline):
    model = Resource
    formset = ResourceInlineFormSet
    extra = 1
    fields = (
        'tipo',
        'order',
        'titulo_es',
        'titulo_en',
        'texto_es',
        'texto_en',
        'video_ref',
        'pdf_ref',
        'is_published',
    )


class ModuleInline(admin.TabularInline):
    model = Module
    extra = 1
    fields = ('order', 'slug', 'titulo_es', 'titulo_en', 'is_published')
    prepopulated_fields = {'slug': ('titulo_es',)}
    show_change_link = True


@admin.register(Course)
class CourseAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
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


@admin.register(Module)
class ModuleAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = ('titulo_es', 'course', 'order', 'is_published')
    list_filter = ('course', 'is_published')
    search_fields = ('titulo_es', 'slug', 'course__titulo_es')
    prepopulated_fields = {'slug': ('titulo_es',)}
    autocomplete_fields = ('course',)
    inlines = [ResourceInline]


@admin.register(Resource)
class ResourceAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = ('titulo_es', 'tipo', 'module', 'order', 'is_published')
    list_filter = ('tipo', 'is_published', 'module__course')
    search_fields = ('titulo_es', 'module__titulo_es')
    autocomplete_fields = ('module',)