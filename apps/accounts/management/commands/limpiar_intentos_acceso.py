from datetime import timedelta

from axes.models import AccessAttempt, AccessFailureLog
from django.core.management.base import BaseCommand
from django.utils import timezone

DIAS_CONSERVAR_INTENTOS = 30


class Command(BaseCommand):
    help = (
        f'Borra los intentos de acceso fallidos de django-axes (AccessAttempt y '
        f'AccessFailureLog) de más de {DIAS_CONSERVAR_INTENTOS} días. '
        f'Las IP son datos personales (RGPD, SPEC 10).'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Solo cuenta los registros que se borrarían, sin borrar nada.',
        )

    def handle(self, *args, **options):
        limite = timezone.now() - timedelta(days=DIAS_CONSERVAR_INTENTOS)
        intentos = AccessAttempt.objects.filter(attempt_time__lt=limite)
        fallos = AccessFailureLog.objects.filter(attempt_time__lt=limite)

        if options['dry_run']:
            self.stdout.write(
                f'Simulación: se borrarían {intentos.count()} intento(s) y '
                f'{fallos.count()} registro(s) de fallos de más de {DIAS_CONSERVAR_INTENTOS} días.'
            )
            return

        # Se cuenta por modelo: el total de delete() incluye las filas en cascada (caducidades).
        borrados_intentos = intentos.delete()[1].get(AccessAttempt._meta.label, 0)
        borrados_fallos = fallos.delete()[1].get(AccessFailureLog._meta.label, 0)
        self.stdout.write(
            f'Borrados {borrados_intentos} intento(s) y {borrados_fallos} registro(s) de fallos '
            f'de más de {DIAS_CONSERVAR_INTENTOS} días.'
        )
