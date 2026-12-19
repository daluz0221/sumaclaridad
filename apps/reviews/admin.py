from django.contrib import admin
from django.utils import timezone
from django.utils.text import Truncator

from core.soft_delete_admin import SoftDeleteAdminMixin

from .models import Review, ReviewSettings


@admin.register(Review)
class ReviewAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    """Moderación: solo se edita el estado. Las opiniones las crean los alumnos."""

    list_display = ('user', 'extracto', 'estado', 'creada_en', 'revisada_por', 'revisada_en')
    list_filter = ('estado',)
    list_select_related = ('user', 'revisada_por')
    search_fields = ('user__email', 'user__name')
    fields = ('user', 'texto', 'estado', 'creada_en', 'revisada_por', 'revisada_en')
    readonly_fields = ('user', 'texto', 'creada_en', 'revisada_por', 'revisada_en')
    actions = ('aprobar', 'rechazar')

    @admin.display(description='Texto')
    def extracto(self, obj):
        return Truncator(obj.texto).chars(60)

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        if 'estado' in form.changed_data:
            obj.revisada_por = request.user
            obj.revisada_en = timezone.now()
        super().save_model(request, obj, form, change)

    def _revisar(self, request, queryset, estado):
        """Las que ya están en ese estado no se tocan: conservan quién y cuándo las revisó."""
        return queryset.exclude(estado=estado).update(
            estado=estado,
            revisada_por=request.user,
            revisada_en=timezone.now(),
        )

    @admin.action(description='Aprobar opiniones seleccionadas', permissions=['change'])
    def aprobar(self, request, queryset):
        total = self._revisar(request, queryset, Review.Estado.APROBADA)
        self.message_user(request, f'{total} opinión(es) aprobada(s).')

    @admin.action(description='Rechazar opiniones seleccionadas', permissions=['change'])
    def rechazar(self, request, queryset):
        total = self._revisar(request, queryset, Review.Estado.RECHAZADA)
        self.message_user(request, f'{total} opinión(es) rechazada(s).')


@admin.register(ReviewSettings)
class ReviewSettingsAdmin(admin.ModelAdmin):
    """Registro único: se puede crear si falta, pero no duplicar ni borrar."""

    list_display = ('__str__', 'quien_puede_opinar')

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not ReviewSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.pk = 1  # el mismo registro que lee ReviewSettings.load()
        super().save_model(request, obj, form, change)
