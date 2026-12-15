"""
Almacenamiento privado de PDFs: S3 si hay bucket, disco local si no.

El modo local solo existe para desarrollo: core/settings.py impide arrancar
con DEBUG=False y AWS_S3_BUCKET vacío. Los archivos locales viven en
PRIVATE_STORAGE_ROOT y nunca se sirven como estáticos: solo los entregan
vistas que comprueban la matrícula.
"""
from pathlib import Path

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation


def use_local_storage():
    return not settings.AWS_S3_BUCKET


def _local_path(key):
    """Ruta absoluta dentro de PRIVATE_STORAGE_ROOT; rechaza keys que se salgan."""
    root = Path(settings.PRIVATE_STORAGE_ROOT).resolve()
    path = (root / key).resolve()
    if path != root and root not in path.parents:
        raise SuspiciousFileOperation(f'Key fuera del almacenamiento privado: {key!r}')
    return path


def save_private(key, data, content_type='application/pdf'):
    if use_local_storage():
        path = _local_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    from apps.documents.services import s3_client
    s3_client().put_object(
        Bucket=settings.AWS_S3_BUCKET,
        Key=key,
        Body=data,
        ContentType=content_type,
        ServerSideEncryption='AES256',
    )
    return key


def read_private(key):
    if use_local_storage():
        return _local_path(key).read_bytes()

    from apps.documents.services import s3_client
    response = s3_client().get_object(Bucket=settings.AWS_S3_BUCKET, Key=key)
    return response['Body'].read()
