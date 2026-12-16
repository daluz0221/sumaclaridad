from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase, override_settings

from apps.catalog.i18n import get_content_language

from apps.catalog.models import Course, Module, Resource


class CatalogModelTests(TestCase):
    def setUp(self):
        self.course = Course.objects.create(
            slug='jefes-a-punto',
            titulo_es='Jefes a Punto',
            titulo_en='',
        )

    def test_pick_fallback_a_espanol_si_en_vacio(self):
        self.assertEqual(self.course.localized_titulo('en'), 'Jefes a Punto')
        self.course.titulo_en = 'Leaders Ready'
        self.assertEqual(self.course.localized_titulo('en'), 'Leaders Ready')

    def test_slug_de_modulo_unico_por_curso_no_global(self):
        other = Course.objects.create(slug='otro', titulo_es='Otro')
        Module.objects.create(
            course=self.course, slug='intro', order=1, titulo_es='Intro A',
        )
        Module.objects.create(
            course=other, slug='intro', order=1, titulo_es='Intro B',
        )
        with self.assertRaises(IntegrityError):
            Module.objects.create(
                course=self.course, slug='intro', order=2, titulo_es='Dup',
            )

    def test_resource_tipos(self):
        module = Module.objects.create(
            course=self.course, slug='m1', order=1, titulo_es='M1',
        )
        Resource.objects.create(
            module=module, tipo=Resource.Tipo.PDF, order=1, titulo_es='P1',
        )
        Resource.objects.create(
            module=module, tipo=Resource.Tipo.PDF, order=2, titulo_es='P2',
        )
        self.assertEqual(module.resources.filter(tipo=Resource.Tipo.PDF).count(), 2)


class SeedJefesAPuntoTests(TestCase):
    def test_seed_crea_curso_seis_modulos_y_recursos(self):
        call_command('seed_jefes_a_punto')
        course = Course.objects.get(slug='jefes-a-punto')
        modules = list(course.modules.order_by('order'))
        self.assertEqual(len(modules), 6)
        self.assertTrue(course.is_published)
        first = modules[0]
        self.assertEqual(first.slug, 'bienvenida')
        self.assertEqual(first.resources.filter(tipo=Resource.Tipo.PDF).count(), 2)
        self.assertEqual(first.resources.filter(tipo=Resource.Tipo.VIDEO).count(), 1)

    def test_seed_es_idempotente(self):
        call_command('seed_jefes_a_punto')
        call_command('seed_jefes_a_punto')
        self.assertEqual(Course.objects.filter(slug='jefes-a-punto').count(), 1)
        self.assertEqual(Module.objects.filter(course__slug='jefes-a-punto').count(), 6)

class ContentLanguageTests(TestCase):
    """SPEC 02 · D5: un solo punto decide el idioma del contenido."""

    def _user(self, prefer_language):
        from django.contrib.auth import get_user_model
        return get_user_model().objects.create_user(
            email=f'{prefer_language}@test.com',
            password='Secreta123!',
            name='Alumno',
            phone='3001234567',
            position='Jefe',
            prefer_language=prefer_language,
        )

    @override_settings(ENGLISH_ENABLED=False)
    def test_ingles_desactivado_siempre_espanol(self):
        self.assertEqual(get_content_language(self._user('en')), 'es')

    @override_settings(ENGLISH_ENABLED=True)
    def test_ingles_activado_respeta_preferencia(self):
        self.assertEqual(get_content_language(self._user('en')), 'en')

    @override_settings(ENGLISH_ENABLED=True)
    def test_valor_desconocido_cae_a_espanol(self):
        user = self._user('es')
        user.prefer_language = 'fr'
        self.assertEqual(get_content_language(user), 'es')


def _png_bytes():
    from io import BytesIO

    from PIL import Image

    buffer = BytesIO()
    Image.new('RGB', (4, 4), (138, 142, 115)).save(buffer, format='PNG')
    return buffer.getvalue()


class CourseImageTests(TestCase):
    def setUp(self):
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        override = override_settings(MEDIA_ROOT=self._tmp.name)
        override.enable()
        self.addCleanup(override.disable)

    def _course_with_image(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        course = Course.objects.create(slug='con-imagen', titulo_es='Con imagen')
        course.image = SimpleUploadedFile('portada.png', _png_bytes(), content_type='image/png')
        course.save()
        return course

    def test_imagen_se_guarda_bajo_public_courses(self):
        course = self._course_with_image()
        self.assertTrue(course.image.name.startswith('public/courses/'))
        self.assertTrue(course.image.url.startswith('/media/public/courses/'))

    def test_imagen_publica_se_sirve_con_debug(self):
        course = self._course_with_image()
        with override_settings(DEBUG=True):
            response = self.client.get(course.image.url)
        response.close()  # FileResponse deja el archivo abierto (Windows no lo borra)
        self.assertEqual(response.status_code, 200)

    def test_imagen_publica_no_se_sirve_sin_debug(self):
        course = self._course_with_image()
        with override_settings(DEBUG=False):
            response = self.client.get(course.image.url)
        self.assertEqual(response.status_code, 404)

    def test_media_private_no_tiene_url(self):
        import os

        os.makedirs(os.path.join(self._tmp.name, 'private'), exist_ok=True)
        with open(os.path.join(self._tmp.name, 'private', 'secreto.pdf'), 'wb') as f:
            f.write(b'%PDF-1.4')
        with override_settings(DEBUG=True):
            response = self.client.get('/media/private/secreto.pdf')
        self.assertEqual(response.status_code, 404)
