"""SPEC 14, paso 2: modelo Video, cliente de Bunny y actualizar_video."""
import json
import logging
from datetime import timedelta
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Course, Module, Resource
from apps.media_video import bunny
from apps.media_video.models import Video
from apps.media_video.services import ERROR_AL_PROCESAR, ERROR_NO_EXISTE, actualizar_video

CLAVE = 'clave-secreta-de-bunny'
CONFIGURADO = override_settings(
    BUNNY_LIBRARY_ID='759', BUNNY_API_KEY=CLAVE, BUNNY_EMBED_TOKEN_TTL=3600,
)
URLOPEN = 'apps.media_video.bunny.urlopen'


def respuesta(**datos):
    return BytesIO(json.dumps(datos).encode('utf-8'))


def error_http(codigo):
    return HTTPError('https://video.bunnycdn.com', codigo, 'x', {}, None)


@CONFIGURADO
class ClienteBunnyTests(SimpleTestCase):
    def test_la_firma_coincide_con_un_valor_calculado_aparte(self):
        # printf '759clave-secreta-de-bunny1766600000abc-123' | sha256sum
        self.assertEqual(bunny.firmar_subida('abc-123', 1766600000), 'c155e261b6662a418e54e041ce2538e5d1cf0f4e4c28c57068fae7a4d690d67a')

    def test_crear_video(self):
        with patch(URLOPEN, return_value=respuesta(guid='abc')) as urlopen:
            self.assertEqual(bunny.crear_video('Curso / Módulo'), 'abc')
        peticion = urlopen.call_args.args[0]
        self.assertEqual(peticion.full_url, 'https://video.bunnycdn.com/library/759/videos')
        self.assertEqual(peticion.get_method(), 'POST')
        self.assertEqual(peticion.get_header('Accesskey'), CLAVE)
        self.assertEqual(json.loads(peticion.data), {'title': 'Curso / Módulo'})
        self.assertEqual(urlopen.call_args.kwargs['timeout'], 10)

    def test_cada_status_da_su_estado(self):
        esperados = {
            0: None, 1: 'procesando', 2: 'procesando', 3: 'procesando', 4: 'listo',
            5: 'error', 6: 'error', 7: 'procesando', 8: 'procesando',
        }
        for status, estado in esperados.items():
            with self.subTest(status=status), \
                    patch(URLOPEN, return_value=respuesta(status=status, encodeProgress=45)):
                self.assertEqual(bunny.consultar_video('abc'), (estado, 45))

    def test_un_404_al_consultar_y_al_borrar(self):
        with patch(URLOPEN, side_effect=error_http(404)):
            with self.assertRaises(bunny.VideoNoExiste):
                bunny.consultar_video('abc')
            bunny.borrar_video('abc')  # cuenta como borrado

    def test_otro_error_al_borrar_se_lanza(self):
        with patch(URLOPEN, side_effect=error_http(500)), self.assertRaises(bunny.ErrorBunny):
            bunny.borrar_video('abc')

    def test_respuestas_inesperadas(self):
        for cuerpo in (b'<html>', b'[]', b'{}', b'{"status": 99}'):
            with self.subTest(cuerpo=cuerpo), patch(URLOPEN, return_value=BytesIO(cuerpo)), \
                    self.assertRaises(bunny.ErrorBunny):
                bunny.consultar_video('abc')
        with patch(URLOPEN, return_value=respuesta()), self.assertRaises(bunny.ErrorBunny):
            bunny.crear_video('x')

    def test_la_api_key_no_aparece_en_el_error(self):
        fallos = (
            error_http(401), URLError(f'fallo con {CLAVE}'), TimeoutError(CLAVE),
            ValueError(f'Invalid header value {CLAVE}'),
        )
        for fallo in fallos:
            with self.subTest(fallo=type(fallo).__name__), patch(URLOPEN, side_effect=fallo):
                with self.assertRaises(bunny.ErrorBunny) as ctx:
                    bunny.consultar_video('abc')
                self.assertNotIn(CLAVE, str(ctx.exception))
                # Sin encadenar: la original tampoco sale en un traceback del log.
                self.assertTrue(ctx.exception.__suppress_context__)

    def test_sin_configurar_no_llama(self):
        with override_settings(BUNNY_API_KEY=''), patch(URLOPEN) as urlopen:
            self.assertFalse(bunny.esta_configurado())
            with self.assertRaises(bunny.ErrorBunny):
                bunny.consultar_video('abc')
        urlopen.assert_not_called()


@CONFIGURADO
class ActualizarVideoTests(TestCase):
    def setUp(self):
        course = Course.objects.create(slug='c', titulo_es='C')
        module = Module.objects.create(course=course, slug='m', titulo_es='M')
        self.resource = Resource.objects.create(
            module=module, tipo=Resource.Tipo.VIDEO, titulo_es='V',
        )

    def video(self, guid, estado=Video.Estado.PROCESANDO, **extra):
        return Video.objects.create(resource=self.resource, guid=guid, estado=estado, **extra)

    def actualizar(self, video, status=4, progreso=100):
        with patch(URLOPEN, return_value=respuesta(status=status, encodeProgress=progreso)):
            return actualizar_video(video)

    def assertEnUso(self, guid):
        self.assertEqual(Resource.all_objects.get(pk=self.resource.pk).video_ref, guid)

    def assertSeBorraEn(self, video, segundos):
        video.refresh_from_db()
        self.assertIsNotNone(video.borrar_desde)
        diferencia = video.borrar_desde - timezone.now() - timedelta(seconds=segundos)
        self.assertLess(abs(diferencia.total_seconds()), 60)

    def test_al_quedar_listo_reemplaza_al_anterior(self):
        viejo = self.video('viejo')
        self.actualizar(viejo)
        self.assertEnUso('viejo')
        self.assertIsNotNone(viejo.listo_en)
        nuevo = self.video('nuevo')
        self.actualizar(nuevo, status=3, progreso=45)
        self.assertEqual((nuevo.estado, nuevo.progreso), ('procesando', 45))
        self.assertEnUso('viejo')
        self.actualizar(nuevo)
        self.assertEnUso('nuevo')
        self.assertSeBorraEn(viejo, 3600)
        self.assertIsNone(nuevo.borrar_desde)

    def test_un_identificador_escrito_a_mano_queda_en_el_historial(self):
        Resource.objects.filter(pk=self.resource.pk).update(video_ref='a-mano')
        self.actualizar(self.video('nuevo'))
        self.assertSeBorraEn(Video.objects.get(guid='a-mano', nombre_archivo=''), 3600)

    def test_un_pending_se_reemplaza_sin_crear_fila(self):
        Resource.objects.filter(pk=self.resource.pk).update(video_ref='pending://x')
        self.actualizar(self.video('nuevo'))
        self.assertEnUso('nuevo')
        self.assertEqual(Video.objects.count(), 1)

    def test_si_falla_se_conserva_el_anterior(self):
        self.actualizar(self.video('viejo'))
        nuevo = self.video('nuevo')
        self.actualizar(nuevo, status=5)
        self.assertEqual((nuevo.estado, nuevo.ultimo_error), ('error', ERROR_AL_PROCESAR))
        self.assertEnUso('viejo')
        self.assertSeBorraEn(nuevo, 0)
        self.assertIsNone(Video.objects.get(guid='viejo').borrar_desde)

    def test_un_404_es_un_error(self):
        video = self.video('v')
        with patch(URLOPEN, side_effect=error_http(404)):
            self.assertTrue(actualizar_video(video))
        self.assertEqual((video.estado, video.ultimo_error), ('error', ERROR_NO_EXISTE))

    def test_con_dos_subidas_seguidas_gana_la_ultima(self):
        for primero_en_terminar in (0, 1):
            with self.subTest(primero_en_terminar=primero_en_terminar):
                Video.objects.all().delete()
                Resource.objects.filter(pk=self.resource.pk).update(video_ref='')
                videos = [self.video('uno'), self.video('dos')]
                self.actualizar(videos[primero_en_terminar])
                self.actualizar(videos[1 - primero_en_terminar])
                self.assertEnUso('dos')
                self.assertSeBorraEn(videos[0], 3600)
                self.assertIsNone(Video.objects.get(guid='dos').borrar_desde)

    def test_un_fallo_de_conexion_no_cambia_nada(self):
        video = self.video('v', progreso=30)
        logging.disable(logging.WARNING)
        self.addCleanup(logging.disable, logging.NOTSET)
        with patch(URLOPEN, side_effect=URLError('sin red')):
            self.assertFalse(actualizar_video(video))
        video.refresh_from_db()
        self.assertEqual((video.estado, video.progreso), ('procesando', 30))
        self.assertEnUso('')

    def test_creado_en_bunny_no_cambia_el_estado(self):
        for estado in Video.EN_CURSO:
            with self.subTest(estado=estado):
                video = self.video(f'v-{estado}', estado=estado)
                self.actualizar(video, status=0, progreso=0)
                self.assertEqual(video.estado, estado)

    def test_un_recurso_eliminado_tambien_recibe_su_video(self):
        video = self.video('v')
        self.resource.delete()
        self.actualizar(video)
        self.assertEnUso('v')

    def test_un_video_terminado_no_se_consulta(self):
        with patch(URLOPEN) as urlopen:
            actualizar_video(self.video('v', estado=Video.Estado.LISTO))
        urlopen.assert_not_called()


class VideoAdminTests(TestCase):
    def test_solo_lectura(self):
        admin = get_user_model().objects.create_superuser(
            email='admin@test.com', password='Secreta123!', name='Admin',
            phone='3000000000', position='Admin',
        )
        self.client.force_login(admin)
        video = Video.objects.create(guid='abc', nombre_archivo='clase.mp4')
        lista = reverse('admin:media_video_video_changelist')
        ficha = reverse('admin:media_video_video_change', args=[video.pk])

        self.assertContains(self.client.get(lista, {'q': 'clase'}), 'clase.mp4')
        self.assertEqual(self.client.get(ficha).status_code, 200)
        self.assertEqual(self.client.post(ficha, {'guid': 'otro'}).status_code, 403)
        self.assertEqual(
            self.client.get(reverse('admin:media_video_video_add')).status_code, 403,
        )
        borrar = reverse('admin:media_video_video_delete', args=[video.pk])
        self.assertEqual(self.client.post(borrar, {'post': 'yes'}).status_code, 403)
        self.client.post(lista, {
            'action': 'delete_selected', '_selected_action': [str(video.pk)], 'post': 'yes',
        })
        video.refresh_from_db()
        self.assertEqual(video.guid, 'abc')
