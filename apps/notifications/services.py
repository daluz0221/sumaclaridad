import logging

from django.conf import settings
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.dateformat import format as format_date

from apps.catalog.i18n import get_content_language
from apps.enrollment.models import Enrollment
from apps.notifications.correos import enviar
from apps.notifications.models import SentEmail

logger = logging.getLogger(__name__)

FORMATO_FECHA_LARGA = r'j \d\e F \d\e Y'


def contexto_aviso_caducidad(enrollment):
    user = enrollment.user
    course = enrollment.course
    caducidad = timezone.localtime(enrollment.expiration_date)
    with translation.override('es'):
        fecha = format_date(caducidad, FORMATO_FECHA_LARGA)
    dias = (caducidad.date() - timezone.localdate()).days
    enlace = settings.SITE_URL + reverse('curso:module_list', kwargs={'course_slug': course.slug})
    return {
        'nombre': user.name,
        'curso': course.localized_titulo(get_content_language(user)),
        'fecha': fecha,
        'dias': dias,
        'enlace': enlace,
    }


def enviar_aviso_caducidad(enrollment):
    """
    Envía al alumno el aviso de que su matrícula caduca pronto y la marca como avisada.

    Si el envío falla, la excepción sube y la matrícula queda sin marcar.
    """
    contexto = contexto_aviso_caducidad(enrollment)
    enviar(
        'aviso_caducidad',
        contexto,
        [enrollment.user.email],
        tipo=SentEmail.Tipo.CADUCIDAD,
    )

    # update() y no save(): save() asigna el rol, crea avances y puede emitir el certificado.
    Enrollment.objects.filter(pk=enrollment.pk).update(
        aviso_caducidad_para=enrollment.expiration_date,
    )


def enviar_bienvenida(user):
    """
    Envía el correo de bienvenida a quien acaba de crear su cuenta (SPEC 13).

    Devuelve True si se envió. Si falla, lo escribe en el log y devuelve False: la cuenta ya
    está creada y el registro sigue. El fallo queda también en SentEmail.
    """
    contexto = {
        'nombre': user.name,
        'enlace': settings.SITE_URL + reverse('accounts:profile'),
    }
    try:
        enviar('bienvenida', contexto, [user.email], tipo=SentEmail.Tipo.BIENVENIDA)
    except Exception:
        logger.exception('Bienvenida: no se pudo enviar el correo al usuario %s', user.pk)
        return False
    return True
