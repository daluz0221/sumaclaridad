from django.conf import settings
from django.db import models

from core.soft_delete import (
    AllObjectsManager,
    SoftDeleteManager,
    SoftDeleteModel,
    SoftDeleteQuerySet,
)


class ReviewQuerySet(SoftDeleteQuerySet):
    def pendientes(self):
        return self.filter(estado=Review.Estado.PENDIENTE)

    def aprobadas(self):
        return self.filter(estado=Review.Estado.APROBADA)

    def para_home(self):
        """
        La última opinión aprobada de cada usuario activo (por creada_en),
        de la revisión más reciente a la más antigua.
        """
        ultima_aprobada = (
            Review.objects.aprobadas()
            .filter(user=models.OuterRef('user'))
            .order_by('-creada_en', '-pk')
            .values('pk')[:1]
        )
        return (
            self.aprobadas()
            .filter(
                user__is_active=True,
                user__deleted_at__isnull=True,
                pk=models.Subquery(ultima_aprobada),
            )
            .select_related('user')
            .order_by(models.F('revisada_en').desc(nulls_last=True), '-pk')
        )


class Review(SoftDeleteModel):
    """Opinión de un usuario sobre la plataforma. Se publica solo si el equipo la aprueba."""

    class Estado(models.TextChoices):
        PENDIENTE = 'pendiente', 'Pendiente'
        APROBADA = 'aprobada', 'Aprobada'
        RECHAZADA = 'rechazada', 'Rechazada'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reviews',
    )
    texto = models.TextField()
    estado = models.CharField(
        max_length=10,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
        db_index=True,
    )
    creada_en = models.DateTimeField(auto_now_add=True)
    revisada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='+',
    )
    revisada_en = models.DateTimeField(null=True, blank=True)

    objects = SoftDeleteManager.from_queryset(ReviewQuerySet)()
    all_objects = AllObjectsManager.from_queryset(ReviewQuerySet)()

    class Meta:
        ordering = ['-creada_en']
        verbose_name = 'opinión'
        verbose_name_plural = 'opiniones'

    def __str__(self):
        return f'{self.user} · {self.get_estado_display()}'


class ReviewSettings(models.Model):
    """Configuración de opiniones. Un único registro (pk=1)."""

    class QuienPuedeOpinar(models.TextChoices):
        REGISTRADOS = 'registrados', 'Cualquier usuario registrado'
        MATRICULA_ACTIVADA = 'matricula_activada', 'Matrícula activada (vigente o caducada)'
        MATRICULA_VIGENTE = 'matricula_vigente', 'Solo matrícula vigente'
        CURSO_TERMINADO = 'curso_terminado', 'Curso terminado (con certificado emitido)'

    quien_puede_opinar = models.CharField(
        max_length=20,
        choices=QuienPuedeOpinar.choices,
        default=QuienPuedeOpinar.MATRICULA_ACTIVADA,
    )

    class Meta:
        verbose_name = 'configuración de opiniones'
        verbose_name_plural = 'configuración de opiniones'

    def __str__(self):
        return 'Configuración de opiniones'

    @classmethod
    def load(cls):
        """Devuelve el único registro y lo crea con los valores por defecto si no existe."""
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
