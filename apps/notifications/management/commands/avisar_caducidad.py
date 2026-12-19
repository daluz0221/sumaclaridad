from django.core.management.base import BaseCommand, CommandError

from apps.enrollment.models import DIAS_AVISO_CADUCIDAD, Enrollment
from apps.notifications.services import contexto_aviso_caducidad, enviar_aviso_caducidad


class Command(BaseCommand):
    help = (
        f'Envía un correo a cada alumno cuya matrícula vigente caduca en '
        f'{DIAS_AVISO_CADUCIDAD} días o menos, una sola vez por fecha de caducidad.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Lista las matrículas que se avisarían, sin enviar correos ni marcarlas.',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        enviados = 0
        fallos = 0

        for enrollment in Enrollment.objects.por_avisar_caducidad():
            datos = contexto_aviso_caducidad(enrollment)
            email = enrollment.user.email
            linea = f'{email} — {datos["curso"]} — caduca el {datos["fecha"]}'

            if dry_run:
                self.stdout.write(f'Se avisaría: {linea}')
                enviados += 1
                continue

            try:
                enviar_aviso_caducidad(enrollment)
            except Exception as exc:
                fallos += 1
                self.stderr.write(f'Error: {email} — {datos["curso"]}: {exc}')
                continue

            enviados += 1
            self.stdout.write(f'Avisado: {linea}')

        if dry_run:
            self.stdout.write(f'Simulación: {enviados} aviso(s) por enviar.')
            return

        self.stdout.write(f'Avisos enviados: {enviados}. Fallos: {fallos}.')
        if fallos:
            raise CommandError(f'{fallos} aviso(s) no se pudieron enviar.')
