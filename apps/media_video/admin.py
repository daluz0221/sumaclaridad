from django.contrib import admin
from django.utils.text import Truncator

from .models import Video


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    """SPEC 14 · registro técnico de solo lectura. Los vídeos se suben desde su recurso."""

    list_display = (
        '__str__', 'resource', 'estado', 'progreso', 'borrar_desde', 'ultimo_error_corto',
    )
    list_filter = ('estado',)
    list_select_related = ('resource',)
    search_fields = ('guid', 'nombre_archivo')

    @admin.display(description='último error')
    def ultimo_error_corto(self, obj):
        return Truncator(obj.ultimo_error).chars(80)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
