from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models


class DatosContacto(models.Model):
    """
    Datos de contacto del negocio (SPEC 11). Un único registro (pk=1).

    Sin borrado lógico: es configuración, como HomePage.
    """

    whatsapp_numero = models.CharField(
        'número de WhatsApp',
        max_length=20,
        blank=True,
        validators=[RegexValidator(
            r'^\d{8,15}$',
            'Escribe solo dígitos, con el prefijo del país y sin "+" ni espacios. Ejemplo: 34600123456.',
        )],
        help_text='Solo dígitos, con el prefijo del país y sin "+". Vacío: no se muestra el enlace de WhatsApp.',
    )
    whatsapp_texto = models.CharField(
        'texto inicial del mensaje de WhatsApp',
        max_length=200,
        blank=True,
        help_text='Aparece ya escrito al abrir el chat.',
    )
    correo_destino = models.EmailField(
        'correo del negocio',
        blank=True,
        help_text='Recibe una copia de cada mensaje. Vacío: los mensajes solo se guardan.',
    )

    class Meta:
        verbose_name = 'datos de contacto'
        verbose_name_plural = 'datos de contacto'

    def __str__(self):
        return 'Datos de contacto'

    @classmethod
    def load(cls):
        """Devuelve el único registro y lo crea vacío si no existe."""
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class MensajeContacto(models.Model):
    """
    Mensaje del formulario de contacto (SPEC 11).

    Sin borrado lógico: el admin puede eliminarlo de verdad (RGPD, derecho de supresión).
    No se guarda la IP: solo se usa, como hash, en la clave del límite.
    """

    class Recaptcha(models.TextChoices):
        VERIFICADO = 'verificado', 'Verificado'
        SIN_VERIFICAR = 'sin_verificar', 'Sin verificar'
        OMITIDO = 'omitido', 'Omitido (sin claves)'

    nombre = models.CharField('nombre', max_length=150)
    correo = models.EmailField('correo')
    # El límite de 3000 caracteres lo aplica el formulario.
    mensaje = models.TextField('mensaje', max_length=3000)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='usuario',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='mensajes_contacto',
        help_text='Si se envió con la sesión iniciada.',
    )
    consentimiento_ambito = models.CharField('ámbito del consentimiento', max_length=10)
    consentimiento_version = models.DateField(
        'versión del consentimiento',
        null=True,
        help_text='Fecha "vigente desde" del texto aceptado. Vacía si no había texto publicado.',
    )
    recaptcha = models.CharField('reCAPTCHA', max_length=15, choices=Recaptcha.choices)
    recaptcha_puntuacion = models.FloatField('puntuación de reCAPTCHA', null=True, blank=True)
    copia_enviada = models.BooleanField(
        'copia enviada',
        default=False,
        help_text='Se envió la copia al correo del negocio.',
    )
    atendido = models.BooleanField('atendido', default=False)
    creado = models.DateTimeField('recibido', auto_now_add=True)

    class Meta:
        ordering = ['-creado']
        verbose_name = 'mensaje de contacto'
        verbose_name_plural = 'mensajes de contacto'

    def __str__(self):
        return f'{self.nombre} · {self.creado:%d/%m/%Y %H:%M}' if self.creado else self.nombre
