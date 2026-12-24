import logging
import uuid

from dateutil.relativedelta import relativedelta
from django.conf import settings
from datetime import timedelta

from django.db import models, transaction
from django.db.models import F, Q
from django.utils import timezone

from apps.catalog.i18n import get_content_language
from core.soft_delete import (
    AllObjectsManager,
    SoftDeleteManager,
    SoftDeleteModel,
    SoftDeleteQuerySet,
    certificado_vivo,
)

DIAS_AVISO_CADUCIDAD = 15
HORAS_ENTRE_DESCARGAS = 24

logger = logging.getLogger(__name__)


class EnrollmentQuerySet(SoftDeleteQuerySet):
    def in_effect(self):
        """Regla única de matrícula vigente: acceso activo y sin caducar."""
        return self.filter(active_access=True, expiration_date__gt=timezone.now())

    def expired(self):
        """Complemento de in_effect(): acceso activo cuya fecha de caducidad ya pasó."""
        return self.filter(active_access=True, expiration_date__lte=timezone.now())

    def por_avisar_caducidad(self, dias=DIAS_AVISO_CADUCIDAD):
        """Matrículas vigentes que caducan en `dias` días o menos y aún no avisadas para su fecha actual."""
        limite = timezone.now() + timedelta(days=dias)
        return (
            self.in_effect()
            .filter(expiration_date__lte=limite)
            .filter(
                Q(aviso_caducidad_para__isnull=True)
                | ~Q(aviso_caducidad_para=F('expiration_date'))
            )
            .exclude(user__is_active=False)
            .exclude(user__is_staff=True)
            .exclude(certificado_vivo())
            .exclude(course__is_published=False)
            .select_related('user', 'course')
            .order_by('expiration_date')
        )


class Enrollment(SoftDeleteModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='usuario',
        on_delete=models.CASCADE, related_name='enrollments',
    )
    course = models.ForeignKey(
        'catalog.Course', verbose_name='curso',
        on_delete=models.CASCADE, related_name='enrollments',
    )
    active_access = models.BooleanField(default=False)
    activation_date = models.DateTimeField(blank=True, null=True)
    expiration_date = models.DateTimeField(blank=True, null=True)
    aviso_caducidad_para = models.DateTimeField(
        null=True,
        blank=True,
        help_text='Fecha de caducidad que ya se avisó al alumno. Si se renueva la matrícula, se vuelve a avisar.',
    )

    objects = SoftDeleteManager.from_queryset(EnrollmentQuerySet)()
    all_objects = AllObjectsManager.from_queryset(EnrollmentQuerySet)()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'course'],
                condition=models.Q(deleted_at__isnull=True),
                name='unique_enrollment_user_course'
            )
        ]

    def __str__(self):
        return f'{self.user.name} ({self.user.email}) — {self.course}'

    def calculate_expiration_date(self, since=None):
        """Punto único de verdad para tests y admin."""
        base = since or self.activation_date or timezone.now()
        return base + relativedelta(months=6)

    def _assign_alumno_role(self):

        user = self.user
        if user.role != user.Role.ADMIN:
            user.role = user.Role.ALUMNO
            user.save(update_fields=['role'])

    def activate(self, when=None):
        when = when or timezone.now()
        self.active_access = True
        self.activation_date = when
        self.expiration_date = self.calculate_expiration_date(when)
        super().save()
        self._assign_alumno_role()
        self.ensure_module_completions()
        self.issue_certificate_if_ready()

    def is_in_effect(self):
        """Misma condición que EnrollmentQuerySet.in_effect(), para una instancia."""
        if not self.active_access or not self.expiration_date:
            return False
        return timezone.now() < self.expiration_date

    def deactivate(self):
        self.active_access = False
        self.activation_date = None
        self.expiration_date = None
        super().save()

    def save(self, *args, **kwargs):
        if self.active_access and not self.activation_date:
            self.activation_date = timezone.now()
            self.expiration_date = self.calculate_expiration_date(self.activation_date)
        elif self.active_access and self.activation_date and not self.expiration_date:
            self.expiration_date = self.calculate_expiration_date(self.activation_date)

        previous_active = False
        if self.pk:
            previous_active = (
                Enrollment.all_objects.filter(pk=self.pk)
                .values_list('active_access', flat=True)
                .first()
            ) or False

        super().save(*args, **kwargs)

        if self.active_access and not previous_active:
            self._assign_alumno_role()
            self.ensure_module_completions()
            self.issue_certificate_if_ready()

    def ensure_module_completions(self):
        for module in self.course.modules.all():
            vivo = ModuleCompletion.objects.filter(enrollment=self, module=module).first()
            if vivo is not None:
                continue
            eliminado = (
                ModuleCompletion.all_objects
                .filter(enrollment=self, module=module, deleted_at__isnull=False)
                .order_by('-deleted_at', '-pk')
                .first()
            )
            if eliminado is not None:
                eliminado.restore()
            else:
                ModuleCompletion.objects.create(enrollment=self, module=module)

    def all_modules_approved(self):
        """Todos los módulos publicados del curso, aprobados. Los sin publicar y los eliminados no cuentan."""
        publicados = self.course.modules.filter(is_published=True)
        total = publicados.count()
        if total == 0:
            return False
        approved = self.module_completions.filter(
            estado=ModuleCompletion.Estado.APROBADO,
            module__in=publicados,
        ).count()
        return approved == total

    def issue_certificate_if_ready(self):
        # SPEC 09: un curso eliminado no emite certificados nuevos.
        if self.course.deleted_at is not None:
            return None
        if not self.is_in_effect() or not self.all_modules_approved():
            return None
        existente = Certificate.all_objects.filter(enrollment=self).first()
        if existente is not None:
            if existente.deleted_at:
                existente.restore()
            return existente

        from apps.documents.services import render_certificate_pdf, store_certificate_pdf
        idioma = get_content_language(self.user)
        codigo = uuid.uuid4().hex
        pdf_bytes = render_certificate_pdf(
            name=self.user.name,
            course_title=self.course.localized_titulo(idioma),
            codigo=codigo,
            idioma=idioma,
        )
        s3_key = store_certificate_pdf(pdf_bytes, self.pk, codigo)
        return Certificate.objects.create(
            enrollment=self,
            s3_key=s3_key,
            codigo=codigo,
            idioma=idioma,
            generado_en=timezone.now(),
        )


class ModuleCompletion(SoftDeleteModel):
    class Estado(models.TextChoices):
        PENDIENTE = 'pendiente', 'Pendiente'
        APROBADO = 'aprobado', 'Aprobado'
        RECHAZADO = 'rechazado', 'Rechazado'

    enrollment = models.ForeignKey(
        'Enrollment', verbose_name='matrícula',
        on_delete=models.CASCADE, related_name='module_completions',
    )
    module = models.ForeignKey(
        'catalog.Module', verbose_name='módulo',
        on_delete=models.CASCADE, related_name='completions',
    )
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    aprobado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name='module_approvals', blank=True, null=True)
    fecha_aprobacion = models.DateTimeField(blank=True, null=True)
    notas_admin = models.TextField(blank=True, null=True, default='')

    class Meta:
        verbose_name = 'avance de módulo'
        verbose_name_plural = 'avances de módulo'
        constraints = [
            models.UniqueConstraint(
                fields=['enrollment', 'module'],
                condition=models.Q(deleted_at__isnull=True),
                name='unique_module_completion_enrollment_module'
            ),
        ]

    def __str__(self):
        return (
            f'{self.enrollment.user.name} — {self.module.titulo_es} '
            f'({self.get_estado_display()})'
        )

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.estado == self.Estado.APROBADO:
            self.enrollment.issue_certificate_if_ready()


class Certificate(SoftDeleteModel):
    # SPEC 09: el certificado sigue vivo aunque se elimine su matrícula, su curso o su usuario.
    # Solo se elimina si el admin lo elimina directamente.
    fuera_de_cascada = True

    enrollment = models.OneToOneField(
        Enrollment,
        on_delete=models.CASCADE,
        related_name='certificate',
    )
    idioma = models.CharField(max_length=5, choices=[('es', 'Español'), ('en', 'English')])
    codigo = models.CharField(max_length=255, unique=True)
    generado_en = models.DateTimeField()
    s3_key = models.CharField(max_length=255)
    ultima_descarga = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        help_text='Última descarga del alumno. Hasta 24 horas después no se puede volver a descargar.',
    )

    def __str__(self):
        return self.codigo

    def proxima_descarga(self):
        """SPEC 09: desde cuándo se puede volver a descargar, o None si nunca se descargó."""
        if self.ultima_descarga is None:
            return None
        return self.ultima_descarga + timedelta(hours=HORAS_ENTRE_DESCARGAS)

    def puede_descargar(self, ahora=None):
        """SPEC 09: como máximo una descarga cada HORAS_ENTRE_DESCARGAS horas."""
        proxima = self.proxima_descarga()
        if proxima is None:
            return True
        return (ahora or timezone.now()) >= proxima


def emitir_certificados_del_curso(course_id):
    """
    SPEC 09: emite el certificado a cada matrícula vigente del curso que ya tiene
    aprobados todos los módulos publicados y aún no tiene certificado vivo.

    Se llama al despublicar o eliminar un módulo publicado, después del commit.
    Si el curso está eliminado no hace nada. Si una emisión falla (p. ej. S3),
    se registra en el log y se sigue con las demás.
    """
    from apps.catalog.models import Course

    if not Course.objects.filter(pk=course_id).exists():
        return []

    emitidos = []
    matriculas = (
        Enrollment.objects.in_effect()
        .filter(course_id=course_id)
        .exclude(certificado_vivo())
        .select_related('course', 'user')
    )
    for enrollment in matriculas:
        try:
            with transaction.atomic():
                certificado = enrollment.issue_certificate_if_ready()
        except Exception:
            logger.exception(
                'No se pudo emitir el certificado de la matrícula %s (curso %s).',
                enrollment.pk, course_id,
            )
            continue
        if certificado is not None:
            emitidos.append(certificado)
    return emitidos
