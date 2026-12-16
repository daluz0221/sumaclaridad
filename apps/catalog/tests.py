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

        # FileResponse deja abierto el archivo servido: en Windows el directorio temporal no se
        # puede borrar mientras tanto. No se llama a response.close(), porque dispara
        # request_finished y cierra la conexión a la base de datos (rompe los tests con Postgres).
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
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


class UnVideoPublicadoPorModuloTests(TestCase):
    FIELDS = ['tipo', 'order', 'titulo_es', 'video_ref', 'is_published']

    def setUp(self):
        course = Course.objects.create(slug='c', titulo_es='C')
        self.module = Module.objects.create(course=course, slug='m', order=1, titulo_es='M')
        self.actual = Resource.objects.create(
            module=self.module, tipo=Resource.Tipo.VIDEO, order=1,
            titulo_es='Vídeo actual', is_published=True,
        )

    def _video(self, titulo, publicado):
        return Resource(
            module=self.module, tipo=Resource.Tipo.VIDEO, order=2,
            titulo_es=titulo, is_published=publicado,
        )

    # --- Resource.clean() (formulario individual del admin) ---

    def test_segundo_video_no_publicado_se_guarda(self):
        video = self._video('Borrador', publicado=False)
        video.full_clean()
        video.save()
        self.assertEqual(self.module.resources.filter(tipo='video').count(), 2)

    def test_publicar_segundo_video_da_error_con_titulo_del_actual(self):
        from django.core.exceptions import ValidationError

        video = self._video('Nuevo', publicado=True)
        with self.assertRaises(ValidationError) as ctx:
            video.full_clean()
        mensaje = ctx.exception.message_dict['is_published'][0]
        self.assertIn('«Vídeo actual»', mensaje)
        self.assertIn('Desactívalo primero', mensaje)

    def test_desactivar_el_actual_y_publicar_otro_funciona(self):
        self.actual.is_published = False
        self.actual.full_clean()
        self.actual.save()
        video = self._video('Nuevo', publicado=True)
        video.full_clean()
        video.save()
        self.assertEqual(
            self.module.resources.filter(tipo='video', is_published=True).get(), video,
        )

    def test_otros_tipos_publicados_no_cuentan(self):
        pdf = Resource(module=self.module, tipo=Resource.Tipo.PDF, order=3, titulo_es='P')
        pdf.full_clean()

    # --- Formset del inline del módulo ---

    def _formset(self, filas):
        from django.forms import inlineformset_factory

        from apps.catalog.admin import ResourceInlineFormSet

        FormSet = inlineformset_factory(
            Module, Resource, formset=ResourceInlineFormSet, fields=self.FIELDS, extra=0,
        )
        existentes = list(self.module.resources.all())
        data = {
            'resources-TOTAL_FORMS': str(len(filas)),
            'resources-INITIAL_FORMS': str(len(existentes)),
            'resources-MIN_NUM_FORMS': '0',
            'resources-MAX_NUM_FORMS': '1000',
        }
        for i, fila in enumerate(filas):
            if i < len(existentes):
                data[f'resources-{i}-id'] = str(existentes[i].pk)
            data[f'resources-{i}-module'] = str(self.module.pk)
            data[f'resources-{i}-tipo'] = fila.get('tipo', 'video')
            data[f'resources-{i}-order'] = str(i + 1)
            data[f'resources-{i}-titulo_es'] = fila['titulo']
            if fila.get('publicado'):
                data[f'resources-{i}-is_published'] = 'on'
        return FormSet(data, instance=self.module)

    def test_inline_publicar_segundo_video_da_error(self):
        formset = self._formset([
            {'titulo': 'Vídeo actual', 'publicado': True},
            {'titulo': 'Nuevo', 'publicado': True},
        ])
        self.assertFalse(formset.is_valid())
        self.assertIn('«Vídeo actual»', formset.forms[1].errors['is_published'][0])
        self.assertNotIn('is_published', formset.forms[0].errors)

    def test_inline_dos_videos_nuevos_publicados_da_error(self):
        self.actual.delete()
        formset = self._formset([
            {'titulo': 'Uno', 'publicado': True},
            {'titulo': 'Dos', 'publicado': True},
        ])
        self.assertFalse(formset.is_valid())
        self.assertIn('«Uno»', formset.forms[1].errors['is_published'][0])

    def test_inline_desactivar_actual_y_publicar_otro_en_el_mismo_envio(self):
        formset = self._formset([
            {'titulo': 'Vídeo actual', 'publicado': False},
            {'titulo': 'Nuevo', 'publicado': True},
        ])
        self.assertTrue(formset.is_valid(), formset.errors)
        formset.save()
        self.assertEqual(
            self.module.resources.get(tipo='video', is_published=True).titulo_es, 'Nuevo',
        )

    def test_inline_segundo_video_sin_publicar_se_guarda(self):
        formset = self._formset([
            {'titulo': 'Vídeo actual', 'publicado': True},
            {'titulo': 'Borrador', 'publicado': False},
        ])
        self.assertTrue(formset.is_valid(), formset.errors)
