from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.utils.translation import gettext_lazy as _

from core.soft_delete_admin import SoftDeleteAdminMixin

from .models import ConsentimientoAceptado, User

CAMPOS_CONSENTIMIENTO = ('ambito', 'version', 'aceptado_en', 'origen')


class SoloLecturaMixin:
    """SPEC 10: el historial de consentimientos es un registro legal; nadie lo añade, cambia ni elimina."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ConsentimientoAceptadoInline(SoloLecturaMixin, admin.TabularInline):
    model = ConsentimientoAceptado
    fields = CAMPOS_CONSENTIMIENTO
    readonly_fields = CAMPOS_CONSENTIMIENTO
    extra = 0
    can_delete = False
    verbose_name_plural = 'Historial de consentimientos'


@admin.register(ConsentimientoAceptado)
class ConsentimientoAceptadoAdmin(SoloLecturaMixin, admin.ModelAdmin):
    list_display = ('user', 'ambito', 'version', 'aceptado_en', 'origen')
    list_filter = ('ambito', 'origen')
    search_fields = ('user__email', 'user__name')
    list_select_related = ('user',)
    date_hierarchy = 'aceptado_en'
    fields = ('user',) + CAMPOS_CONSENTIMIENTO
    readonly_fields = fields


@admin.register(User)
class UserAdmin(SoftDeleteAdminMixin, DjangoUserAdmin):
    inlines = [ConsentimientoAceptadoInline]
    ordering = ('-date_joined',)
    list_display = (
        'email',
        'name',
        'phone',
        'is_staff',
        'is_active',
        'date_joined',
        'accepted_consent',
    )
    list_filter = ('role', 'is_staff', 'is_active', 'prefer_language', 'accepted_consent')
    search_fields = ('email', 'name', 'phone', 'company', 'profession')

    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        (_('Perfil'), {
            'fields': (
                'name',
                'phone',
                'position',
                'company',
                'profession',
                'prefer_language',
                'role',
            ),
        }),
        (_('Consentimiento'), {
            'fields': ('accepted_consent', 'consent_date', 'consent_scope', 'consent_version'),
        }),
        (_('Permisos'), {
            'fields': (
                'is_active',
                'is_staff',
                'is_superuser',
                'groups',
                'user_permissions',
            ),
        }),
        (_('Fechas'), {
            'fields': ('last_login', 'date_joined'),
        }),
    )
    add_fieldsets = (
        (None, {
             'classes': ('wide',),
            'fields': (
                'email',
                'name',
                'phone',
                'position',
                'password1',
                'password2',
                'is_staff',
                'is_superuser',
                'role',
            ),
        })
    )
    readonly_fields = (
        'consent_date',
        'consent_scope',
        'consent_version',
        'date_joined',
        'last_login',
    )
    filter_horizontal = ('groups', 'user_permissions')

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.pk == request.user.pk:
            return False
        return super().has_delete_permission(request, obj)

    def delete_model(self, request, obj):
        if obj.pk == request.user.pk:
            self.message_user(request, 'No puedes eliminar tu propia cuenta.', messages.ERROR)
            return
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        queryset = queryset.exclude(pk=request.user.pk)
        super().delete_queryset(request, queryset)
