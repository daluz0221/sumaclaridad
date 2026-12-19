from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.dateformat import format as format_date

from apps.catalog.i18n import get_content_language
from apps.enrollment.models import Enrollment

FORMATO_FECHA_LARGA = r'j \d\e F \d\e Y'


def _contexto_aviso_caducidad(enrollment):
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
    contexto = _contexto_aviso_caducidad(enrollment)
    asunto = ' '.join(
        render_to_string('notifications/aviso_caducidad_subject.txt', contexto).splitlines()
    ).strip()
    cuerpo = render_to_string('notifications/aviso_caducidad_email.txt', contexto)

    send_mail(
        asunto,
        cuerpo,
        settings.DEFAULT_FROM_EMAIL,
        [enrollment.user.email],
        fail_silently=False,
    )

    # update() y no save(): save() asigna el rol, crea avances y puede emitir el certificado.
    Enrollment.objects.filter(pk=enrollment.pk).update(
        aviso_caducidad_para=enrollment.expiration_date,
    )
