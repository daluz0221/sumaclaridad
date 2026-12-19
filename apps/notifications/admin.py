from django.contrib import admin

from core.soft_delete_admin import SoftDeleteAdminMixin

from .models import SentEmail


@admin.register(SentEmail)
class SentEmailAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = ('enviado_en', 'tipo', 'destinatario', 'asunto', 'exito')
    list_filter = ('tipo', 'exito')
    search_fields = ('destinatario', 'asunto', 'cuerpo')
    readonly_fields = (
        'tipo', 'destinatario', 'asunto', 'cuerpo', 'enviado_en', 'exito', 'error',
        'deleted_at', 'deleted_by',
    )
    ordering = ('-enviado_en',)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
