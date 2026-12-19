from io import StringIO

from dateutil.relativedelta import relativedelta
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.catalog.i18n import get_content_language

from apps.catalog.models import (
    CURSO_CON_MATRICULAS,
    SLUG_EN_USO,
    ULTIMO_MODULO_PUBLICADO,
    Course,
    Module,
    OperacionNoPermitida,
    Resource,
)
from apps.enrollment.models import Enrollment
from apps.pages.models import HomePage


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


class SeedSumaClaridadTests(TestCase):
    """SPEC 05 · paso 2: curso de ejemplo con un solo módulo."""

    def _seed(self):
        call_command('seed_suma_claridad', stdout=StringIO())

    def test_crea_el_curso_con_un_modulo_y_cuatro_recursos(self):
        self._seed()
        course = Course.objects.get(slug='suma-claridad')
        self.assertEqual(course.titulo_es, 'Suma Claridad')
        self.assertEqual(course.titulo_en, 'Suma Claridad')
        self.assertTrue(course.is_published)
        module = course.modules.get()
        self.assertEqual(module.slug, 'bienvenida')
        self.assertEqual(module.resources.count(), 4)
        self.assertEqual(module.resources.filter(tipo=Resource.Tipo.VIDEO).count(), 1)
        self.assertEqual(module.resources.filter(tipo=Resource.Tipo.TEXTO).count(), 1)
        self.assertEqual(module.resources.filter(tipo=Resource.Tipo.PDF).count(), 2)

    def test_es_idempotente_y_conserva_los_modulos_anadidos_a_mano(self):
        self._seed()
        course = Course.objects.get(slug='suma-claridad')
        Module.objects.create(course=course, slug='a-mano', order=2, titulo_es='A mano')
        self._seed()
        self.assertEqual(Course.objects.count(), 1)
        self.assertEqual(
            list(course.modules.values_list('slug', flat=True)), ['bienvenida', 'a-mano'],
        )
        self.assertEqual(course.modules.get(slug='bienvenida').resources.count(), 4)

    def test_rellena_el_curso_destacado_vacio(self):
        self._seed()
        self.assertEqual(HomePage.load().curso_destacado.slug, 'suma-claridad')

    def test_respeta_el_curso_destacado_ya_elegido(self):
        otro = Course.objects.create(slug='otro', titulo_es='Otro')
        HomePage.objects.filter(pk=1).update(curso_destacado=otro)
        self._seed()
        self.assertEqual(HomePage.load().curso_destacado, otro)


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


class ReglasCursoYModuloTests(TestCase):
    """SPEC 09, paso 4: reglas del modelo para publicar, eliminar y restaurar."""

    def setUp(self):
        self.course = Course.objects.create(slug='reglas', titulo_es='Reglas', is_published=True)
        self.m1 = Module.objects.create(course=self.course, slug='m1', order=1, titulo_es='M1')
        self.m2 = Module.objects.create(course=self.course, slug='m2', order=2, titulo_es='M2')
        user = get_user_model().objects.create_user(
            email='reglas@test.com',
            password='Secreta123!',
            name='Ana Perez',
            phone='3001234567',
            position='Jefe',
        )
        self.enrollment = Enrollment.objects.create(user=user, course=self.course)
        self.enrollment.activate()

    def _caducar(self):
        Enrollment.objects.filter(pk=self.enrollment.pk).update(
            expiration_date=timezone.now() - relativedelta(days=1),
        )

    # Course.clean(): despublicar
    def test_no_se_despublica_con_matricula_vigente(self):
        self.course.is_published = False
        with self.assertRaises(ValidationError) as ctx:
            self.course.full_clean()
        self.assertIn(CURSO_CON_MATRICULAS.format(n=1), ctx.exception.message_dict['is_published'])

    def test_se_despublica_con_matricula_solo_caducada(self):
        self._caducar()
        self.course.is_published = False
        self.course.full_clean()

    # Course.delete()
    def test_no_se_elimina_con_matricula_vigente(self):
        with self.assertRaisesMessage(OperacionNoPermitida, CURSO_CON_MATRICULAS.format(n=1)):
            self.course.delete()
        self.assertTrue(Course.objects.filter(pk=self.course.pk).exists())
        self.assertTrue(Module.objects.filter(course=self.course).exists())
        self.assertTrue(Enrollment.objects.filter(pk=self.enrollment.pk).exists())

    def test_eliminar_despublica_y_restaurar_lo_deja_sin_publicar(self):
        self._caducar()
        self.course.delete()
        eliminado = Course.all_objects.get(pk=self.course.pk)
        self.assertFalse(eliminado.is_published)
        eliminado.restore()
        restaurado = Course.objects.get(pk=self.course.pk)
        self.assertFalse(restaurado.is_published)

    # Course.restore()
    def test_no_se_restaura_con_el_slug_en_uso(self):
        self._caducar()
        self.course.delete()
        Course.objects.create(slug='reglas', titulo_es='Otro', is_published=False)
        eliminado = Course.all_objects.get(pk=self.course.pk)
        with self.assertRaisesMessage(OperacionNoPermitida, SLUG_EN_USO.format(slug='reglas')):
            eliminado.restore()
        self.assertIsNotNone(Course.all_objects.get(pk=self.course.pk).deleted_at)

    # Module.clean()
    def test_no_se_despublica_el_ultimo_modulo_publicado(self):
        self.m2.is_published = False
        self.m2.save()
        self.m1.is_published = False
        with self.assertRaises(ValidationError) as ctx:
            self.m1.full_clean()
        self.assertIn(ULTIMO_MODULO_PUBLICADO, ctx.exception.message_dict['is_published'])

    def test_se_despublica_un_modulo_si_quedan_otros(self):
        self.m1.is_published = False
        self.m1.full_clean()

    def test_se_despublica_el_ultimo_si_el_curso_no_esta_publicado(self):
        self._caducar()
        Course.objects.filter(pk=self.course.pk).update(is_published=False)
        self.m2.is_published = False
        self.m2.save()
        m1 = Module.objects.get(pk=self.m1.pk)
        m1.is_published = False
        m1.full_clean()

    # Module.delete()
    def test_no_se_elimina_el_ultimo_modulo_publicado(self):
        self.m2.delete()
        with self.assertRaisesMessage(OperacionNoPermitida, ULTIMO_MODULO_PUBLICADO):
            self.m1.delete()
        self.assertTrue(Module.objects.filter(pk=self.m1.pk).exists())

    def test_se_elimina_el_ultimo_si_el_curso_no_esta_publicado(self):
        Course.objects.filter(pk=self.course.pk).update(is_published=False)
        self.m2.delete()
        m1 = Module.objects.get(pk=self.m1.pk)
        m1.delete()
        self.assertFalse(Module.objects.filter(pk=self.m1.pk).exists())
