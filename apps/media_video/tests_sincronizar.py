"""SPEC 14, paso 3: comando sincronizar_videos y aviso al eliminar."""
import logging
from datetime import timedelta
from io import StringIO
from unittest.mock import DEFAULT, patch

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Course, Module, Resource
from apps.media_video import bunny
from apps.media_video.models import Video

E = Video.Estado
SIN_CAMBIOS = (None, 0)


class Base(TestCase):
    def setUp(self):
        self.course = Course.objects.create(slug='c', titulo_es='C')
        self.module = Module.objects.create(course=self.course, slug='m', titulo_es='M')
        Module.objects.create(course=self.course, slug='otro', titulo_es='Otro')
        self.resource = self.recurso('V')

    def recurso(self, titulo, **extra):
        return Resource.objects.create(
            module=self.module, tipo=Resource.Tipo.VIDEO, titulo_es=titulo, **extra,
        )

    def en_uso(self, guid, resource=None, fila=True):
        resource = resource or self.resource
        Resource.all_objects.filter(pk=resource.pk).update(video_ref=guid)
        if fila:
            return Video.objects.create(resource=resource, guid=guid, estado=E.LISTO)

    def video_ref(self):
        return Resource.all_objects.get(pk=self.resource.pk).video_ref


@override_settings(BUNNY_LIBRARY_ID='759', BUNNY_API_KEY='clave', BUNNY_EMBED_TOKEN_TTL=3600)
class SincronizarVideosTests(Base):
    def setUp(self):
        super().setUp()
        logging.disable(logging.WARNING)
        self.addCleanup(logging.disable, logging.NOTSET)
        parche = patch.multiple(
            bunny,
            consultar_video=DEFAULT, borrar_video=DEFAULT, urlopen=DEFAULT,
        )
        simulados = parche.start()
        self.addCleanup(parche.stop)
        self.consultar = simulados['consultar_video']
        self.consultar.return_value = SIN_CAMBIOS
        self.borrar = simulados['borrar_video']

    def lanzar(self, *args):
        salida = StringIO()
        call_command('sincronizar_videos', *args, stdout=salida, stderr=StringIO())
        return salida.getvalue()

    def eliminar(self, obj, dias):
        cuando = timezone.now() - timedelta(days=dias)
        with patch('core.soft_delete.timezone.now', return_value=cuando):
            type(obj).objects.get(pk=obj.pk).delete()

    def borrados(self):
        return [llamada.args[0] for llamada in self.borrar.call_args_list]

    def test_actualiza_los_que_estan_en_curso(self):
        otro = self.recurso('Otro', is_published=False)
        Video.objects.create(resource=self.resource, guid='a', estado=E.PROCESANDO)
        Video.objects.create(resource=otro, guid='b', estado=E.SUBIENDO)
        self.consultar.side_effect = lambda guid: (
            (E.LISTO, 100) if guid == 'a' else (E.PROCESANDO, 45)
        )
        salida = self.lanzar()
        self.assertEqual(self.video_ref(), 'a')
        self.assertEqual(Video.objects.get(guid='b').progreso, 45)
        self.assertIn(
            'Listos: 1. En proceso: 1. Con error: 0. Borrados: 0. Fallos de conexión: 0.', salida,
        )

    def test_una_subida_abandonada_pasa_a_error_y_se_borra(self):
        for guid, horas in (('vieja', 49), ('reciente', 47)):
            video = Video.objects.create(resource=self.resource, guid=guid)
            Video.objects.filter(pk=video.pk).update(
                creado=timezone.now() - timedelta(hours=horas),
            )
        self.assertIn('Con error: 1. Borrados: 1.', self.lanzar())
        vieja = Video.objects.get(guid='vieja')
        self.assertEqual((vieja.estado, vieja.ultimo_error), (E.BORRADO, 'La subida no terminó.'))
        self.assertIsNotNone(vieja.borrado_en)
        self.assertEqual(Video.objects.get(guid='reciente').estado, E.SUBIENDO)
        self.assertEqual(self.borrados(), ['vieja'])

    def test_sin_respuesta_de_bunny_no_se_da_por_abandonada(self):
        video = Video.objects.create(resource=self.resource, guid='v')
        Video.objects.filter(pk=video.pk).update(creado=timezone.now() - timedelta(hours=49))
        self.consultar.side_effect = bunny.ErrorBunny('sin red')
        with self.assertRaises(CommandError):
            self.lanzar()
        self.assertEqual(Video.objects.get().estado, E.SUBIENDO)

    def test_recursos_eliminados_hace_29_y_31_dias(self):
        for nombre in ('resource', 'module', 'course'):
            for dias, se_borra in ((29, False), (31, True)):
                with self.subTest(eliminado=nombre, dias=dias):
                    self.borrar.reset_mock()
                    guid = f'{nombre}-{dias}'
                    self.en_uso(guid)
                    self.eliminar(getattr(self, nombre), dias)
                    self.lanzar()
                    self.assertEqual(self.borrados(), [guid] if se_borra else [])
                    self.assertEqual(self.video_ref(), '' if se_borra else guid)
                    type(getattr(self, nombre)).all_objects.get(
                        pk=getattr(self, nombre).pk).restore()
                    Course.objects.update(is_published=True)
                    Video.objects.all().delete()

    def test_restaurado_a_tiempo_conserva_su_video(self):
        self.en_uso('v')
        self.eliminar(self.resource, 29)
        self.lanzar()
        Resource.all_objects.get(pk=self.resource.pk).restore()
        self.lanzar()
        self.assertEqual(self.video_ref(), 'v')
        self.borrar.assert_not_called()

    def test_un_identificador_escrito_a_mano_queda_en_el_historial(self):
        self.en_uso('a-mano', fila=False)
        self.eliminar(self.resource, 31)
        self.lanzar()
        self.assertEqual(self.borrados(), ['a-mano'])
        self.assertEqual(Video.objects.get(guid='a-mano').estado, E.BORRADO)

    def test_un_pending_no_se_toca(self):
        self.en_uso('pending://x', fila=False)
        self.eliminar(self.resource, 31)
        self.lanzar()
        self.assertEqual(self.video_ref(), 'pending://x')
        self.assertFalse(Video.objects.exists())

    def test_no_se_borra_el_que_usa_otro_recurso(self):
        otro = self.recurso('Otro', is_published=False)
        video = self.en_uso('compartido')
        self.en_uso('compartido', resource=otro, fila=False)
        self.eliminar(self.resource, 31)
        self.lanzar()
        # También si ya estaba marcado, p. ej. por un reemplazo.
        Video.objects.filter(pk=video.pk).update(borrar_desde=timezone.now())
        self.lanzar()
        video.refresh_from_db()
        self.borrar.assert_not_called()
        self.assertEqual((video.estado, video.borrar_desde), (E.LISTO, None))

    def test_un_reemplazado_espera_a_su_fecha(self):
        Video.objects.create(
            resource=self.resource, guid='v', estado=E.LISTO,
            borrar_desde=timezone.now() + timedelta(minutes=5),
        )
        self.lanzar()
        self.borrar.assert_not_called()

    def test_un_fallo_al_borrar_se_reintenta(self):
        Video.objects.create(
            resource=self.resource, guid='v', estado=E.ERROR, borrar_desde=timezone.now(),
        )
        self.borrar.side_effect = bunny.ErrorBunny('Bunny respondió 500.')
        with self.assertRaises(CommandError) as ctx:
            self.lanzar()
        self.assertEqual(ctx.exception.returncode, 1)
        video = Video.objects.get()
        self.assertEqual((video.estado, video.ultimo_error), (E.ERROR, 'Bunny respondió 500.'))
        self.borrar.side_effect = None
        self.lanzar()
        self.assertEqual(Video.objects.get().estado, E.BORRADO)

    def test_dry_run_no_llama_ni_cambia_nada(self):
        self.en_uso('a-mano', fila=False)
        self.eliminar(self.resource, 31)
        Video.objects.create(guid='curso', estado=E.PROCESANDO)
        Video.objects.create(guid='fallido', estado=E.ERROR, borrar_desde=timezone.now())
        antes = list(Video.objects.order_by('pk').values())
        salida = self.lanzar('--dry-run')
        for texto in ('Consultaría: curso', 'Marcaría para borrar: a-mano',
                      'Borraría: a-mano', 'Borraría: fallido'):
            self.assertIn(texto, salida)
        self.consultar.assert_not_called()
        self.borrar.assert_not_called()
        self.assertEqual(list(Video.objects.order_by('pk').values()), antes)
        self.assertEqual(self.video_ref(), 'a-mano')

    def test_sin_configurar_termina_bien(self):
        with override_settings(BUNNY_API_KEY=''):
            self.assertIn('Bunny sin configurar: nada que sincronizar.', self.lanzar())
        self.consultar.assert_not_called()


class AvisoAlEliminarTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(get_user_model().objects.create_superuser(
            email='admin@test.com', password='Secreta123!', name='Admin',
            phone='3000000000', position='Admin',
        ))

    def confirmaciones(self, obj):
        """La de la ficha y la de la acción masiva."""
        modelo = f'admin:catalog_{obj._meta.model_name}'
        yield self.client.get(reverse(f'{modelo}_delete', args=[obj.pk]))
        yield self.client.post(reverse(f'{modelo}_changelist'), {
            'action': 'delete_selected', '_selected_action': [str(obj.pk)],
        })

    def test_avisa_con_el_numero_de_videos(self):
        self.en_uso('uno')
        self.en_uso('dos', resource=self.recurso('Dos', is_published=False), fila=False)
        for obj, total in ((self.course, 2), (self.module, 2), (self.resource, 1)):
            for response in self.confirmaciones(obj):
                with self.subTest(obj=obj):
                    self.assertContains(
                        response,
                        f'{total} vídeo(s) se borrarán de Bunny dentro de 30 días. '
                        'Hasta entonces puedes restaurarlos.',
                    )

    def test_sin_videos_no_avisa(self):
        self.en_uso('pending://x', fila=False)
        Video.objects.create(resource=self.resource, guid='b', estado=E.BORRADO)
        for obj in (self.course, self.module, self.resource):
            for response in self.confirmaciones(obj):
                with self.subTest(obj=obj):
                    self.assertEqual(response.status_code, 200)
                    self.assertNotContains(response, 'de Bunny dentro de')
