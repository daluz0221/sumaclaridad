from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.notifications.correos import enviar
from apps.notifications.models import SentEmail


class Command(BaseCommand):
    help = (
        'Comprueba el sistema de correos con un envío real a CORREO_LUFEP_VALIDACION. '
        'Se ejecuta en cada arranque del contenedor (docker/entrypoint.sh).'
    )

    def handle(self, *args, **options):
        destinatario = settings.CORREO_LUFEP_VALIDACION
        if not destinatario:
            self.stdout.write('CORREO_LUFEP_VALIDACION está vacío: no se envía la verificación.')
            return

        contexto = {
            'fecha': timezone.localtime().strftime('%d/%m/%Y %H:%M:%S %Z'),
            'motor': settings.MOTOR_CORREO,
        }
        try:
            enviar('verificacion', contexto, [destinatario], tipo=SentEmail.Tipo.VERIFICACION)
        except Exception as exc:
            raise CommandError(f'No se pudo enviar el correo de verificación: {exc}') from exc

        # El proveedor lo ha aceptado; que haya llegado solo se confirma en el buzón.
        self.stdout.write(
            f'Correo de verificación enviado a {destinatario}. Comprueba que ha llegado.'
        )
