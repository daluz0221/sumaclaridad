"""
SPEC 13 · Datos de ejemplo para la vista previa de los correos (/admin/correos/).

Las claves de cada contexto son las que envía el código real. No leen ni escriben la base de
datos.
"""
from datetime import timedelta

from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from django.utils.dateformat import format as format_date

from apps.notifications.services import FORMATO_FECHA_LARGA

NOMBRE = 'Ana Pérez'
CORREO = 'ana.perez@example.com'
CURSO = 'Suma Claridad'
DIAS = 15


def _url(nombre, **kwargs):
    return settings.SITE_URL + reverse(nombre, kwargs=kwargs)


def _recuperar_contrasena():
    return {
        'email': CORREO,
        'enlace': _url('accounts:password_reset_confirm', uidb64='MQ', token='enlace-de-ejemplo'),
    }


def _aviso_caducidad():
    return {
        'nombre': NOMBRE,
        'curso': CURSO,
        'fecha': format_date(timezone.localtime() + timedelta(days=DIAS), FORMATO_FECHA_LARGA),
        'dias': DIAS,
        'enlace': _url('curso:module_list', course_slug='suma-claridad'),
    }


def _copia_contacto():
    return {
        'mensaje': {
            'nombre': NOMBRE,
            'correo': CORREO,
            'creado': timezone.now(),
            'mensaje': (
                'Hola:\n\n'
                'Quiero inscribir a cinco personas de mi equipo. '
                '¿Cuándo empieza el curso?\n\n'
                'Gracias.'
            ),
        },
        'admin_url': _url('admin:contact_mensajecontacto_change', object_id=1),
    }


def _bienvenida():
    return {'nombre': NOMBRE, 'enlace': _url('accounts:profile')}


def _verificacion():
    return {
        'fecha': timezone.localtime().strftime('%d/%m/%Y %H:%M:%S %Z'),
        'motor': settings.MOTOR_CORREO,
    }


EJEMPLOS = {
    'recuperar_contrasena': _recuperar_contrasena,
    'aviso_caducidad': _aviso_caducidad,
    'copia_contacto': _copia_contacto,
    'bienvenida': _bienvenida,
    'verificacion': _verificacion,
}


def contexto_ejemplo(nombre):
    return EJEMPLOS[nombre]()
