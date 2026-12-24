from datetime import timedelta

from django.conf import settings
from django.db import models

# SPEC 14 · subida de vídeos desde el admin.
VIDEO_MAX_BYTES = 5 * 1024 ** 3
VIDEO_EXTENSIONES = ('mp4', 'mov', 'mkv', 'webm')
FIRMA_SUBIDA_TTL = timedelta(hours=24)
SUBIDA_ABANDONADA = timedelta(hours=48)
DIAS_RESTAURABLE = 30


class Video(models.Model):
    """
    Un vídeo creado en Bunny desde el admin. Registro técnico, sin borrado lógico: las
    filas `borrado` quedan como historial. Lo que ve el alumno es `Resource.video_ref`.
    """

    class Estado(models.TextChoices):
        SUBIENDO = 'subiendo', 'Subiendo'
        PROCESANDO = 'procesando', 'Procesando'
        LISTO = 'listo', 'Listo'
        ERROR = 'error', 'Error'
        BORRADO = 'borrado', 'Borrado'

    # Los que todavía hay que consultar en Bunny.
    EN_CURSO = (Estado.SUBIENDO, Estado.PROCESANDO)

    resource = models.ForeignKey(
        'catalog.Resource', verbose_name='recurso',
        null=True, on_delete=models.SET_NULL, related_name='videos',
    )
    guid = models.CharField('identificador en Bunny', max_length=64, unique=True)
    nombre_archivo = models.CharField(
        'archivo', max_length=255, blank=True,
        help_text='Vacío si el identificador se escribió a mano.',
    )
    tamano = models.PositiveBigIntegerField('tamaño', default=0, help_text='En bytes.')
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.SUBIENDO)
    progreso = models.PositiveSmallIntegerField(
        default=0, help_text='Porcentaje de codificación en Bunny.',
    )
    ultimo_error = models.TextField('último error', blank=True)
    subido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='subido por',
        null=True, on_delete=models.SET_NULL, related_name='+',
    )
    creado = models.DateTimeField(auto_now_add=True)
    listo_en = models.DateTimeField('listo en', null=True, blank=True)
    borrar_desde = models.DateTimeField(
        'borrar desde', null=True, blank=True, db_index=True,
        help_text='A partir de cuándo se borra en Bunny. Vacío: no se borra.',
    )
    borrado_en = models.DateTimeField('borrado en', null=True, blank=True)

    class Meta:
        ordering = ['-creado']
        verbose_name = 'vídeo en Bunny'
        verbose_name_plural = 'vídeos en Bunny'

    def __str__(self):
        return self.nombre_archivo or self.guid
