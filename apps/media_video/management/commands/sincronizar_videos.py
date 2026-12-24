from django.core.management.base import BaseCommand, CommandError

from apps.media_video import bunny
from apps.media_video.models import DIAS_RESTAURABLE, Video
from apps.media_video.services import (
    abandonar_subida,
    actualizar_video,
    borrar_en_bunny,
    guids_por_retirar,
    recursos_eliminados_vencidos,
    retirar_videos,
    subidas_abandonadas,
    videos_por_borrar,
)


class Command(BaseCommand):
    help = (
        'SPEC 14 · actualiza el estado de los vídeos en Bunny y borra los reemplazados, los '
        f'fallidos y los de recursos eliminados hace más de {DIAS_RESTAURABLE} días. '
        'Termina con código 1 si falla alguna llamada a Bunny.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Lista lo que haría, sin llamar a Bunny ni cambiar nada.',
        )

    def handle(self, *args, **options):
        if not bunny.esta_configurado():
            self.stdout.write('Bunny sin configurar: nada que sincronizar.')
            return
        if options['dry_run']:
            self._simular()
            return

        listos = con_error = borrados = fallos = 0

        # 1. Estados.
        sin_consultar = set()
        for video in list(Video.objects.filter(estado__in=Video.EN_CURSO).order_by('pk')):
            if not actualizar_video(video):
                fallos += 1
                sin_consultar.add(video.pk)
                self.stderr.write(f'Sin consultar: {video} ({video.guid})')
            elif video.estado == Video.Estado.LISTO:
                listos += 1
                self.stdout.write(f'Listo: {video}')
            elif video.estado == Video.Estado.ERROR:
                con_error += 1
                self.stdout.write(f'Con error: {video} — {video.ultimo_error}')

        # 2. Abandonados. Si Bunny no respondió, no se sabe si la subida terminó: se espera.
        for pk in list(subidas_abandonadas().values_list('pk', flat=True)):
            if pk not in sin_consultar and abandonar_subida(pk):
                con_error += 1
        en_proceso = Video.objects.filter(estado__in=Video.EN_CURSO).count()

        # 3. Recursos eliminados.
        for pk in list(recursos_eliminados_vencidos().values_list('pk', flat=True)):
            retirar_videos(pk)

        # 4. Borrados.
        for pk in list(videos_por_borrar().order_by('pk').values_list('pk', flat=True)):
            resultado = borrar_en_bunny(pk)
            if resultado is True:
                borrados += 1
            elif resultado is False:
                fallos += 1
                self.stderr.write(f'Sin borrar: {Video.objects.get(pk=pk).guid}')

        self.stdout.write(
            f'Listos: {listos}. En proceso: {en_proceso}. Con error: {con_error}. '
            f'Borrados: {borrados}. Fallos de conexión: {fallos}.'
        )
        if fallos:
            raise CommandError('Falló alguna llamada a Bunny. Se reintenta en la siguiente ejecución.')

    def _simular(self):
        abandonadas = set(subidas_abandonadas().values_list('pk', flat=True))
        for video in Video.objects.filter(estado__in=Video.EN_CURSO).order_by('pk'):
            self.stdout.write(f'Consultaría: {video} ({video.guid})')
            if video.pk in abandonadas:
                self.stdout.write(
                    f'Si sigue sin terminar, la daría por abandonada y la borraría: {video.guid}'
                )
        por_borrar = set()
        for recurso in recursos_eliminados_vencidos():
            for guid in sorted(guids_por_retirar(recurso)):
                self.stdout.write(f'Marcaría para borrar: {guid} (recurso eliminado «{recurso}»)')
                por_borrar.add(guid)
        por_borrar.update(videos_por_borrar().values_list('guid', flat=True))
        for guid in sorted(por_borrar):
            self.stdout.write(f'Borraría: {guid}')
        self.stdout.write('Simulación: no se llamó a Bunny ni se cambió nada.')
