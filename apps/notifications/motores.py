"""
SPEC 13 · Motores de correo.

Es el único archivo que conoce a django.core.mail. Para integrar otro proveedor: crear una
clase que herede de MotorCorreo y poner su ruta en MOTOR_CORREO.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import EmailMultiAlternatives
from django.utils.module_loading import import_string


@dataclass(frozen=True)
class Correo:
    """Correo ya renderizado. No depende de Django ni de ningún proveedor."""

    asunto: str
    texto: str
    html: str
    remitente: str
    destinatarios: tuple[str, ...]
    reply_to: tuple[str, ...] = ()


class ErrorEnvioCorreo(Exception):
    """El motor no pudo entregar el correo al proveedor."""


class MotorCorreo(ABC):
    """
    Entrega correos a un proveedor.

    El motor solo entrega: no renderiza plantillas, no escribe en SentEmail y no decide qué
    pasa si falla. Convierte cualquier error de su proveedor en ErrorEnvioCorreo.
    """

    @abstractmethod
    def enviar(self, correo: Correo) -> None:
        """Envía el correo. Si falla, lanza ErrorEnvioCorreo."""


class MotorDjango(MotorCorreo):
    """Envía con el EMAIL_BACKEND de Django: consola, memoria (tests) o SMTP."""

    def enviar(self, correo: Correo) -> None:
        try:
            mensaje = EmailMultiAlternatives(
                subject=correo.asunto,
                body=correo.texto,
                from_email=correo.remitente,
                to=list(correo.destinatarios),
                reply_to=list(correo.reply_to),
            )
            mensaje.attach_alternative(correo.html, 'text/html')
            mensaje.send(fail_silently=False)
        except Exception as exc:
            raise ErrorEnvioCorreo(str(exc)) from exc


def obtener_motor() -> MotorCorreo:
    """Crea el motor indicado en settings.MOTOR_CORREO."""
    ruta = settings.MOTOR_CORREO
    try:
        clase = import_string(ruta)
    except ImportError as exc:
        raise ImproperlyConfigured(f'MOTOR_CORREO: no se puede importar "{ruta}": {exc}') from exc
    if not (isinstance(clase, type) and issubclass(clase, MotorCorreo)):
        raise ImproperlyConfigured(f'MOTOR_CORREO: "{ruta}" no hereda de MotorCorreo.')
    return clase()
