from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models
from django.utils import timezone

from apps.pages.legal import AMBITOS
from core.soft_delete import SoftDeleteModel

from .managers import UserAllManager, UserManager

# Create your models here.


class User(SoftDeleteModel, AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        VISITANT = 'visitant', 'Visitante'
        ALUMNO = 'alumno', 'Alumno'
        ADMIN = 'admin', 'Administrador'

    class Idioma(models.TextChoices):
        ES = 'es', 'Español'
        EN = 'en', 'English'

    email = models.EmailField(unique=True)
    name = models.CharField(max_length=255)
    phone = models.CharField(max_length=30)
    position = models.CharField(max_length=255)
    company = models.CharField(max_length=255, blank=True, null=True)
    profession = models.CharField(max_length=255, blank=True, null=True)    
    prefer_language = models.CharField(max_length=5, choices=Idioma.choices, default=Idioma.ES)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.VISITANT)
    accepted_consent = models.BooleanField(default=False)
    consent_date = models.DateTimeField(blank=True, null=True)
    # SPEC 05b: qué texto de consentimiento aceptó. '' y None = anterior a la SPEC 05b.
    consent_scope = models.CharField(max_length=10, choices=AMBITOS, blank=True)
    # vigente_desde del texto aceptado; None = no estaba publicado al registrarse.
    consent_version = models.DateField(null=True, blank=True)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()
    all_objects = UserAllManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name', 'phone', 'position']

    def __str__(self):
        return self.email

    def accept_consent(self):
        self.accepted_consent = True
        self.consent_date = timezone.now()
        self.save()

    def reject_consent(self):
        self.accepted_consent = False
        self.consent_date = None
        self.save()

    def is_admin(self):
        return self.role == self.Role.ADMIN

    def _campos_al_eliminar(self):
        self.is_active = False
        return ['is_active']

    def _campos_al_restaurar(self):
        self.is_active = True
        return ['is_active']


class ConsentimientoAceptado(models.Model):
    """
    SPEC 10 · historial de aceptaciones del consentimiento: quién aceptó qué versión y cuándo.

    Es un registro legal (RGPD): no usa el borrado lógico, no entra en la cascada del
    usuario (PROTECT) y en el admin es de solo lectura. No guarda la IP.
    `User.consent_*` sigue siendo la última aceptación.
    """

    class Origen(models.TextChoices):
        REGISTRO = 'registro', 'Registro'
        REACEPTACION = 'reaceptacion', 'Nueva versión'
        MIGRACION = 'migracion', 'Anterior a la SPEC 10'

    user = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='consentimientos', verbose_name='usuario',
    )
    ambito = models.CharField('ámbito', max_length=10, choices=AMBITOS)
    # vigente_desde del texto aceptado; None si no estaba publicado.
    version = models.DateField('versión', null=True, blank=True)
    aceptado_en = models.DateTimeField('aceptado el')
    origen = models.CharField(max_length=15, choices=Origen.choices)

    class Meta:
        ordering = ['-aceptado_en']
        verbose_name = 'consentimiento aceptado'
        verbose_name_plural = 'historial de consentimientos'

    def __str__(self):
        return f'{self.user} · {self.get_ambito_display()} · {self.version or "sin versión"}'

    @classmethod
    def registrar(cls, user, origen):
        """Crea el registro con la última aceptación guardada en el usuario."""
        return cls.objects.create(
            user=user,
            ambito=user.consent_scope,
            version=user.consent_version,
            aceptado_en=user.consent_date,
            origen=origen,
        )
