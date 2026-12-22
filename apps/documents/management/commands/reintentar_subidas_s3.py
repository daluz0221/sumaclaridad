import logging

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.documents.models import MAX_INTENTOS, SubidaPendiente
from apps.documents.storage import FaltaCopiaLocal, subir_pendiente

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        'SPEC 12 · reintenta subir a S3 los archivos que quedaron en copia local. '
        f'Tras {MAX_INTENTOS} intentos fallidos, la subida queda "agotada". '
        'Termina con código 1 si algún intento falla o si hay alguna agotada.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Lista las subidas pendientes, sin subir ni cambiar nada.',
        )

    def handle(self, *args, **options):
        if not settings.AWS_S3_BUCKET:
            self.stdout.write('Sin bucket configurado: nada que reintentar.')
            return

        pendientes = SubidaPendiente.objects.filter(
            estado=SubidaPendiente.Estado.PENDIENTE,
        ).order_by('creada')

        if options['dry_run']:
            total = 0
            for subida in pendientes:
                total += 1
                self.stdout.write(f'Pendiente: {subida.key} ({subida.intentos} intento(s))')
            self.stdout.write(f'Simulación: {total} subida(s) pendiente(s).')
            return

        subidas = fallidas = agotadas = 0
        for pk in list(pendientes.values_list('pk', flat=True)):
            resultado = self._reintentar(pk)
            if resultado == 'subida':
                subidas += 1
            elif resultado == 'fallida':
                fallidas += 1
            elif resultado == 'agotada':
                fallidas += 1
                agotadas += 1

        self.stdout.write(f'Subidas: {subidas}. Fallidas: {fallidas}. Agotadas: {agotadas}.')

        hay_agotadas = SubidaPendiente.objects.filter(estado=SubidaPendiente.Estado.AGOTADA).exists()
        if fallidas or hay_agotadas:
            raise CommandError('Hay subidas a S3 que fallaron o están agotadas.')

    def _reintentar(self, pk):
        """Un intento sobre una fila bloqueada. Devuelve 'subida', 'fallida', 'agotada' o None."""
        with transaction.atomic():
            subida = (
                SubidaPendiente.objects
                .select_for_update(skip_locked=True)
                .filter(pk=pk, estado=SubidaPendiente.Estado.PENDIENTE)
                .first()
            )
            if subida is None:  # otra ejecución la tiene o ya no está pendiente
                return None

            subida.intentos += 1
            subida.ultimo_intento = timezone.now()
            try:
                subir_pendiente(subida)
            except FaltaCopiaLocal:
                logger.error('Subida a S3 agotada: falta la copia local de %s.', subida.key)
                self.stderr.write(f'Agotada: {subida.key} — Falta la copia local.')
                return 'agotada'
            except Exception as exc:
                if subida.intentos >= MAX_INTENTOS:
                    subida.estado = SubidaPendiente.Estado.AGOTADA
                    subida.save()
                    logger.error(
                        'Subida a S3 agotada tras %s intentos: %s (%s).', subida.intentos, subida.key, exc,
                    )
                    self.stderr.write(f'Agotada: {subida.key} — {exc}')
                    return 'agotada'
                self.stderr.write(f'Fallida: {subida.key} — {exc}')
                return 'fallida'

            self.stdout.write(f'Subida: {subida.key}')
            return 'subida'
