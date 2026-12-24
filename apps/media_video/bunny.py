"""
SPEC 14 · cliente de la API de Bunny Stream con `urllib`, sin dependencias.

Un fallo de red o una respuesta inesperada lanza `ErrorBunny`; un 404, `VideoNoExiste`.
La API key nunca aparece en el mensaje: las excepciones originales no se encadenan
(`from None`), porque `http.client` incluye la cabecera en alguna de ellas.
"""
import hashlib
import json
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from django.conf import settings

from .models import Video

URL_API = 'https://video.bunnycdn.com/library'
URL_SUBIDA = 'https://video.bunnycdn.com/tusupload'
TIMEOUT = 10

# `status` de Bunny → `Video.estado`. None: el vídeo existe pero aún no hay archivo.
ESTADOS = {
    0: None,                      # Created
    1: Video.Estado.PROCESANDO,   # Uploaded
    2: Video.Estado.PROCESANDO,   # Processing
    3: Video.Estado.PROCESANDO,   # Transcoding
    4: Video.Estado.LISTO,        # Finished
    5: Video.Estado.ERROR,        # Error
    6: Video.Estado.ERROR,        # UploadFailed
    7: Video.Estado.PROCESANDO,   # JitSegmenting
    8: Video.Estado.PROCESANDO,   # JitPlaylistsCreated
}


class ErrorBunny(Exception):
    """Bunny no responde o responde algo inesperado."""


class VideoNoExiste(ErrorBunny):
    """Bunny responde 404."""


def esta_configurado():
    return bool(settings.BUNNY_LIBRARY_ID and settings.BUNNY_API_KEY)


def _llamar(metodo, ruta, datos=None):
    if not esta_configurado():
        raise ErrorBunny('Falta configurar BUNNY_LIBRARY_ID y BUNNY_API_KEY.')
    cabeceras = {'AccessKey': settings.BUNNY_API_KEY, 'Accept': 'application/json'}
    cuerpo = None
    if datos is not None:
        cuerpo = json.dumps(datos).encode('utf-8')
        cabeceras['Content-Type'] = 'application/json'
    url = f'{URL_API}/{quote(str(settings.BUNNY_LIBRARY_ID), safe="")}/{ruta}'
    try:
        peticion = Request(url, data=cuerpo, headers=cabeceras, method=metodo)
        with urlopen(peticion, timeout=TIMEOUT) as respuesta:
            return respuesta.read()
    except HTTPError as exc:
        if exc.code == 404:
            raise VideoNoExiste('Bunny respondió 404.') from None
        raise ErrorBunny(f'Bunny respondió {exc.code}.') from None
    except URLError as exc:
        motivo = str(exc.reason).replace(settings.BUNNY_API_KEY, '***')
        raise ErrorBunny(f'No se pudo conectar con Bunny: {motivo}') from None
    except (OSError, HTTPException, ValueError) as exc:
        raise ErrorBunny(f'No se pudo conectar con Bunny ({type(exc).__name__}).') from None


def _llamar_json(metodo, ruta, datos=None):
    try:
        respuesta = json.loads(_llamar(metodo, ruta, datos))
    except ValueError:
        respuesta = None
    if not isinstance(respuesta, dict):
        raise ErrorBunny('Bunny respondió algo que no es el JSON esperado.')
    return respuesta


def _ruta_video(guid):
    return f'videos/{quote(guid, safe="")}'


def crear_video(titulo):
    """Crea un vídeo vacío, listo para recibir el archivo, y devuelve su `guid`."""
    guid = _llamar_json('POST', 'videos', {'title': titulo}).get('guid')
    if not guid or not isinstance(guid, str):
        raise ErrorBunny('Bunny no devolvió el identificador del vídeo.')
    return guid


def consultar_video(guid):
    """`(estado, progreso)`. `estado` es un `Video.Estado`, o None si no hay cambios."""
    respuesta = _llamar_json('GET', _ruta_video(guid))
    status = respuesta.get('status')
    if not isinstance(status, int) or status not in ESTADOS:
        raise ErrorBunny(f'Bunny devolvió un estado desconocido: {status!r}.')
    progreso = respuesta.get('encodeProgress')
    if not isinstance(progreso, int):
        progreso = 0
    return ESTADOS[status], min(max(progreso, 0), 100)


def borrar_video(guid):
    """Borra el vídeo. Si ya no existe, cuenta como borrado."""
    try:
        _llamar('DELETE', _ruta_video(guid))
    except VideoNoExiste:
        pass


def firmar_subida(guid, expira):
    """
    Firma de una subida TUS: solo sirve para ese vídeo y hasta `expira` (segundos Unix).
    https://docs.bunny.net/stream/tus-resumable-uploads
    """
    texto = f'{settings.BUNNY_LIBRARY_ID}{settings.BUNNY_API_KEY}{expira}{guid}'
    return hashlib.sha256(texto.encode('utf-8')).hexdigest()
