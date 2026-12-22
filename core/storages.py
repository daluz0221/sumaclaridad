"""
SPEC 12 · imágenes públicas (ImageField) en S3, bajo el prefijo public/.

Mismo bucket que los PDF privados. La lectura pública la da la política del
bucket, solo para public/*, y la URL es directa (sin firma). Si S3 falla al
guardar, la imagen queda en MEDIA_ROOT / name con una SubidaPendiente y se sirve
desde ahí (core/media.py) hasta que reintentar_subidas_s3 la suba.
"""
import logging

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from storages.backends.s3 import S3Storage
from storages.utils import clean_name

logger = logging.getLogger(__name__)

# Un nombre nunca se reutiliza (file_overwrite=False): se puede cachear para siempre.
PARAMETROS_IMAGEN = {'CacheControl': 'public, max-age=31536000'}


def ruta_local_publica(name):
    """MEDIA_ROOT / name; rechaza nombres que se salgan de MEDIA_ROOT / public."""
    from pathlib import Path

    raiz = (Path(settings.MEDIA_ROOT) / 'public').resolve()
    path = (Path(settings.MEDIA_ROOT) / name).resolve()
    if raiz not in path.parents:
        raise SuspiciousFileOperation(f'Nombre fuera de media/public: {name!r}')
    return path


class ImagenesPublicasStorage(S3Storage):
    def __init__(self, **kwargs):
        kwargs.setdefault('bucket_name', settings.AWS_S3_BUCKET)
        kwargs.setdefault('region_name', settings.AWS_S3_REGION or None)
        kwargs.setdefault('access_key', settings.AWS_ACCESS_KEY_ID or None)
        kwargs.setdefault('secret_key', settings.AWS_SECRET_ACCESS_KEY or None)
        kwargs.setdefault('querystring_auth', False)
        kwargs.setdefault('default_acl', None)
        kwargs.setdefault('file_overwrite', False)
        kwargs.setdefault('custom_domain', settings.AWS_S3_CUSTOM_DOMAIN or None)
        kwargs.setdefault('object_parameters', dict(PARAMETROS_IMAGEN))
        super().__init__(**kwargs)

    def exists(self, name):
        # Una key con copia local pendiente también está ocupada, aunque S3 aún no la tenga.
        from apps.documents.models import SubidaPendiente
        from apps.documents.storage import ERRORES_S3

        if SubidaPendiente.objects.filter(key=clean_name(name)).exists():
            return True
        try:
            return super().exists(name)
        except ERRORES_S3:
            # Con S3 caído, basta con no pisar una copia local.
            return ruta_local_publica(clean_name(name)).exists()

    def _save(self, name, content):
        from apps.documents.models import SubidaPendiente
        from apps.documents.storage import ERRORES_S3, registrar_pendiente

        name = clean_name(name)
        try:
            super()._save(name, content)
        except ERRORES_S3 as exc:
            path = ruta_local_publica(name)
            content.seek(0)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.read())
            registrar_pendiente(name, SubidaPendiente.Destino.PUBLICO, 'image/webp', exc)
        return name

    def url(self, name, *args, **kwargs):
        from apps.documents.models import SubidaPendiente

        if name and SubidaPendiente.esta_pendiente(clean_name(name)):
            return settings.MEDIA_URL + clean_name(name)
        return super().url(name, *args, **kwargs)
