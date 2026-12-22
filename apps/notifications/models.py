from django.db import models

from core.soft_delete import SoftDeleteModel


class SentEmail(SoftDeleteModel):
    """Copia de cada correo enviado por la plataforma. El admin puede retirarla."""

    class Tipo(models.TextChoices):
        RESET = 'reset', 'Recuperación de contraseña'
        CADUCIDAD = 'caducidad', 'Aviso de caducidad'
        BIENVENIDA = 'bienvenida', 'Bienvenida'
        VERIFICACION = 'verificacion', 'Verificación del sistema'
        OTRO = 'otro', 'Otro'

    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.OTRO)
    destinatario = models.EmailField()
    asunto = models.CharField(max_length=255)
    cuerpo = models.TextField()
    enviado_en = models.DateTimeField(auto_now_add=True)
    exito = models.BooleanField(default=True)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ['-enviado_en', '-pk']
        verbose_name = 'correo enviado'
        verbose_name_plural = 'correos enviados'

    def __str__(self):
        return f'{self.destinatario} · {self.asunto}'
