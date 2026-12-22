"""
Almacenamiento privado de PDFs: S3 si hay bucket, disco local si no.

El modo local solo existe para desarrollo: core/settings.py impide arrancar
con DEBUG=False y AWS_S3_BUCKET vacío. Los archivos locales viven en
PRIVATE_STORAGE_ROOT y nunca se sirven como estáticos: solo los entregan
vistas que comprueban la matrícula.

SPEC 12: con bucket, si S3 falla al guardar, el archivo queda en esa misma ruta
local como copia de respaldo, con una SubidaPendiente. Mientras está pendiente,
se lee desde la copia local, y reintentar_subidas_s3 lo sube a S3.
"""
import logging
from pathlib import Path

from boto3.exceptions import S3UploadFailedError
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation

logger = logging.getLogger(__name__)

# SPEC 12: errores de S3 que activan la copia local y la subida pendiente.
# S3UploadFailedError es el que lanza upload_fileobj (imágenes, django-storages).
ERRORES_S3 = (BotoCoreError, ClientError, S3UploadFailedError)


def use_local_storage():
    return not settings.AWS_S3_BUCKET


def _escribir_local(key, data):
    path = _local_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _local_path(key):
    """Ruta absoluta dentro de PRIVATE_STORAGE_ROOT; rechaza keys que se salgan."""
    root = Path(settings.PRIVATE_STORAGE_ROOT).resolve()
    path = (root / key).resolve()
    if path != root and root not in path.parents:
        raise SuspiciousFileOperation(f'Key fuera del almacenamiento privado: {key!r}')
    return path


def save_private(key, data, content_type='application/pdf'):
    if use_local_storage():
        _escribir_local(key, data)
        return key

    from apps.documents.services import s3_client
    try:
        s3_client().put_object(
            Bucket=settings.AWS_S3_BUCKET,
            Key=key,
            Body=data,
            ContentType=content_type,
            ServerSideEncryption='AES256',
        )
    except ERRORES_S3 as exc:
        # SPEC 12: copia local de respaldo y subida pendiente. Si también falla
        # la escritura local, la excepción sube como antes.
        from apps.documents.models import SubidaPendiente
        _escribir_local(key, data)
        registrar_pendiente(key, SubidaPendiente.Destino.PRIVADO, content_type, exc)
    return key


def read_private(key):
    if use_local_storage():
        return _local_path(key).read_bytes()

    from apps.documents.models import SubidaPendiente
    if SubidaPendiente.esta_pendiente(key):
        return _local_path(key).read_bytes()

    from apps.documents.services import s3_client
    response = s3_client().get_object(Bucket=settings.AWS_S3_BUCKET, Key=key)
    return response['Body'].read()


# SPEC 12 · reintentos hacia S3.

def registrar_pendiente(key, destino, content_type, exc):
    """Crea o reabre la SubidaPendiente de una key que no se pudo guardar en S3."""
    from apps.documents.models import SubidaPendiente

    logger.warning('S3 no disponible: %s queda en copia local pendiente de subir (%s).', key, exc)
    return SubidaPendiente.objects.update_or_create(
        key=key,
        defaults={
            'destino': destino,
            'content_type': content_type,
            'estado': SubidaPendiente.Estado.PENDIENTE,
            'intentos': 0,
            'ultimo_error': str(exc) or exc.__class__.__name__,
            'subida_en': None,
        },
    )[0]


class FaltaCopiaLocal(Exception):
    """La copia local de una subida pendiente ya no existe: no se puede reintentar."""


def _copia_local(subida):
    from apps.documents.models import SubidaPendiente
    from core.storages import ruta_local_publica

    if subida.destino == SubidaPendiente.Destino.PUBLICO:
        return ruta_local_publica(subida.key)
    return _local_path(subida.key)


def _parametros_subida(subida):
    """privado: cifrado en S3. publico: los del almacenamiento de imágenes."""
    from apps.documents.models import SubidaPendiente
    from core.storages import PARAMETROS_IMAGEN

    if subida.destino == SubidaPendiente.Destino.PUBLICO:
        return dict(PARAMETROS_IMAGEN)
    return {'ServerSideEncryption': 'AES256'}


def subir_pendiente(subida):
    """
    Un intento de subir a S3 una SubidaPendiente a partir de su copia local.

    Si sale bien, la marca `subida` y borra la copia local. Si falla, guarda el
    error y relanza la excepción. Si falta la copia local, la marca `agotada` y
    lanza FaltaCopiaLocal.
    """
    from django.utils import timezone

    from apps.documents.models import SubidaPendiente
    from apps.documents.services import s3_client

    path = _copia_local(subida)
    if not path.is_file():
        subida.estado = SubidaPendiente.Estado.AGOTADA
        subida.ultimo_error = 'Falta la copia local.'
        subida.save()
        raise FaltaCopiaLocal(subida.key)

    try:
        s3_client().put_object(
            Bucket=settings.AWS_S3_BUCKET,
            Key=subida.key,
            Body=path.read_bytes(),
            ContentType=subida.content_type,
            **_parametros_subida(subida),
        )
    except Exception as exc:
        subida.ultimo_error = str(exc) or exc.__class__.__name__
        subida.save()
        raise

    subida.estado = SubidaPendiente.Estado.SUBIDA
    subida.subida_en = timezone.now()
    subida.ultimo_error = ''
    subida.save()
    path.unlink(missing_ok=True)
