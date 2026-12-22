from django import forms
from django.contrib import admin
from django.db import models

from apps.documents.imagenes import ImagenWebPField

from core.soft_delete_admin import SoftDeleteAdminMixin

from .models import (
    FaqItem,
    HomeFact,
    HomeHeroFact,
    HomePage,
    HomeStep,
    LegalDocument,
    LegalSection,
)
from .services import curso_de_la_home

AYUDA_MARCADORES = (
    'En cualquier texto de esta página puedes usar dos ayudas para que las cifras '
    'coincidan siempre con los módulos publicados del curso. '
    '1) {modulos} se cambia por el número de módulos: «Los {modulos} módulos» → «Los 6 módulos». '
    '2) [con uno|con varios] elige el texto según haya un módulo o varios: '
    '«[El módulo|Los {modulos} módulos]» → «El módulo» o «Los 6 módulos».'
)


class MaximoCuatroInline(admin.TabularInline):
    """Lista con máximo: la maqueta la reparte en 4 columnas."""

    extra = 0
    max_num = 4

    def get_formset(self, request, obj=None, **kwargs):
        # max_num solo quita el botón de añadir; validate_max impide guardar de más.
        kwargs['validate_max'] = True
        return super().get_formset(request, obj, **kwargs)


class HomeHeroFactInline(MaximoCuatroInline):
    model = HomeHeroFact
    verbose_name_plural = 'Datos de la portada (máximo 4: con más se rompe el diseño)'


class HomeFactInline(MaximoCuatroInline):
    model = HomeFact
    verbose_name_plural = 'Datos del curso (máximo 4: con más se rompe el diseño)'


class HomeStepInline(MaximoCuatroInline):
    model = HomeStep
    verbose_name_plural = 'Pasos (máximo 4: con más se rompe el diseño)'


class FaqItemInline(admin.StackedInline):
    model = FaqItem
    extra = 0
    verbose_name_plural = 'Preguntas frecuentes (sin máximo)'


@admin.register(HomePage)
class HomePageAdmin(admin.ModelAdmin):
    """Registro único: se puede crear si falta, pero no duplicar ni borrar."""

    formfield_overrides = {models.ImageField: {'form_class': ImagenWebPField}}

    fieldsets = (
        ('Curso', {
            'description': AYUDA_MARCADORES,
            'fields': ('curso_destacado',),
        }),
        ('1. Portada', {
            'fields': (
                'hero_titulo_inicio_es',
                'hero_titulo_destacado_es',
                'hero_texto_es',
                'hero_imagen',
            ),
        }),
        ('2. Para quién es', {
            'fields': (
                'curso_antetitulo_es',
                'curso_titulo_es',
                'curso_texto_es',
                'curso_imagen',
                'curso_imagen_alt_es',
                'curso_dato_ancho_es',
            ),
        }),
        ('3. Cómo funciona', {
            'fields': ('pasos_titulo_es', 'pasos_texto_es'),
        }),
        ('4. Índice de módulos', {
            'fields': (
                'modulos_titulo_es',
                'modulos_texto_es',
                'modulos_resumen_comun_es',
                'modulos_nota_anonimo_es',
                'modulos_nota_sin_acceso_es',
            ),
        }),
        ('5. Opiniones', {
            'fields': ('mostrar_opiniones', 'opiniones_antetitulo_es', 'opiniones_titulo_es'),
        }),
        ('6. Preguntas frecuentes', {
            'fields': ('faq_antetitulo_es', 'faq_titulo_es'),
        }),
        ('7. Cierre', {
            'fields': (
                'cierre_titulo_inicio_es',
                'cierre_titulo_destacado_es',
                'cierre_imagen',
            ),
        }),
    )
    inlines = [HomeHeroFactInline, HomeFactInline, HomeStepInline, FaqItemInline]

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not HomePage.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.pk = 1  # el mismo registro que lee HomePage.load()
        super().save_model(request, obj, form, change)

    def get_form(self, request, obj=None, change=False, **kwargs):
        form = super().get_form(request, obj, change=change, **kwargs)
        field = form.base_fields.get('curso_destacado')
        if field:  # con permiso de solo lectura el campo no está en el formulario
            field.help_text = self._ayuda_curso(obj)
        return form

    @staticmethod
    def _ayuda_curso(obj):
        regla = 'Solo se muestra un curso publicado que tenga al menos un módulo publicado.'
        curso = curso_de_la_home(obj or HomePage())
        if curso is None:
            return f'{regla} Ahora no hay ninguno: la página de inicio sale sin índice de módulos.'
        if obj and obj.curso_destacado_id == curso.pk:
            return regla
        motivo = (
            'El curso elegido no se puede mostrar'
            if obj and obj.curso_destacado_id
            else 'No hay curso elegido'
        )
        return f'{regla} {motivo}: ahora se está usando «{curso.titulo_es}».'


class LegalSectionFormSet(forms.BaseInlineFormSet):
    """Publicar exige fecha de vigencia y al menos una sección que no se borre (SPEC 05b, 3.5)."""

    MENSAJE = 'Para publicar, indica la fecha de vigencia y añade al menos una sección.'

    def clean(self):
        super().clean()
        documento = self.instance  # ya lleva los valores enviados en el formulario principal
        if not documento.publicado:
            return
        secciones = [
            form for form in self.forms
            if form.cleaned_data and not form.cleaned_data.get('DELETE')
        ]
        if not documento.vigente_desde or not secciones:
            raise forms.ValidationError(self.MENSAJE)


class LegalSectionInline(admin.StackedInline):
    model = LegalSection
    formset = LegalSectionFormSet
    fields = ('orden', 'titulo_es', 'cuerpo_es')
    extra = 0
    verbose_name_plural = 'Secciones (se numeran solas, por orden)'


@admin.register(LegalDocument)
class LegalDocumentAdmin(admin.ModelAdmin):
    """Seis documentos fijos, creados por migración: se editan, no se añaden ni se borran."""

    list_display = ('documento', 'ambito', 'publicado', 'vigente_desde', 'actualizado_en')
    fields = ('documento', 'ambito', 'publicado', 'vigente_desde', 'correo_contacto', 'actualizado_en')
    readonly_fields = ('documento', 'ambito', 'actualizado_en')
    inlines = [LegalSectionInline]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ContenidoHomeAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    """Pantalla auxiliar para restaurar datos, pasos o preguntas eliminados."""

    list_display = ('__str__', 'order')
    ordering = ('order', 'id')
    readonly_fields = ('home',)

    def has_add_permission(self, request):
        return False

    def has_module_permission(self, request):
        return request.user.is_superuser


@admin.register(HomeHeroFact)
class HomeHeroFactAdmin(ContenidoHomeAdmin):
    pass


@admin.register(HomeFact)
class HomeFactAdmin(ContenidoHomeAdmin):
    pass


@admin.register(HomeStep)
class HomeStepAdmin(ContenidoHomeAdmin):
    pass


@admin.register(FaqItem)
class FaqItemAdmin(ContenidoHomeAdmin):
    list_display = ('pregunta_es', 'order', 'activa', 'mostrar_en_home')
    search_fields = ('pregunta_es',)


@admin.register(LegalSection)
class LegalSectionAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = ('titulo_es', 'documento', 'orden')
    list_filter = ('documento',)
    search_fields = ('titulo_es', 'cuerpo_es')
    readonly_fields = ('documento',)

    def has_add_permission(self, request):
        return False

    def has_module_permission(self, request):
        return request.user.is_superuser

