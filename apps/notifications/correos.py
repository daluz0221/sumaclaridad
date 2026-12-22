"""SPEC 13 · Servicio único de envío: todos los correos de la plataforma salen por enviar()."""
from django.conf import settings
from django.template.loader import render_to_string

from apps.notifications.models import SentEmail
from apps.notifications.motores import Correo, obtener_motor

# Carpetas de templates/emails/. Cada una tiene asunto.txt, cuerpo.txt y cuerpo.html.
CORREOS = (
    'recuperar_contrasena',
    'aviso_caducidad',
    'copia_contacto',
    'bienvenida',
    'verificacion',
)


def registrar_correo(*, tipo, destinatario, asunto, cuerpo, exito=True, error=''):
    return SentEmail.objects.create(
        tipo=tipo,
        destinatario=destinatario,
        asunto=asunto[:255],
        cuerpo=cuerpo,
        exito=exito,
        error=error,
    )


def renderizar(nombre, contexto):
    """Devuelve (asunto, texto, html) del correo, con el asunto en una sola línea."""
    contexto = {**contexto, 'site_url': settings.SITE_URL}
    carpeta = f'emails/{nombre}'
    asunto = ' '.join(render_to_string(f'{carpeta}/asunto.txt', contexto).split())
    texto = render_to_string(f'{carpeta}/cuerpo.txt', contexto)
    html = render_to_string(f'{carpeta}/cuerpo.html', contexto)
    return asunto, texto, html


def enviar(nombre, contexto, destinatarios, *, tipo=None, reply_to=None):
    """
    Renderiza el correo y lo entrega al motor configurado.

    Con `tipo`, deja constancia en SentEmail (éxito o fallo), un registro por destinatario.
    Si el envío falla, la excepción sube: cada llamador decide qué hacer.
    """
    asunto, texto, html = renderizar(nombre, contexto)
    correo = Correo(
        asunto=asunto,
        texto=texto,
        html=html,
        remitente=settings.DEFAULT_FROM_EMAIL,
        destinatarios=tuple(destinatarios),
        reply_to=tuple(reply_to or ()),
    )
    try:
        obtener_motor().enviar(correo)
    except Exception as exc:
        _registrar(correo, tipo, exito=False, error=str(exc))
        raise
    _registrar(correo, tipo)


def _registrar(correo, tipo, *, exito=True, error=''):
    if tipo is None:
        return
    for destinatario in correo.destinatarios:
        registrar_correo(
            tipo=tipo,
            destinatario=destinatario,
            asunto=correo.asunto,
            cuerpo=correo.texto,
            exito=exito,
            error=error,
        )
