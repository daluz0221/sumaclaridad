from django.contrib import admin, messages
from django.utils import timezone
from django.utils.text import Truncator

from .models import SubidaPendiente
from .storage import FaltaCopiaLocal, subir_pendiente


@admin.register(SubidaPendiente)
class SubidaPendienteAdmin(admin.ModelAdmin):
    """
    SPEC 12 · archivos que no se pudieron guardar en S3. Registro técnico de solo
    lectura: no se añade, y solo se borra lo ya subido (borrar una pendiente o
    agotada dejaría la referencia sin archivo).
    """

    list_display = ('key', 'destino', 'estado', 'intentos', 'ultimo_intento', 'ultimo_error_corto')
    list_filter = ('estado', 'destino')
    search_fields = ('key',)
    fields = (
        'key', 'destino', 'content_type', 'estado', 'intentos', 'ultimo_error',
        'creada', 'ultimo_intento', 'subida_en',
    )
    readonly_fields = fields
    actions = ['reintentar_ahora']

    @admin.display(description='último error')
    def ultimo_error_corto(self, obj):
        return Truncator(obj.ultimo_error).chars(80)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.estado != SubidaPendiente.Estado.SUBIDA:
            return False
        return super().has_delete_permission(request, obj)

    def get_actions(self, request):
        # La acción "eliminar seleccionados" se saltaría la regla de has_delete_permission(obj).
        actions = super().get_actions(request)
        actions.pop('delete_selected', None)
        return actions

    @admin.action(description='Reintentar ahora')
    def reintentar_ahora(self, request, queryset):
        """
        Un intento en el momento. Si falla, vuelve a `pendiente` con un ciclo nuevo
        de reintentos (intentos a 0).
        """
        subidas = fallidas = 0
        reintentables = queryset.filter(
            estado__in=[SubidaPendiente.Estado.PENDIENTE, SubidaPendiente.Estado.AGOTADA],
            destino=SubidaPendiente.Destino.PRIVADO,
        )
        for subida in reintentables:
            subida.ultimo_intento = timezone.now()
            try:
                subir_pendiente(subida)
            except FaltaCopiaLocal:
                fallidas += 1
            except Exception:
                subida.estado = SubidaPendiente.Estado.PENDIENTE
                subida.intentos = 0
                subida.save()
                fallidas += 1
            else:
                subidas += 1

        if subidas:
            self.message_user(request, f'Subidas a S3: {subidas}.', messages.SUCCESS)
        if fallidas:
            self.message_user(
                request,
                f'No se pudieron subir: {fallidas}. Revisa el último error de cada una.',
                messages.ERROR,
            )
        if not subidas and not fallidas:
            self.message_user(request, 'Ninguna de las seleccionadas está pendiente.', messages.WARNING)
