"""
Borrado lógico: el registro se marca y deja de verse; no se borra de la base.

`objects` oculta los eliminados. `all_objects` los incluye (admin, restore, FKs).
`delete()` marca `deleted_at` y arrastra en cascada los hijos que también usan
este mixin, salvo los modelos con `fuera_de_cascada = True`. `restore()`
recupera el registro y los hijos eliminados en la misma cascada (misma marca
de tiempo). Si alguno choca con otro registro activo, no restaura nada y lanza
`OperacionNoPermitida` con los motivos (SPEC 14).
"""
from django.conf import settings
from django.db import models, transaction
from django.db.models.deletion import CASCADE
from django.utils import timezone


CONFLICTO_AL_RESTAURAR = (
    '«{registro}» no se puede restaurar: ya hay otro activo con igual {campos} («{otro}»).'
)


class OperacionNoPermitida(Exception):
    """Borrado o restauración que rompe una regla. El mensaje se muestra en el admin."""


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
            registros = self._cascada_a_restaurar(stamp, using, set())
            motivos = []
            for registro in registros:
                motivos.extend(registro.conflictos_al_restaurar())
            if motivos:
                raise OperacionNoPermitida(' '.join(motivos))
            for registro in registros:
                registro._restaurar_registro(using)

    def conflictos_al_restaurar(self):
        """
        Motivos (texto) por los que este registro no puede volver a estar activo. Vacío = se puede.

        Comprueba las `UniqueConstraint` que solo se aplican a los registros activos.
        """
        motivos = []
        solo_activos = models.Q(deleted_at__isnull=True)
        for restriccion in self._meta.constraints:
            if not isinstance(restriccion, models.UniqueConstraint):
                continue
            if not restriccion.fields or restriccion.condition != solo_activos:
                continue
            campos = [self._meta.get_field(nombre) for nombre in restriccion.fields]
            valores = {campo.attname: getattr(self, campo.attname) for campo in campos}
            if None in valores.values():
                # Para la base de datos, dos NULL no son iguales.
                continue
            otro = (
                type(self).all_objects.using(self._state.db).alive()
                .filter(**valores).exclude(pk=self.pk).first()
            )
            if otro is not None:
                motivos.append(self._mensaje_conflicto(campos, otro))
        return motivos

    def _mensaje_conflicto(self, campos, otro):
        return CONFLICTO_AL_RESTAURAR.format(
            registro=self,
            campos=' y '.join(str(campo.verbose_name) for campo in campos),
            otro=otro,
        )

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

    def _cascada_a_restaurar(self, stamp, using, seen):
        """Este registro y los hijos que vuelven con él, el padre siempre antes que sus hijos."""
        clave = (self._meta.label, self.pk)
        if clave in seen or self.pk is None:
            return []
        seen.add(clave)

        registros = [self]
        for hijo in self._hijos_cascade(using, vivos=False, stamp=stamp):
            registros.extend(hijo._cascada_a_restaurar(stamp, using, seen))
        return registros

    def _restaurar_registro(self, using):
        self.deleted_at = None
        self.deleted_by = None
        campos = ['deleted_at', 'deleted_by']
        extra = self._campos_al_restaurar()
        campos.extend(extra)
        self.save(using=using, update_fields=campos)
        self._despues_de_restaurar()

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
