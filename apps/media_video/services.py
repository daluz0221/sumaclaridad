import hashlib
import logging
import time
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Resource

from . import bunny
from .models import Video

logger = logging.getLogger(__name__)

ERROR_AL_PROCESAR = 'Bunny no pudo procesar el vídeo.'
ERROR_NO_EXISTE = 'El vídeo ya no existe en Bunny.'


def is_bunny_video_id(value):
    if not value or value.startswith('pending://'):
        return False
    return True

def sign_embed_token(video_id, expires, token_security_key=None):
    """
    Fórmula oficial Bunny:
    SHA256_HEX(token_security_key + video_id + expiration)
    https://bunny.net/docs/stream/token-authentication
    """
    key = token_security_key if token_security_key is not None else settings.BUNNY_TOKEN_SECURITY_KEY
    payload = f"{key}{video_id}{expires}"
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()

def build_embed_url(video_id, now_ts=None):
    if not is_bunny_video_id(video_id):
        return None
    if not settings.BUNNY_LIBRARY_ID or not settings.BUNNY_TOKEN_SECURITY_KEY:
        return None

    
    now_ts = int(now_ts if now_ts is not None else time.time())
    expires = now_ts + settings.BUNNY_EMBED_TOKEN_TTL
    token = sign_embed_token(video_id, expires)
    host = settings.BUNNY_EMBED_HOST
    library_id = settings.BUNNY_LIBRARY_ID
    return (
        f'https://{host}/embed/{library_id}/{video_id}'
        f'?token={token}&expires={expires}'
    )


# SPEC 14 · estado de los vídeos subidos desde el admin.

def marcar_para_borrar(video, cuando):
    """`sincronizar_videos` lo borrará en Bunny a partir de `cuando`. No retrasa una fecha anterior."""
    if video.estado == Video.Estado.BORRADO:
        return
    if video.borrar_desde is None or video.borrar_desde > cuando:
        video.borrar_desde = cuando
        video.save(update_fields=['borrar_desde'])


def video_de_guid(guid, resource):
    """
    La fila de un identificador en uso. Si se escribió a mano no tiene: se crea, para
    que se pueda borrar en Bunny y quede en el historial. None si no es de Bunny.
    """
    if not is_bunny_video_id(guid) or len(guid) > Video._meta.get_field('guid').max_length:
        return None
    video, _ = Video.objects.get_or_create(
        guid=guid,
        defaults={'resource': resource, 'estado': Video.Estado.LISTO, 'progreso': 100},
    )
    return video


def actualizar_video(video):
    """
    Consulta el estado en Bunny y lo aplica al vídeo y a su recurso.

    Devuelve False si no se pudo consultar: no cambia nada y se reintenta en la
    siguiente consulta. `video` queda con los valores guardados.
    """
    if video.estado not in Video.EN_CURSO:
        return True
    try:
        estado, progreso = bunny.consultar_video(video.guid)
        motivo = ERROR_AL_PROCESAR
    except bunny.VideoNoExiste:
        estado, progreso = Video.Estado.ERROR, video.progreso
        motivo = ERROR_NO_EXISTE
    except bunny.ErrorBunny as exc:
        logger.warning('No se pudo consultar el vídeo %s: %s', video.guid, exc)
        return False

    with transaction.atomic():
        # Siempre en este orden (recurso y después vídeo), para no bloquearse entre sí.
        recurso = (
            Resource.all_objects.select_for_update().filter(pk=video.resource_id).first()
        )
        actual = Video.objects.select_for_update().get(pk=video.pk)
        if actual.estado in Video.EN_CURSO:
            if estado == Video.Estado.LISTO:
                _aplicar_listo(actual, recurso)
            elif estado == Video.Estado.ERROR:
                _aplicar_error(actual, motivo)
            elif estado == Video.Estado.PROCESANDO:
                actual.estado = estado
                actual.progreso = progreso
                actual.save(update_fields=['estado', 'progreso'])
    video.refresh_from_db()
    return True


def _aplicar_listo(video, recurso):
    ahora = timezone.now()
    video.estado = Video.Estado.LISTO
    video.progreso = 100
    video.listo_en = ahora
    video.save(update_fields=['estado', 'progreso', 'listo_en'])

    # Ya reemplazado por otro posterior: no llega a estar en uso.
    if recurso is None or video.borrar_desde is not None:
        return

    # Margen para no cortar a quien tiene la página abierta con la URL firmada.
    cuando = ahora + timedelta(seconds=settings.BUNNY_EMBED_TOKEN_TTL)
    if recurso.video_ref != video.guid:
        en_uso = video_de_guid(recurso.video_ref, recurso)
        if en_uso is not None:
            marcar_para_borrar(en_uso, cuando)
    for anterior in Video.objects.filter(resource=recurso, pk__lt=video.pk):
        marcar_para_borrar(anterior, cuando)

    recurso.video_ref = video.guid
    recurso.save(update_fields=['video_ref'])


def _aplicar_error(video, motivo):
    video.estado = Video.Estado.ERROR
    video.ultimo_error = motivo
    video.save(update_fields=['estado', 'ultimo_error'])
    marcar_para_borrar(video, timezone.now())
