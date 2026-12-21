from django.contrib import admin

from .models import DatosContacto, MensajeContacto


@admin.register(DatosContacto)
class DatosContactoAdmin(admin.ModelAdmin):
    """Registro único: se puede crear si falta, pero no duplicar ni borrar."""

    list_display = ('__str__', 'whatsapp_numero', 'correo_destino')

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not DatosContacto.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.pk = 1  # el mismo registro que lee DatosContacto.load()
        super().save_model(request, obj, form, change)


@admin.register(MensajeContacto)
class MensajeContactoAdmin(admin.ModelAdmin):
    """
    Mensajes del formulario de contacto. Solo se marca "atendido": se responde desde
    el correo o el WhatsApp del negocio. Se pueden eliminar (RGPD).
    """

    list_display = ('creado', 'nombre', 'correo', 'recaptcha', 'copia_enviada', 'atendido')
    list_filter = ('atendido', 'recaptcha')
    search_fields = ('nombre', 'correo')
    date_hierarchy = 'creado'
    fields = (
        'creado', 'nombre', 'correo', 'mensaje', 'usuario',
        'consentimiento_ambito', 'consentimiento_version',
        'recaptcha', 'recaptcha_puntuacion', 'copia_enviada', 'atendido',
    )
    readonly_fields = tuple(campo for campo in fields if campo != 'atendido')

    def has_add_permission(self, request):
        return False
