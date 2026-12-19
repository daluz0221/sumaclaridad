"""
Borrado lógico: el registro se marca y deja de verse; no se borra de la base.

`objects` oculta los eliminados. `all_objects` los incluye (admin, restore, FKs).
`delete()` marca `deleted_at` y arrastra en cascada los hijos que también usan
este mixin, salvo los modelos con `fuera_de_cascada = True`. `restore()`
recupera el registro y los hijos eliminados en la misma cascada (misma marca
de tiempo).
"""
from django.conf import settings
from django.db import models, transaction
from django.db.models.deletion import CASCADE
from django.utils import timezone


class SoftDeleteQuerySet(models.QuerySet):
    def alive(self):
        return self.filter(deleted_at__isnull=True)

    def dead(self):
        return self.filter(deleted_at__isnull=False)

    def delete(self):
        count = 0
        details = {}
        for obj in list(self):
            n, detalle = obj.delete()
            count += n
            for clave, valor in detalle.items():
                details[clave] = details.get(clave, 0) + valor
        return count, details

    def restore(self):
        restored = 0
        for obj in list(self.dead()):
            obj.restore()
            restored += 1
        return restored

    def hard_delete(self):
        return super().delete()


class SoftDeleteManager(models.Manager):
    def get_queryset(self):
        return self._queryset_class(
            model=self.model, using=self._db, hints=self._hints,
        ).alive()


class AllObjectsManager(models.Manager):
    def get_queryset(self):
        return self._queryset_class(
            model=self.model, using=self._db, hints=self._hints,
        )


SoftDeleteManager = SoftDeleteManager.from_queryset(SoftDeleteQuerySet)
AllObjectsManager = AllObjectsManager.from_queryset(SoftDeleteQuerySet)


class SoftDeleteModel(models.Model):
    deleted_at = models.DateTimeField(
        'eliminado el',
        null=True,
        blank=True,
        db_index=True,
    )
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='eliminado por',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='+',
    )

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        abstract = True
        base_manager_name = 'all_objects'
        default_manager_name = 'objects'

    @property
    def is_deleted(self):
        return self.deleted_at is not None

    def delete(self, using=None, keep_parents=False, deleted_by=None):
        if self.deleted_at is not None:
            return 0, {}
        using = using or self._state.db
        when = timezone.now()
        detalle = {}
        with transaction.atomic(using=using):
            self._soft_delete_cascade(when, deleted_by, using, detalle, set())
        total = sum(detalle.values())
        return total, detalle

    def hard_delete(self, using=None, keep_parents=False):
        return super().delete(using=using, keep_parents=keep_parents)

    def restore(self, using=None):
        if self.deleted_at is None:
            return
        using = using or self._state.db
        stamp = self.deleted_at
        with transaction.atomic(using=using):
            self._restore_cascade(stamp, using, set())

    def _soft_delete_cascade(self, when, deleted_by, using, detalle, seen):
        clave = (self._meta.label, self.pk)
        if clave in seen or self.pk is None:
            return
        seen.add(clave)

        for hijo in self._hijos_cascade(using, vivos=True):
            hijo._soft_delete_cascade(when, deleted_by, using, detalle, seen)

        self.deleted_at = when
        self.deleted_by = deleted_by
        campos = ['deleted_at', 'deleted_by']
        extra = self._campos_al_eliminar()
        campos.extend(extra)
        self.save(using=using, update_fields=campos)
        detalle[self._meta.label] = detalle.get(self._meta.label, 0) + 1
        self._despues_de_eliminar()

    def _restore_cascade(self, stamp, using, seen):
        clave = (self._meta.label, self.pk)
        if clave in seen or self.pk is None:
            return
        seen.add(clave)

        self.deleted_at = None
        self.deleted_by = None
        campos = ['deleted_at', 'deleted_by']
        extra = self._campos_al_restaurar()
        campos.extend(extra)
        self.save(using=using, update_fields=campos)
        self._despues_de_restaurar()

        for hijo in self._hijos_cascade(using, vivos=False, stamp=stamp):
            hijo._restore_cascade(stamp, using, seen)

    def _hijos_cascade(self, using, vivos, stamp=None):
        hijos = []
        for rel in self._meta.related_objects:
            if rel.on_delete is not CASCADE and rel.on_delete != CASCADE:
                continue
            modelo = rel.related_model
            if not issubclass(modelo, SoftDeleteModel):
                continue
            if getattr(modelo, 'fuera_de_cascada', False):
                # El hijo solo se elimina directamente (p. ej. Certificate, SPEC 09).
                continue
            filtro = {rel.field.name: self}
            qs = modelo.all_objects.using(using).filter(**filtro)
            if vivos:
                qs = qs.alive()
            else:
                qs = qs.filter(deleted_at=stamp)
            hijos.extend(qs)
        return hijos

    def _campos_al_eliminar(self):
        return []

    def _campos_al_restaurar(self):
        return []

    def _despues_de_eliminar(self):
        return None

    def _despues_de_restaurar(self):
        return None


def certificado_vivo():
    """Filtro para joins a Certificate: el certificado existe y no está eliminado."""
    return models.Q(certificate__isnull=False, certificate__deleted_at__isnull=True)
