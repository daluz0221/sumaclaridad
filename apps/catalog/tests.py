from io import StringIO

from dateutil.relativedelta import relativedelta
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.catalog.i18n import get_content_language

from apps.catalog.models import (
    CURSO_CON_MATRICULAS,
    CURSO_SIN_MODULOS,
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

    def test_con_matricula_solo_desactivada_se_despublica_y_se_elimina(self):
        Enrollment.objects.filter(pk=self.enrollment.pk).update(active_access=False)
        self.course.is_published = False
        self.course.full_clean()
        self.course.save()
        self.course.delete()
        self.assertTrue(Course.all_objects.get(pk=self.course.pk).deleted_at)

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


class AdminPublicacionYBorradoTests(TestCase):
    """SPEC 09, paso 5: reglas de publicación y borrado en el admin del curso y del módulo."""

    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser(
            email='admin-reglas@test.com',
            password='Secreta123!',
            name='Admin',
            phone='3000000000',
            position='Admin',
        )
        self.client.force_login(self.admin)
        self.alumno = User.objects.create_user(
            email='alumno-reglas@test.com',
            password='Secreta123!',
            name='Ana Perez',
            phone='3001234567',
            position='Jefe',
        )

    def _curso(self, slug='admin-reglas', publicado=True, modulos=1):
        course = Course.objects.create(slug=slug, titulo_es=f'Curso {slug}', is_published=publicado)
        for i in range(1, modulos + 1):
            Module.objects.create(course=course, slug=f'm{i}', order=i, titulo_es=f'M{i}')
        return course

    def _matricular(self, course, vigente=True):
        enrollment = Enrollment.objects.create(user=self.alumno, course=course)
        enrollment.activate()
        if not vigente:
            Enrollment.objects.filter(pk=enrollment.pk).update(
                expiration_date=timezone.now() - relativedelta(days=1),
            )
        return enrollment

    def _post_curso(self, course, publicado, filas, slug='nuevo'):
        """Envía la ficha del curso con su inline de módulos. Las filas con 'pk' van primero."""
        if course is None:
            url = reverse('admin:catalog_course_add')
            datos_curso = {'slug': slug, 'titulo_es': 'Nuevo'}
        else:
            url = reverse('admin:catalog_course_change', args=[course.pk])
            datos_curso = {'slug': course.slug, 'titulo_es': course.titulo_es}
        data = {
            **datos_curso,
            'titulo_en': '',
            'descripcion_es': '',
            'descripcion_en': '',
            'modules-TOTAL_FORMS': str(len(filas)),
            'modules-INITIAL_FORMS': str(sum(1 for f in filas if f.get('pk'))),
            'modules-MIN_NUM_FORMS': '0',
            'modules-MAX_NUM_FORMS': '1000',
        }
        if publicado:
            data['is_published'] = 'on'
        for i, fila in enumerate(filas):
            if fila.get('pk'):
                data[f'modules-{i}-id'] = str(fila['pk'])
            data[f'modules-{i}-course'] = str(course.pk) if course else ''
            data[f'modules-{i}-order'] = str(i + 1)
            data[f'modules-{i}-slug'] = fila['slug']
            data[f'modules-{i}-titulo_es'] = fila['slug'].upper()
            data[f'modules-{i}-titulo_en'] = ''
            if fila.get('publicado'):
                data[f'modules-{i}-is_published'] = 'on'
            if fila.get('borrar'):
                data[f'modules-{i}-DELETE'] = 'on'
        return self.client.post(url, data)

    # --- Publicación en la ficha del curso ---

    def test_publicar_curso_sin_modulos_falla(self):
        response = self._post_curso(None, publicado=True, filas=[])
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, CURSO_SIN_MODULOS)
        self.assertFalse(Course.objects.filter(slug='nuevo').exists())

    def test_publicar_curso_con_su_primer_modulo_en_el_mismo_envio(self):
        response = self._post_curso(None, publicado=True, filas=[{'slug': 'uno', 'publicado': True}])
        self.assertEqual(response.status_code, 302)
        course = Course.objects.get(slug='nuevo')
        self.assertTrue(course.is_published)
        self.assertEqual(course.modules.filter(is_published=True).count(), 1)

    def test_despublicar_en_el_inline_el_ultimo_modulo_falla(self):
        course = self._curso()
        m1 = course.modules.get()
        response = self._post_curso(course, publicado=True, filas=[{'pk': m1.pk, 'slug': 'm1', 'publicado': False}])
        self.assertContains(response, ULTIMO_MODULO_PUBLICADO)
        self.assertTrue(Module.objects.get(pk=m1.pk).is_published)

    def test_borrar_en_el_inline_el_ultimo_modulo_falla(self):
        course = self._curso()
        m1 = course.modules.get()
        response = self._post_curso(
            course, publicado=True, filas=[{'pk': m1.pk, 'slug': 'm1', 'publicado': True, 'borrar': True}],
        )
        self.assertContains(response, ULTIMO_MODULO_PUBLICADO)
        self.assertTrue(Module.objects.filter(pk=m1.pk).exists())

    def test_cambiar_el_modulo_publicado_en_el_mismo_envio_funciona(self):
        course = self._curso()
        m1 = course.modules.get()
        response = self._post_curso(course, publicado=True, filas=[
            {'pk': m1.pk, 'slug': 'm1', 'publicado': True, 'borrar': True},
            {'slug': 'm2', 'publicado': True},
        ])
        self.assertEqual(response.status_code, 302)
        self.assertEqual(list(course.modules.values_list('slug', flat=True)), ['m2'])

    def test_despublicar_curso_con_matricula_vigente_falla(self):
        course = self._curso()
        self._matricular(course)
        m1 = course.modules.get()
        response = self._post_curso(course, publicado=False, filas=[{'pk': m1.pk, 'slug': 'm1', 'publicado': True}])
        self.assertContains(response, CURSO_CON_MATRICULAS.format(n=1))
        self.assertTrue(Course.objects.get(pk=course.pk).is_published)

    def test_despublicar_curso_con_matricula_caducada_funciona(self):
        course = self._curso()
        self._matricular(course, vigente=False)
        m1 = course.modules.get()
        response = self._post_curso(course, publicado=False, filas=[{'pk': m1.pk, 'slug': 'm1', 'publicado': True}])
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Course.objects.get(pk=course.pk).is_published)

    # --- Borrado ---

    def test_eliminar_curso_con_matricula_vigente_desde_la_ficha(self):
        course = self._curso()
        self._matricular(course)
        url = reverse('admin:catalog_course_delete', args=[course.pk])
        response = self.client.post(url, {'post': 'yes'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, CURSO_CON_MATRICULAS.format(n=1))
        self.assertTrue(Course.objects.filter(pk=course.pk).exists())

    def test_eliminar_curso_con_matricula_vigente_con_la_accion_masiva(self):
        course = self._curso()
        self._matricular(course)
        response = self.client.post(reverse('admin:catalog_course_changelist'), {
            'action': 'delete_selected',
            '_selected_action': [str(course.pk)],
            'post': 'yes',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, CURSO_CON_MATRICULAS.format(n=1))
        self.assertTrue(Course.objects.filter(pk=course.pk).exists())

    def test_eliminar_curso_con_matricula_caducada_funciona(self):
        course = self._curso()
        self._matricular(course, vigente=False)
        url = reverse('admin:catalog_course_delete', args=[course.pk])
        response = self.client.post(url, {'post': 'yes'})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Course.objects.filter(pk=course.pk).exists())

    def test_eliminar_el_ultimo_modulo_publicado_desde_su_ficha(self):
        course = self._curso()
        m1 = course.modules.get()
        url = reverse('admin:catalog_module_delete', args=[m1.pk])
        response = self.client.post(url, {'post': 'yes'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, ULTIMO_MODULO_PUBLICADO)
        self.assertTrue(Module.objects.filter(pk=m1.pk).exists())

    def test_eliminar_todos_los_modulos_con_la_accion_masiva(self):
        course = self._curso(modulos=2)
        pks = [str(pk) for pk in course.modules.values_list('pk', flat=True)]
        response = self.client.post(reverse('admin:catalog_module_changelist'), {
            'action': 'delete_selected',
            '_selected_action': pks,
            'post': 'yes',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, ULTIMO_MODULO_PUBLICADO)
        self.assertEqual(course.modules.count(), 2)

    def test_eliminar_uno_de_dos_modulos_con_la_accion_masiva_funciona(self):
        course = self._curso(modulos=2)
        m1 = course.modules.first()
        response = self.client.post(reverse('admin:catalog_module_changelist'), {
            'action': 'delete_selected',
            '_selected_action': [str(m1.pk)],
            'post': 'yes',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(course.modules.count(), 1)

    # --- Restauración ---

    def test_restaurar_con_el_slug_en_uso_avisa_y_restaura_los_demas(self):
        ocupado = self._curso(slug='ocupado')
        libre = self._curso(slug='libre')
        ocupado.delete()
        libre.delete()
        Course.objects.create(slug='ocupado', titulo_es='Otro', is_published=False)
        response = self.client.post(
            reverse('admin:catalog_course_changelist') + '?eliminado=si',
            {'action': 'restaurar_seleccionados', '_selected_action': [str(ocupado.pk), str(libre.pk)]},
            follow=True,
        )
        self.assertContains(response, SLUG_EN_USO.format(slug='ocupado'))
        self.assertIsNotNone(Course.all_objects.get(pk=ocupado.pk).deleted_at)
        self.assertIsNone(Course.all_objects.get(pk=libre.pk).deleted_at)


# SPEC 12 · paso 4: PDF de módulo desde el admin.

import re
import tempfile
from io import BytesIO
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas

from apps.catalog.forms import (
    PDF_CON_CONTRASENA,
    PDF_DEMASIADO_GRANDE,
    PDF_NO_VALIDO,
    SOLO_PDF_LLEVA_ARCHIVO,
)
from apps.documents.models import SubidaPendiente


def _pdf_valido(texto='Guía del módulo'):
    buf = BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 720, texto)
    c.showPage()
    c.save()
    return buf.getvalue()


def _pdf_con_contrasena():
    writer = PdfWriter()
    writer.append(PdfReader(BytesIO(_pdf_valido())))
    writer.encrypt('clave')
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def _subida(datos, nombre='Guía Práctica.pdf'):
    return SimpleUploadedFile(nombre, datos, content_type='application/pdf')


KEY_PDF = re.compile(r'^pdfs/curso-pdf/modulo-pdf/[0-9a-f]{32}-guia-practica\.pdf$')


class PdfDeModuloAdminTests(TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raiz = Path(self._tmp.name)
        override = override_settings(AWS_S3_BUCKET='', PRIVATE_STORAGE_ROOT=self._tmp.name)
        override.enable()
        self.addCleanup(override.disable)

        self.admin = get_user_model().objects.create_superuser(
            email='admin-pdf@test.com', password='Secreta123!', name='Admin',
            phone='3000000000', position='Admin',
        )
        self.client.force_login(self.admin)
        self.course = Course.objects.create(slug='curso-pdf', titulo_es='Curso PDF', is_published=True)
        self.module = Module.objects.create(
            course=self.course, slug='modulo-pdf', order=1, titulo_es='Módulo PDF', is_published=True,
        )

    # --- Ayudas ---

    def _archivos_guardados(self):
        return [p for p in self.raiz.rglob('*') if p.is_file()]

    def _post_recurso(self, archivo=None, tipo='pdf', resource=None, publicado=True):
        datos = {
            'module': str(self.module.pk),
            'tipo': tipo,
            'order': '1',
            'titulo_es': 'Guía',
            'titulo_en': '',
            'texto_es': '',
            'texto_en': '',
            'video_ref': '',
        }
        if publicado:
            datos['is_published'] = 'on'
        if archivo is not None:
            datos['archivo_pdf'] = archivo
        if resource is None:
            url = reverse('admin:catalog_resource_add')
        else:
            url = reverse('admin:catalog_resource_change', args=[resource.pk])
        return self.client.post(url, datos)

    def _post_inline(self, archivo=None, tipo='pdf'):
        datos = {
            'course': str(self.course.pk),
            'slug': self.module.slug,
            'order': '1',
            'titulo_es': self.module.titulo_es,
            'titulo_en': '',
            'intro_es': '',
            'intro_en': '',
            'resumen_es': '',
            'resumen_en': '',
            'is_published': 'on',
            'resources-TOTAL_FORMS': '1',
            'resources-INITIAL_FORMS': '0',
            'resources-MIN_NUM_FORMS': '0',
            'resources-MAX_NUM_FORMS': '1000',
            'resources-0-module': str(self.module.pk),
            'resources-0-tipo': tipo,
            'resources-0-order': '1',
            'resources-0-titulo_es': 'Guía',
            'resources-0-is_published': 'on',
        }
        if archivo is not None:
            datos['resources-0-archivo_pdf'] = archivo
        return self.client.post(reverse('admin:catalog_module_change', args=[self.module.pk]), datos)

    # --- Campos del admin ---

    def test_pdf_ref_no_se_ve_y_hay_campo_de_archivo(self):
        response = self.client.get(reverse('admin:catalog_resource_add'))
        campos = response.context['adminform'].form.fields
        self.assertIn('archivo_pdf', campos)
        self.assertNotIn('pdf_ref', campos)
        self.assertNotContains(response, 'name="pdf_ref"')

        response = self.client.get(reverse('admin:catalog_module_change', args=[self.module.pk]))
        self.assertContains(response, 'name="resources-0-archivo_pdf"')
        self.assertNotContains(response, 'pdf_ref')
        self.assertContains(response, 'enctype="multipart/form-data"')

    # --- Subida válida ---

    def test_subir_pdf_valido_en_la_pagina_del_recurso(self):
        pdf = _pdf_valido()
        response = self._post_recurso(_subida(pdf))
        self.assertEqual(response.status_code, 302)
        resource = Resource.objects.get()
        self.assertRegex(resource.pdf_ref, KEY_PDF)
        self.assertEqual((self.raiz / resource.pdf_ref).read_bytes(), pdf)

    def test_subir_pdf_valido_en_el_inline_del_modulo(self):
        response = self._post_inline(_subida(_pdf_valido()))
        self.assertEqual(response.status_code, 302)
        resource = Resource.objects.get()
        self.assertRegex(resource.pdf_ref, KEY_PDF)
        self.assertTrue((self.raiz / resource.pdf_ref).is_file())

    def test_reemplazar_el_pdf_genera_key_nueva_y_conserva_el_anterior(self):
        self._post_recurso(_subida(_pdf_valido('Primera')))
        resource = Resource.objects.get()
        anterior = resource.pdf_ref

        self._post_recurso(_subida(_pdf_valido('Segunda')), resource=resource)

        resource.refresh_from_db()
        self.assertNotEqual(resource.pdf_ref, anterior)
        self.assertRegex(resource.pdf_ref, KEY_PDF)
        self.assertTrue((self.raiz / anterior).is_file())
        self.assertTrue((self.raiz / resource.pdf_ref).is_file())

    def test_editar_sin_subir_archivo_conserva_el_pdf(self):
        resource = Resource.objects.create(
            module=self.module, tipo=Resource.Tipo.PDF, titulo_es='Guía',
            pdf_ref='pdfs/curso-pdf/modulo-pdf/a-mano.pdf',
        )
        self._post_recurso(resource=resource)
        resource.refresh_from_db()
        self.assertEqual(resource.pdf_ref, 'pdfs/curso-pdf/modulo-pdf/a-mano.pdf')

    def test_recurso_pdf_publicado_sin_archivo_se_guarda(self):
        response = self._post_recurso()
        self.assertEqual(response.status_code, 302)
        resource = Resource.objects.get()
        self.assertTrue(resource.is_published)
        self.assertEqual(resource.pdf_ref, '')

    # --- Rechazos ---

    def _assert_rechazado(self, response, mensaje):
        self.assertEqual(response.status_code, 200)
        self.assertIn(mensaje, response.context['adminform'].form.errors['archivo_pdf'])
        self.assertFalse(Resource.objects.exists())
        self.assertEqual(self._archivos_guardados(), [])

    def test_rechaza_pdf_danado(self):
        with self.assertLogs('pypdf', level='WARNING'):  # pypdf avisa de que falta el final del archivo
            response = self._post_recurso(_subida(b'%PDF-1.7\nbasura sin estructura'))
        self._assert_rechazado(response, PDF_NO_VALIDO)

    def test_rechaza_archivo_que_no_es_pdf_con_extension_pdf(self):
        self._assert_rechazado(self._post_recurso(_subida(b'Hola, soy un texto.')), PDF_NO_VALIDO)

    def test_rechaza_pdf_con_contrasena(self):
        self._assert_rechazado(self._post_recurso(_subida(_pdf_con_contrasena())), PDF_CON_CONTRASENA)

    def test_rechaza_pdf_de_mas_de_20_mb(self):
        grande = _pdf_valido() + b'0' * (20 * 1024 * 1024)
        self._assert_rechazado(self._post_recurso(_subida(grande)), PDF_DEMASIADO_GRANDE)

    def test_rechaza_archivo_en_recurso_de_texto_o_video(self):
        for tipo in ('texto', 'video'):
            self._assert_rechazado(self._post_recurso(_subida(_pdf_valido()), tipo=tipo), SOLO_PDF_LLEVA_ARCHIVO)

    def test_inline_rechaza_sin_guardar_nada(self):
        response = self._post_inline(_subida(_pdf_con_contrasena()))
        self.assertEqual(response.status_code, 200)
        errores = response.context['inline_admin_formsets'][0].formset.forms[0].errors
        self.assertIn(PDF_CON_CONTRASENA, errores['archivo_pdf'])
        self.assertFalse(Resource.objects.exists())
        self.assertEqual(self._archivos_guardados(), [])

    # --- Estado del PDF ---

    def _estado(self, pdf_ref):
        from django.contrib.admin.sites import site
        resource = Resource.objects.create(
            module=self.module, tipo=Resource.Tipo.PDF, titulo_es='Guía', pdf_ref=pdf_ref,
        )
        return str(site._registry[Resource].estado_pdf(resource)), resource

    def test_estado_pdf_sin_pdf_para_pending_o_vacio(self):
        self.assertEqual(self._estado('pending://guia')[0], 'Sin PDF')
        self.assertEqual(self._estado('')[0], 'Sin PDF')

    def test_estado_pdf_subido_para_una_key_escrita_a_mano_con_enlace(self):
        estado, resource = self._estado('pdfs/curso-pdf/modulo-pdf/a-mano.pdf')
        self.assertIn('PDF subido', estado)
        self.assertNotIn('pendiente', estado)
        url = reverse('curso:pdf_download', kwargs={
            'course_slug': self.course.slug, 'module_slug': self.module.slug, 'resource_id': resource.pk,
        })
        self.assertIn(f'href="{url}"', estado)
        self.assertIn('Ver PDF', estado)

    def test_estado_pdf_marca_la_subida_pendiente(self):
        key = 'pdfs/curso-pdf/modulo-pdf/pendiente.pdf'
        SubidaPendiente.objects.create(
            key=key, destino=SubidaPendiente.Destino.PRIVADO, content_type='application/pdf',
        )
        self.assertIn('PDF subido (pendiente de subir a S3)', self._estado(key)[0])

    def test_estado_pdf_se_ve_en_la_pagina_y_en_el_inline(self):
        Resource.objects.create(
            module=self.module, tipo=Resource.Tipo.PDF, titulo_es='Guía',
            pdf_ref='pdfs/curso-pdf/modulo-pdf/a-mano.pdf',
        )
        resource = Resource.objects.get()
        self.assertContains(
            self.client.get(reverse('admin:catalog_resource_change', args=[resource.pk])), 'Ver PDF',
        )
        self.assertContains(
            self.client.get(reverse('admin:catalog_module_change', args=[self.module.pk])), 'Ver PDF',
        )

    # --- Descarga del alumno ---

    def test_el_alumno_descarga_con_marca_de_agua_el_pdf_recien_subido(self):
        self._post_recurso(_subida(_pdf_valido()))
        resource = Resource.objects.get()
        alumno = get_user_model().objects.create_user(
            email='alumno-pdf@test.com', password='Secreta123!', name='Ana Alumna',
            phone='3001234567', position='Jefe',
        )
        Enrollment.objects.create(user=alumno, course=self.course).activate()
        self.client.force_login(alumno)

        response = self.client.get(reverse('curso:pdf_download', kwargs={
            'course_slug': self.course.slug, 'module_slug': self.module.slug, 'resource_id': resource.pk,
        }))

        self.assertEqual(response.status_code, 200)
        texto = PdfReader(BytesIO(b''.join(response.streaming_content))).pages[0].extract_text()
        self.assertIn('Guía del módulo', texto)
        self.assertIn('alumno-pdf@test.com', texto)


class PdfDeModuloConS3CaidoTests(TestCase):
    """SPEC 12 · criterio: con S3 caído, el PDF subido desde el admin queda pendiente."""

    def test_subida_con_s3_caido_queda_pendiente(self):
        from unittest.mock import MagicMock, patch

        from botocore.exceptions import ClientError

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cliente = MagicMock()
        cliente.put_object.side_effect = ClientError({'Error': {'Code': '503', 'Message': 'caído'}}, 'PutObject')
        course = Course.objects.create(slug='curso-pdf', titulo_es='Curso PDF')
        module = Module.objects.create(course=course, slug='modulo-pdf', order=1, titulo_es='Módulo')
        self.client.force_login(get_user_model().objects.create_superuser(
            email='admin-caido@test.com', password='Secreta123!', name='Admin',
            phone='3000000000', position='Admin',
        ))

        with override_settings(AWS_S3_BUCKET='test-bucket', PRIVATE_STORAGE_ROOT=tmp.name), \
                patch('apps.documents.services.s3_client', return_value=cliente), \
                self.assertLogs('apps.documents.storage', level='WARNING'):
            response = self.client.post(reverse('admin:catalog_resource_add'), {
                'module': str(module.pk), 'tipo': 'pdf', 'order': '1', 'titulo_es': 'Guía',
                'is_published': 'on', 'archivo_pdf': _subida(_pdf_valido()),
            })
            self.assertEqual(response.status_code, 302)
            resource = Resource.objects.get()
            self.assertRegex(resource.pdf_ref, KEY_PDF)
            self.assertTrue(SubidaPendiente.esta_pendiente(resource.pdf_ref))
            self.assertTrue((Path(tmp.name) / resource.pdf_ref).is_file())
            response = self.client.get(reverse('admin:catalog_resource_change', args=[resource.pk]))
            self.assertContains(response, 'PDF subido (pendiente de subir a S3)')
