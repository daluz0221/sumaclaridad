"""SPEC 14, paso 4: subida de vídeo desde el admin y estado del vídeo."""
import hashlib
import time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.catalog import video_admin as va
from apps.catalog.models import Course, Module, Resource
from apps.media_video import bunny
from apps.media_video.models import VIDEO_MAX_BYTES, Video

E = Video.Estado
CLAVE = 'clave-secreta-de-bunny'


@override_settings(
    BUNNY_LIBRARY_ID='759', BUNNY_API_KEY=CLAVE, BUNNY_TOKEN_SECURITY_KEY='token',
)
class Base(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            email='admin@test.com', password='Secreta123!', name='Admin',
            phone='3000000000', position='Admin',
        )
        self.client.force_login(self.admin)
        self.course = Course.objects.create(slug='c', titulo_es='Curso')
        self.module = Module.objects.create(course=self.course, slug='m', titulo_es='Módulo')
        self.resource = Resource.objects.create(
            module=self.module, tipo=Resource.Tipo.VIDEO, titulo_es='Clase',
        )
        parche = patch.object(bunny, 'urlopen', side_effect=AssertionError('llamada a Bunny'))
        parche.start()
        self.addCleanup(parche.stop)

    def url(self, nombre, *args):
        return reverse(f'admin:catalog_resource_video_{nombre}', args=args or [self.resource.pk])

    def crear(self, nombre='clase.MP4', tamano=1000, client=None, resource=None):
        pk = (resource or self.resource).pk
        return (client or self.client).post(
            self.url('crear', pk), {'nombre': nombre, 'tamano': tamano},
        )

    def video(self, guid='nuevo', **extra):
        return Video.objects.create(resource=self.resource, guid=guid, **extra)

    def en_uso(self, guid='actual'):
        Resource.objects.filter(pk=self.resource.pk).update(video_ref=guid)
        self.resource.refresh_from_db()

    def ficha(self):
        return self.client.get(reverse('admin:catalog_resource_change', args=[self.resource.pk]))

    def modulo(self):
        return self.client.get(reverse('admin:catalog_module_change', args=[self.module.pk]))


class CrearSubidaTests(Base):
    def test_devuelve_la_firma_y_crea_el_video(self):
        with patch.object(bunny, 'crear_video', return_value='guid-1') as crear:
            response = self.crear()
        self.assertEqual(response.status_code, 200)
        crear.assert_called_once_with('Curso / Módulo / Clase')
        datos = response.json()
        self.assertEqual(datos['endpoint'], 'https://video.bunnycdn.com/tusupload')
        self.assertEqual((datos['guid'], datos['libreria']), ('guid-1', '759'))
        self.assertAlmostEqual(datos['expira'], time.time() + 24 * 3600, delta=60)
        esperada = hashlib.sha256(f'759{CLAVE}{datos["expira"]}guid-1'.encode()).hexdigest()
        self.assertEqual(datos['firma'], esperada)
        self.assertNotContains(response, CLAVE)

        video = Video.objects.get()
        self.assertEqual(
            (video.resource, video.guid, video.estado, video.nombre_archivo, video.tamano,
             video.subido_por),
            (self.resource, 'guid-1', E.SUBIENDO, 'clase.MP4', 1000, self.admin),
        )
        self.assertEqual(datos['url_subido'], self.url('subido', self.resource.pk, video.pk))

    def test_archivos_rechazados_sin_llamar_a_bunny(self):
        casos = (
            ('clase.avi', 1000, va.VIDEO_EXTENSION),
            ('mp4', 1000, va.VIDEO_EXTENSION),
            ('clase.mp4', 0, va.VIDEO_VACIO),
            ('clase.mp4', 'x', va.VIDEO_VACIO),
            ('clase.mp4', VIDEO_MAX_BYTES + 1, va.VIDEO_GRANDE),
        )
        for nombre, tamano, mensaje in casos:
            with self.subTest(nombre=nombre, tamano=tamano), \
                    patch.object(bunny, 'crear_video') as crear:
                response = self.crear(nombre, tamano)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {'error': mensaje})
                crear.assert_not_called()
        self.assertFalse(Video.objects.exists())

    def test_justo_5_gb_se_acepta(self):
        with patch.object(bunny, 'crear_video', return_value='g'):
            self.assertEqual(self.crear(tamano=VIDEO_MAX_BYTES).status_code, 200)

    def test_si_bunny_falla_no_queda_ningun_video(self):
        with patch.object(bunny, 'crear_video', side_effect=bunny.ErrorBunny('x')), \
                self.assertLogs('apps.catalog.video_admin', 'WARNING'):
            response = self.crear()
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json(), {'error': va.BUNNY_NO_RESPONDE})
        self.assertFalse(Video.objects.exists())

    def test_sin_configurar(self):
        with override_settings(BUNNY_API_KEY=''):
            self.assertEqual(self.crear().json(), {'error': va.FALTA_BUNNY})


class PermisosTests(Base):
    def urls(self):
        video = self.video()
        return [
            self.url('crear'), self.url('estado'), self.url('subido', self.resource.pk, video.pk),
        ]

    def usuario(self, email, **extra):
        return get_user_model().objects.create_user(
            email=email, password='Secreta123!', name='U', phone='3000000000', position='P', **extra,
        )

    def test_sin_permiso_alumno_y_sin_csrf(self):
        lector = self.usuario('lector@test.com', is_staff=True)
        lector.user_permissions.add(Permission.objects.get(codename='view_resource'))
        sin_csrf = Client(enforce_csrf_checks=True)
        sin_csrf.force_login(self.admin)
        clientes = [(sin_csrf, 403)]
        for user, codigo in ((lector, 403), (self.usuario('alumno@test.com'), 302)):
            client = Client()
            client.force_login(user)
            clientes.append((client, codigo))
        for url in self.urls():
            for client, codigo in clientes:
                with self.subTest(url=url, codigo=codigo):
                    response = client.post(url, {'nombre': 'a.mp4', 'tamano': 1})
                    self.assertEqual(response.status_code, codigo)
        self.assertEqual(Video.objects.get().estado, E.SUBIENDO)

    def test_solo_post(self):
        for url in self.urls():
            self.assertEqual(self.client.get(url).status_code, 405)

    def test_recurso_eliminado_inexistente_o_pdf(self):
        pdf = Resource.objects.create(module=self.module, tipo='pdf', titulo_es='PDF')
        self.assertEqual(self.crear(resource=pdf).status_code, 400)
        self.assertEqual(self.client.post(self.url('crear', 999999)).status_code, 404)
        self.resource.delete()
        self.assertEqual(self.crear().status_code, 404)


class SubidoYEstadoTests(Base):
    def test_subido_pasa_a_procesando(self):
        video = self.video()
        self.client.post(self.url('subido', self.resource.pk, video.pk))
        video.refresh_from_db()
        self.assertEqual(video.estado, E.PROCESANDO)

    def test_subido_no_cambia_otros_estados(self):
        video = self.video(estado=E.ERROR)
        self.client.post(self.url('subido', self.resource.pk, video.pk))
        video.refresh_from_db()
        self.assertEqual(video.estado, E.ERROR)

    def test_subido_no_acepta_el_video_de_otro_recurso(self):
        otro = Resource.objects.create(
            module=self.module, tipo='video', titulo_es='Otro', is_published=False,
        )
        video = Video.objects.create(resource=otro, guid='ajeno')
        response = self.client.post(self.url('subido', self.resource.pk, video.pk))
        self.assertEqual(response.status_code, 404)
        video.refresh_from_db()
        self.assertEqual(video.estado, E.SUBIENDO)

    def test_estado_consulta_hasta_que_esta_listo(self):
        self.video(estado=E.PROCESANDO)
        with patch.object(bunny, 'consultar_video', return_value=(E.PROCESANDO, 45)):
            datos = self.client.post(self.url('estado')).json()
        self.assertEqual(datos, {
            'html': 'Procesando en Bunny: 45 %. Ya puedes cerrar esta página.',
            'boton': 'Subir vídeo', 'en_curso': True,
        })
        with patch.object(bunny, 'consultar_video', return_value=(E.LISTO, 100)):
            datos = self.client.post(self.url('estado')).json()
        self.assertIn('Vídeo listo · <a href="https://', datos['html'])
        self.assertEqual((datos['boton'], datos['en_curso']), ('Reemplazar vídeo', False))
        self.resource.refresh_from_db()
        self.assertEqual(self.resource.video_ref, 'nuevo')


class PanelTests(Base):
    def test_recurso_sin_guardar(self):
        self.assertContains(
            self.client.get(reverse('admin:catalog_resource_add')), va.GUARDA_ANTES,
        )

    def test_recurso_que_no_es_video(self):
        Resource.objects.filter(pk=self.resource.pk).update(tipo='texto')
        self.assertContains(self.ficha(), va.SOLO_VIDEO)

    def test_sin_configurar(self):
        with override_settings(BUNNY_API_KEY=''):
            response = self.ficha()
        self.assertContains(response, va.FALTA_BUNNY)
        self.assertNotContains(response, 'data-video-subir')

    def test_listo_para_subir_y_para_reemplazar(self):
        response = self.ficha()
        self.assertContains(response, 'Subir vídeo</button>')
        self.assertContains(response, 'Sin vídeo')
        self.assertContains(response, '<noscript>')
        self.assertContains(response, 'js/vendor/tus.min.js')
        self.assertContains(response, 'js/video_admin.js')
        self.assertNotContains(response, CLAVE)
        self.en_uso()
        self.assertContains(self.ficha(), 'Reemplazar vídeo</button>')

    def test_procesando(self):
        self.video(estado=E.PROCESANDO, progreso=45)
        self.assertContains(
            self.ficha(), 'Procesando en Bunny: 45 %. Ya puedes cerrar esta página.',
        )

    def test_un_recurso_eliminado_muestra_el_estado_sin_boton(self):
        self.resource.delete()
        response = self.ficha()
        self.assertContains(response, 'Sin vídeo')
        self.assertNotContains(response, 'data-video-subir')


class EstadoVideoTests(Base):
    def test_sin_video_en_uso(self):
        casos = (
            ({'estado': E.SUBIENDO}, 'Subiendo'),
            ({'estado': E.PROCESANDO, 'progreso': 45}, 'Procesando (45 %)'),
            ({'estado': E.ERROR, 'ultimo_error': 'Falló.'}, 'Error: Falló. Vuelve a subirlo.'),
            # Ya borrado en Bunny por el comando: el motivo se sigue viendo.
            ({'estado': E.BORRADO, 'ultimo_error': 'Falló.'}, 'Error: Falló. Vuelve a subirlo.'),
            ({'estado': E.BORRADO, 'listo_en': timezone.now()}, 'Sin vídeo'),
        )
        self.assertEqual(va.texto_estado(self.resource), 'Sin vídeo')
        self.resource.video_ref = 'pending://x'
        self.assertEqual(va.texto_estado(self.resource), 'Sin vídeo')
        for campos, texto in casos:
            with self.subTest(campos=campos):
                Video.objects.all().delete()
                self.video(**campos)
                self.assertEqual(va.texto_estado(self.resource), texto)

    def test_con_video_en_uso_se_ven_los_dos(self):
        self.en_uso()
        self.video('actual', estado=E.LISTO)
        texto = va.texto_estado(self.resource)
        self.assertRegex(texto, r'^Vídeo listo · <a href="https://[^"]+"[^>]*>Ver vídeo</a>$')
        # Sin esto, el enlace llega a Bunny sin dominio de origen y responde 403.
        self.assertIn('referrerpolicy="strict-origin-when-cross-origin"', texto)
        nuevo = self.video(estado=E.PROCESANDO, progreso=45)
        self.assertTrue(
            va.texto_estado(self.resource).endswith(
                'Ver vídeo</a> · Vídeo nuevo: procesando (45 %)'),
        )
        Video.objects.filter(pk=nuevo.pk).update(estado=E.ERROR, ultimo_error='<b>Falló</b>.')
        self.assertTrue(
            va.texto_estado(self.resource).endswith(
                'Vídeo nuevo: error: &lt;b&gt;Falló&lt;/b&gt;. Vuelve a subirlo.'),
        )

    def test_columna_del_inline(self):
        response = self.modulo()
        enlace = reverse('admin:catalog_resource_change', args=[self.resource.pk])
        self.assertContains(response, 'Guarda para subir el vídeo')
        self.assertContains(
            response, f'<a href="{enlace}" target="_blank" rel="noopener">Subir vídeo</a>',
        )
        self.en_uso()
        self.assertContains(self.modulo(), 'Cambiar vídeo</a>')
        Resource.objects.filter(pk=self.resource.pk).update(tipo='texto')
        self.assertNotContains(self.modulo(), 'Cambiar vídeo</a>')


class VideoRefOcultoTests(Base):
    def test_no_se_ve(self):
        self.en_uso()
        self.assertNotContains(self.ficha(), 'video_ref')
        self.assertNotContains(self.modulo(), 'video_ref')

    def test_guardar_el_recurso_no_lo_cambia(self):
        self.en_uso()
        response = self.client.post(
            reverse('admin:catalog_resource_change', args=[self.resource.pk]),
            {'module': self.module.pk, 'tipo': 'video', 'order': 1, 'titulo_es': 'Editado',
             'is_published': 'on', 'video_ref': 'otro'},
        )
        self.assertEqual(response.status_code, 302)
        self.resource.refresh_from_db()
        self.assertEqual((self.resource.titulo_es, self.resource.video_ref), ('Editado', 'actual'))

    def test_guardar_el_modulo_no_lo_cambia(self):
        self.en_uso()
        response = self.client.post(
            reverse('admin:catalog_module_change', args=[self.module.pk]),
            {
                'course': self.course.pk, 'slug': 'm', 'order': 1, 'titulo_es': 'Módulo',
                'is_published': 'on',
                'resources-TOTAL_FORMS': 1, 'resources-INITIAL_FORMS': 1,
                'resources-MIN_NUM_FORMS': 0, 'resources-MAX_NUM_FORMS': 1000,
                'resources-0-id': self.resource.pk, 'resources-0-module': self.module.pk,
                'resources-0-tipo': 'video', 'resources-0-order': 1,
                'resources-0-titulo_es': 'Editado', 'resources-0-is_published': 'on',
                'resources-0-video_ref': 'otro',
            },
        )
        self.assertEqual(response.status_code, 302)
        self.resource.refresh_from_db()
        self.assertEqual((self.resource.titulo_es, self.resource.video_ref), ('Editado', 'actual'))

    def test_un_video_listo_mientras_se_guarda_no_se_pierde(self):
        from apps.catalog.forms import ResourceAdminForm

        form = ResourceAdminForm(
            {'module': self.module.pk, 'tipo': 'video', 'order': 1, 'titulo_es': 'Editado'},
            instance=Resource.objects.get(pk=self.resource.pk),
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.en_uso('recien-listo')
        form.save()
        self.resource.refresh_from_db()
        self.assertEqual(self.resource.video_ref, 'recien-listo')
