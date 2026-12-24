"""Admin de modelos con borrado lógico: oculta eliminados, permite restaurarlos."""
from django.contrib import admin, messages
from django.db import IntegrityError
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from core.soft_delete import OperacionNoPermitida

RESTAURAR_CHOCA = '{registro}: no se puede restaurar porque choca con otro registro activo.'


class EliminadoFilter(admin.SimpleListFilter):
    title = 'eliminado'
    parameter_name = 'eliminado'

    def lookups(self, request, model_admin):
        return (
            ('no', 'Activos'),
            ('si', 'Eliminados'),
            ('todos', 'Todos'),
        )

    def queryset(self, request, queryset):
        if self.value() == 'si':
            return queryset.filter(deleted_at__isnull=False)
        if self.value() == 'todos':
            return queryset
        return queryset.filter(deleted_at__isnull=True)

    def choices(self, changelist):
        # Sin parámetro, el listado muestra solo los activos.
        valor = self.value() or 'no'
        for lookup, title in self.lookup_choices:
            yield {
                'selected': valor == lookup,
                'query_string': changelist.get_query_string({self.parameter_name: lookup}),
                'display': title,
            }


class SoftDeleteAdminMixin:
    """
    El listado usa `all_objects` y el filtro «eliminado».
    Borrar marca el registro; la acción Restaurar lo recupera.
    """

    def get_queryset(self, request):
        qs = self.model.all_objects.all()
        url_name = getattr(getattr(request, 'resolver_match', None), 'url_name', '') or ''
        if url_name.endswith('_changelist') or url_name.endswith('_autocomplete'):
            if url_name.endswith('_autocomplete'):
                qs = qs.filter(deleted_at__isnull=True)
        elif not any(url_name.endswith(sufijo) for sufijo in ('_change', '_delete', '_history')):
            qs = qs.filter(deleted_at__isnull=True)
        ordering = self.get_ordering(request)
        if ordering:
            qs = qs.order_by(*ordering)
        return qs

    def get_list_filter(self, request):
        filtros = list(super().get_list_filter(request))
        if EliminadoFilter not in filtros:
            filtros.append(EliminadoFilter)
        return filtros

    def get_list_display(self, request):
        columnas = list(super().get_list_display(request))
        if 'deleted_at' not in columnas:
            columnas.append('deleted_at')
        return columnas

    def get_readonly_fields(self, request, obj=None):
        campos = list(super().get_readonly_fields(request, obj))
        for nombre in ('deleted_at', 'deleted_by'):
            if nombre not in campos:
                campos.append(nombre)
        return campos

    def get_actions(self, request):
        acciones = super().get_actions(request)
        acciones['restaurar_seleccionados'] = (
            self.__class__.restaurar_seleccionados,
            'restaurar_seleccionados',
            'Restaurar seleccionados',
        )
        return acciones

    def has_change_permission(self, request, obj=None):
        if obj is not None and getattr(obj, 'deleted_at', None):
            return False
        return super().has_change_permission(request, obj)

    def delete_model(self, request, obj):
        obj.delete(deleted_by=request.user)

    def delete_queryset(self, request, queryset):
        for obj in queryset:
            obj.delete(deleted_by=request.user)

    def get_deleted_objects(self, objs, request):
        """El aviso de confirmación lista el objeto y lo que se marcará en cascada."""
        from django.contrib.admin.utils import NestedObjects
        from django.db import router

        collector = NestedObjects(using=router.db_for_write(self.model))
        collector.collect(objs)
        # NestedObjects recorre CASCADE físico; para el aviso basta con nombrar
        # cada objeto elegido. La cascada real la hace SoftDeleteModel.delete().
        def _nombre(obj):
            return f'{obj._meta.verbose_name}: {obj}'

        nested = [_nombre(obj) for obj in objs]
        model_count = {self.model._meta.verbose_name_plural: len(objs)}
        # Lo que no se puede eliminar va en `protected`: Django muestra la pantalla
        # «no se puede eliminar» en la ficha y en la acción masiva, sin error 500.
        protected = self.motivos_no_eliminable(list(objs))
        return nested, model_count, set(), protected

    def motivos_no_eliminable(self, objs):
        """Motivos (texto) por los que alguno de `objs` no se puede eliminar. Vacío = se puede."""
        return []

    @admin.action(description='Restaurar seleccionados', permissions=['delete'])
    def restaurar_seleccionados(self, request, queryset):
        total = 0
        for obj in queryset:
            if obj.deleted_at:
                try:
                    obj.restore()
                except OperacionNoPermitida as error:
                    self.message_user(request, f'{obj}: {error}', messages.ERROR)
                    continue
                except IntegrityError:
                    # Otra persona creó el registro entre la comprobación y el guardado.
                    self.message_user(
                        request, RESTAURAR_CHOCA.format(registro=obj), messages.ERROR,
                    )
                    continue
                total += 1
        self.message_user(request, f'{total} registro(s) restaurado(s).', messages.SUCCESS)

    def response_delete(self, request, obj_display, obj_id):
        self.message_user(
            request,
            _('«%(name)s» se eliminó. Puedes restaurarlo desde el filtro «Eliminados».') % {
                'name': obj_display,
            },
            messages.SUCCESS,
        )
        return HttpResponseRedirect(
            reverse(
                f'admin:{self.model._meta.app_label}_{self.model._meta.model_name}_changelist',
            )
        )
