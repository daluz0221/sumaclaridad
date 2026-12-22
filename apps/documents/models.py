from django.db import models

# SPEC 12 · reintentos hacia S3.
MAX_INTENTOS = 20


class SubidaPendiente(models.Model):
    """
    Un archivo que no se pudo guardar en S3. Mientras está pendiente, se sirve desde
    su copia local (PRIVATE_STORAGE_ROOT / key o MEDIA_ROOT / key, según el destino)
    y el comando reintentar_subidas_s3 lo reintenta hasta MAX_INTENTOS veces.
    """

    class Destino(models.TextChoices):
        PRIVADO = 'privado', 'Privado (PDF)'
        PUBLICO = 'publico', 'Público (imagen)'

    class Estado(models.TextChoices):
        PENDIENTE = 'pendiente', 'Pendiente'
        AGOTADA = 'agotada', 'Agotada'
        SUBIDA = 'subida', 'Subida'

    key = models.CharField(max_length=512, unique=True)
    destino = models.CharField(max_length=10, choices=Destino.choices)
    content_type = models.CharField(max_length=100)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    intentos = models.PositiveSmallIntegerField(default=0)
    ultimo_error = models.TextField(blank=True)
    creada = models.DateTimeField(auto_now_add=True)
    ultimo_intento = models.DateTimeField(null=True, blank=True)
    subida_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-creada']
        verbose_name = 'subida pendiente a S3'
        verbose_name_plural = 'subidas pendientes a S3'

    def __str__(self):
        return self.key

    @classmethod
    def esta_pendiente(cls, key):
        """Verdadero si la key aún no está en S3 y se sirve desde la copia local."""
        return cls.objects.filter(
            key=key, estado__in=[cls.Estado.PENDIENTE, cls.Estado.AGOTADA],
        ).exists()
