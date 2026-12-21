"""
SPEC 11 · reCAPTCHA v3 con código propio: una llamada a `siteverify`, sin dependencias.

`verificar(token, ip)` devuelve `(estado, puntuacion)`:

| Situación                                              | Estado          |
| ------------------------------------------------------ | --------------- |
| Sin claves y DEBUG=True                                | OMITIDO         |
| Sin claves y DEBUG=False (con aviso en el log)          | SIN_VERIFICAR   |
| Con claves y sin token (sin JavaScript)                | SIN_TOKEN       |
| Google no responde en 5 s o error de red               | SIN_VERIFICAR   |
| success falso, otra acción o puntuación bajo el umbral | RECHAZADO       |
| Puntuación mayor o igual que el umbral                 | VERIFICADO      |

SIN_TOKEN y RECHAZADO no se guardan: la vista muestra el error.
"""
import json
import logging
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings

from .models import MensajeContacto

logger = logging.getLogger(__name__)

URL_VERIFICAR = 'https://www.google.com/recaptcha/api/siteverify'
TIMEOUT = 5
ACCION = 'contacto'

VERIFICADO = MensajeContacto.Recaptcha.VERIFICADO
SIN_VERIFICAR = MensajeContacto.Recaptcha.SIN_VERIFICAR
OMITIDO = MensajeContacto.Recaptcha.OMITIDO
SIN_TOKEN = 'sin_token'
RECHAZADO = 'rechazado'


def hay_claves():
    return bool(settings.RECAPTCHA_SITE_KEY and settings.RECAPTCHA_SECRET_KEY)


def _consultar(token, ip):
    datos = {'secret': settings.RECAPTCHA_SECRET_KEY, 'response': token}
    if ip:
        datos['remoteip'] = ip
    peticion = Request(URL_VERIFICAR, data=urlencode(datos).encode('utf-8'), method='POST')
    with urlopen(peticion, timeout=TIMEOUT) as respuesta:
        return json.loads(respuesta.read().decode('utf-8'))


def verificar(token, ip):
    """Comprueba el token de reCAPTCHA v3 de la acción `contacto`. Ver la tabla del módulo."""
    if not hay_claves():
        if settings.DEBUG:
            return OMITIDO, None
        logger.warning('reCAPTCHA: faltan las claves con DEBUG=False; el mensaje se guarda sin verificar.')
        return SIN_VERIFICAR, None

    if not token:
        return SIN_TOKEN, None

    try:
        respuesta = _consultar(token, ip)
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        logger.warning('reCAPTCHA: Google no respondió (%s); el mensaje se guarda sin verificar.', exc)
        return SIN_VERIFICAR, None

    try:
        puntuacion = float(respuesta.get('score'))
    except (TypeError, ValueError):
        puntuacion = None

    if (
        not respuesta.get('success')
        or respuesta.get('action') != ACCION
        or puntuacion is None
        or puntuacion < settings.RECAPTCHA_UMBRAL
    ):
        return RECHAZADO, puntuacion
    return VERIFICADO, puntuacion
