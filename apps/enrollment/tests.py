

from dateutil.relativedelta import relativedelta
from django.contrib import admin
from django.contrib.auth import get_user_model
from unittest.mock import patch

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Course, Module
from apps.enrollment.models import Enrollment, ModuleCompletion, Certificate

User = get_user_model()


class EnrollmentCaducidadTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='alum@test.com',
            password='Secreta123!',
            name='Alumno',
            phone='3001234567',
            position='Jefe',
        )
        self.course = Course.objects.create(
            slug='suma-claridad',
            titulo_es='Suma Claridad',
            titulo_en='Leaders Ready',
        )
        self.enrollment = Enrollment.objects.create(
            user=self.user,
            course=self.course,
        )

    def test_activate_sets_expiration_plus_6_months(self):
        when = timezone.now()
        self.enrollment.activate(when=when)

        self.enrollment.refresh_from_db()
        self.user.refresh_from_db()

        self.assertTrue(self.enrollment.active_access)
        self.assertEqual(self.enrollment.activation_date, when)
        self.assertEqual(
            self.enrollment.expiration_date,
            when + relativedelta(months=6),
        )
        self.assertEqual(self.user.role, User.Role.ALUMNO)
        self.assertTrue(self.enrollment.is_in_effect())

    def test_save_with_active_access_calculates_dates(self):
        self.enrollment.active_access = True
        self.enrollment.activation_date = None
        self.enrollment.expiration_date = None
        self.enrollment.save()

        self.enrollment.refresh_from_db()
        self.assertIsNotNone(self.enrollment.activation_date)
        self.assertEqual(
            self.enrollment.expiration_date,
            self.enrollment.calculate_expiration_date(self.enrollment.activation_date),
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, User.Role.ALUMNO)

    def test_is_in_effect_false_when_expired(self):
        past = timezone.now() - relativedelta(months=7)
        self.enrollment.activate(when=past)
        # forzar caducidad en el pasado por si el reloj molesta
        self.enrollment.expiration_date = timezone.now() - relativedelta(days=1)
        Enrollment.objects.filter(pk=self.enrollment.pk).update(
            expiration_date=self.enrollment.expiration_date,
            active_access=True,
        )
        self.enrollment.refresh_from_db()
        self.assertFalse(self.enrollment.is_in_effect())

    def test_activate_does_not_downgrade_admin_role(self):
        admin = User.objects.create_superuser(
            email='admin@test.com',
            password='Secreta123!',
            name='Admin',
            phone='3000000000',
            position='Admin',
        )
        enrollment = Enrollment.objects.create(user=admin, course=self.course)
        enrollment.activate()
        admin.refresh_from_db()
        self.assertEqual(admin.role, User.Role.ADMIN)


class CursoAccessGuardTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            email='guard@test.com',
            password='Secreta123!',
            name='Guard',
            phone='3005556677',
            position='Cargo',
        )
        self.course = Course.objects.create(slug='demo', titulo_es='Demo', titulo_en='Demo')
        self.url = reverse('curso:home')

    def test_anonymous_redirects_to_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)

    def test_authenticated_without_enrollment_gets_403(self):
        self.client.force_login(User.objects.get(email='guard@test.com'))
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)

    def test_authenticated_with_active_enrollment_ok(self):
        enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        enrollment.activate()
        self.client.force_login(User.objects.get(email='guard@test.com'))
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)

class CursoNavegacionTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            email='nav@test.com',
            password='Secreta123!',
            name='Nav',
            phone='3001112233',
            position='Jefe',
        )
        self.course = Course.objects.create(
            slug='suma-claridad',
            titulo_es='Suma Claridad',
            is_published=True,
        )
        self.other = Course.objects.create(
            slug='otro-curso',
            titulo_es='Otro curso',
            is_published=True,
        )
        from apps.catalog.models import Module, Resource
        self.mod1 = Module.objects.create(
            course=self.course,
            slug='bienvenida',
            order=1,
            titulo_es='Bienvenida',
            intro_es='Intro 1',
            is_published=True,
        )
        self.mod2 = Module.objects.create(
            course=self.course,
            slug='comunicacion',
            order=2,
            titulo_es='Comunicación',
            intro_es='Intro 2',
            is_published=True,
        )
        Module.objects.create(
            course=self.course,
            slug='borrador',
            order=3,
            titulo_es='Borrador',
            is_published=False,
        )
        Resource.objects.create(
            module=self.mod1,
            tipo=Resource.Tipo.VIDEO,
            order=1,
            titulo_es='Video 1',
            video_ref='pending://bienvenida-video-1',
        )
        Resource.objects.create(
            module=self.mod1,
            tipo=Resource.Tipo.PDF,
            order=2,
            titulo_es='PDF 1',
            pdf_ref='pending://bienvenida-pdf-1',
        )
        Resource.objects.create(
            module=self.mod1,
            tipo=Resource.Tipo.PDF,
            order=3,
            titulo_es='PDF 2',
            pdf_ref='pending://bienvenida-pdf-2',
        )
        self.list_url = reverse('curso:module_list', kwargs={'course_slug': self.course.slug})
        self.detail_url = reverse(
            'curso:module_detail',
            kwargs={'course_slug': self.course.slug, 'module_slug': self.mod1.slug},
        )
        self.other_url = reverse('curso:module_list', kwargs={'course_slug': self.other.slug})
    def _login_activo(self):
        enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        enrollment.activate()
        self.client.force_login(User.objects.get(email='nav@test.com'))
        return enrollment
    def test_alumno_activo_ve_todos_los_modulos_publicados(self):
        self._login_activo()
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        slugs = [item['module'].slug for item in response.context['module_items']]
        self.assertEqual(slugs, ['bienvenida', 'comunicacion'])
        self.assertNotIn('borrador', slugs)
    def test_detalle_muestra_intro_video_y_varios_pdf(self):
        self._login_activo()
        response = self.client.get(self.detail_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Intro 1')
        self.assertEqual(response.context['video_item']['titulo'], 'Video 1')
        self.assertEqual(len(response.context['pdf_items']), 2)
    def test_modulo_no_publicado_es_404(self):
        self._login_activo()
        url = reverse(
            'curso:module_detail',
            kwargs={'course_slug': self.course.slug, 'module_slug': 'borrador'},
        )
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)
    def test_alumno_de_otro_curso_no_entra(self):
        self._login_activo()
        response = self.client.get(self.other_url)
        self.assertEqual(response.status_code, 403)
    def test_caducado_no_entra_al_listado(self):
        enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        enrollment.activate()
        Enrollment.objects.filter(pk=enrollment.pk).update(
            expiration_date=timezone.now() - relativedelta(days=1),
        )
        self.client.force_login(User.objects.get(email='nav@test.com'))
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 403)
    def test_anonimo_sigue_yendo_a_login(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)

    def test_curso_no_publicado_es_404(self):
        self.course.is_published = False
        self.course.save(update_fields=['is_published'])
        self._login_activo()
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 404)

class ModuleApprovalTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='cert@test.com',
            password='Secreta123!',
            name='Ana Perez',
            phone='3001234567',
            position='Jefe',
        )
        self.admin = User.objects.create_superuser(
            email='admin-cert@test.com',
            password='Secreta123!',
            name='Admin',
            phone='3000000000',
            position='Admin',
        )
        self.course = Course.objects.create(slug='suma-claridad', titulo_es='Suma Claridad', titulo_en='Leaders Ready')
        self.module_a = Module.objects.create(course=self.course, slug='bienvenida', order=1, titulo_es='Bienvenida')
        self.module_b = Module.objects.create(course=self.course, slug='cierre', order=2, titulo_es='Cierre')
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.enrollment.activate()

    def test_nombres_describen_alumno_curso_y_modulo(self):
        row = ModuleCompletion.objects.get(enrollment=self.enrollment, module=self.module_a)
        self.assertEqual(str(self.enrollment), 'Ana Perez (cert@test.com) — Suma Claridad')
        self.assertEqual(str(row), 'Ana Perez — Bienvenida (Pendiente)')

        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin:enrollment_modulecompletion_changelist'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Ana Perez (cert@test.com) — Suma Claridad')
        self.assertContains(response, 'Avances de módulo')
        self.assertNotContains(response, 'Enrollment object')

    def test_activar_crea_una_fila_pendiente_por_modulo(self):
        rows = ModuleCompletion.objects.filter(enrollment=self.enrollment)
        self.assertEqual(rows.count(), 2)
        self.assertTrue(all(row.estado == ModuleCompletion.Estado.PENDIENTE for row in rows))

    def test_un_rechazado_no_habilita_certificado(self):
        ModuleCompletion.objects.filter(enrollment=self.enrollment, module=self.module_a).update(
            estado=ModuleCompletion.Estado.APROBADO,
        )
        row_b = ModuleCompletion.objects.get(enrollment=self.enrollment, module=self.module_b)
        row_b.estado = ModuleCompletion.Estado.RECHAZADO
        row_b.save()
        self.enrollment.refresh_from_db()
        self.assertFalse(self.enrollment.all_modules_approved())
        self.assertFalse(Certificate.objects.filter(enrollment=self.enrollment).exists())

    def test_modulo_nuevo_crea_fila_en_matricula_activa(self):
        Module.objects.create(course=self.course, slug='extra', order=3, titulo_es='Extra')
        self.assertEqual(self.enrollment.module_completions.count(), 3)

    def test_listado_muestra_el_boton_solo_con_todos_aprobados(self):
        self.client.force_login(User.objects.get(email='cert@test.com'))
        url = reverse('curso:module_list', kwargs={'course_slug': self.course.slug})
        cert_url = reverse('curso:certificate_download', kwargs={'course_slug': self.course.slug})
        response = self.client.get(url)
        # SPEC 06b: sin todos aprobados el botón aparece deshabilitado (cert-locked), sin enlace.
        self.assertNotContains(response, cert_url)

        ModuleCompletion.objects.filter(enrollment=self.enrollment).update(
            estado=ModuleCompletion.Estado.APROBADO,
        )
        response = self.client.get(url)
        self.assertContains(response, 'Descargar certificado')
        self.assertContains(
            response,
            reverse('curso:certificate_download', kwargs={'course_slug': self.course.slug}),
        )   

@patch('apps.documents.services.store_certificate_pdf', return_value='certificates/test.pdf')
class CertificadoModulosPublicadosTests(TestCase):
    """SPEC 09, paso 1: el certificado cuenta solo los módulos publicados y no eliminados."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='publicados@test.com',
            password='Secreta123!',
            name='Ana Perez',
            phone='3001234567',
            position='Jefe',
        )
        self.course = Course.objects.create(slug='curso-pub', titulo_es='Curso Pub', is_published=True)
        self.publicados = [
            Module.objects.create(course=self.course, slug=f'm{i}', order=i, titulo_es=f'Módulo {i}')
            for i in (1, 2, 3)
        ]
        self.borrador = Module.objects.create(
            course=self.course, slug='borrador', order=4, titulo_es='Borrador', is_published=False,
        )
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.enrollment.activate()

    def _aprobar(self, modules):
        ModuleCompletion.objects.filter(enrollment=self.enrollment, module__in=modules).update(
            estado=ModuleCompletion.Estado.APROBADO,
        )
        self.enrollment.refresh_from_db()

    def test_publicados_aprobados_con_uno_sin_publicar_pendiente(self, _store):
        self._aprobar(self.publicados)
        self.assertTrue(self.enrollment.all_modules_approved())
        self.assertIsNotNone(self.enrollment.issue_certificate_if_ready())
        self.assertTrue(Certificate.objects.filter(enrollment=self.enrollment).exists())

    def test_sin_publicar_aprobado_no_completa_los_publicados(self, _store):
        self._aprobar(self.publicados[:2] + [self.borrador])
        self.assertFalse(self.enrollment.all_modules_approved())

    def test_modulo_eliminado_no_cuenta(self, _store):
        self._aprobar(self.publicados[:2])
        self.publicados[2].delete()
        self.assertTrue(self.enrollment.all_modules_approved())

    def test_sin_modulos_publicados_devuelve_false(self, _store):
        Module.objects.filter(course=self.course).update(is_published=False)
        self._aprobar(self.publicados)
        self.assertFalse(self.enrollment.all_modules_approved())

    def test_certificate_ready_en_la_pantalla_08(self, _store):
        self._aprobar(self.publicados)
        self.client.force_login(self.user)
        response = self.client.get(reverse('curso:module_list', kwargs={'course_slug': self.course.slug}))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['certificate_ready'])


class EmisionAlQuitarModuloTests(TestCase):
    """SPEC 09, paso 3: al despublicar o eliminar un módulo se emiten los certificados que correspondan."""

    def setUp(self):
        self.course = Course.objects.create(slug='curso-emision', titulo_es='Curso Emisión', is_published=True)
        self.m1 = Module.objects.create(course=self.course, slug='m1', order=1, titulo_es='M1')
        self.m2 = Module.objects.create(course=self.course, slug='m2', order=2, titulo_es='M2')
        self.pendiente = Module.objects.create(course=self.course, slug='m3', order=3, titulo_es='M3')
        self.alumnos = [self._alumno(i) for i in (1, 2)]

    def _alumno(self, n):
        user = User.objects.create_user(
            email=f'emision{n}@test.com',
            password='Secreta123!',
            name=f'Alumno {n}',
            phone='3001234567',
            position='Jefe',
        )
        enrollment = Enrollment.objects.create(user=user, course=self.course)
        enrollment.activate()
        ModuleCompletion.objects.filter(
            enrollment=enrollment, module__in=[self.m1, self.m2],
        ).update(estado=ModuleCompletion.Estado.APROBADO)
        return enrollment

    def _certificados(self):
        return Certificate.objects.filter(enrollment__course=self.course).count()

    @patch('apps.documents.services.store_certificate_pdf', return_value='certificates/test.pdf')
    def test_despublicar_el_pendiente_emite_el_certificado(self, _store):
        with self.captureOnCommitCallbacks(execute=True):
            self.pendiente.is_published = False
            self.pendiente.save()
        self.assertEqual(self._certificados(), 2)

    @patch('apps.documents.services.store_certificate_pdf', return_value='certificates/test.pdf')
    def test_eliminar_el_pendiente_emite_el_certificado(self, _store):
        with self.captureOnCommitCallbacks(execute=True):
            self.pendiente.delete()
        self.assertEqual(self._certificados(), 2)

    @patch('apps.documents.services.store_certificate_pdf', return_value='certificates/test.pdf')
    def test_eliminar_el_curso_no_emite_certificados(self, _store):
        Enrollment.objects.filter(course=self.course).update(
            expiration_date=timezone.now() - relativedelta(days=1),
        )
        with self.captureOnCommitCallbacks(execute=True):
            self.course.delete()
        self.assertEqual(Certificate.all_objects.filter(enrollment__course=self.course).count(), 0)

    @patch('apps.documents.services.store_certificate_pdf', return_value='certificates/test.pdf')
    def test_no_emite_a_matriculas_caducadas_ni_desactivadas(self, _store):
        caducada, desactivada = self.alumnos
        Enrollment.objects.filter(pk=caducada.pk).update(
            expiration_date=timezone.now() - relativedelta(days=1),
        )
        Enrollment.objects.filter(pk=desactivada.pk).update(active_access=False)
        with self.captureOnCommitCallbacks(execute=True):
            self.pendiente.delete()
        self.assertEqual(self._certificados(), 0)

    @patch('apps.documents.services.store_certificate_pdf', return_value='certificates/test.pdf')
    def test_no_duplica_un_certificado_ya_emitido(self, _store):
        primero = self.alumnos[0]
        ModuleCompletion.objects.filter(enrollment=primero, module=self.pendiente).update(
            estado=ModuleCompletion.Estado.APROBADO,
        )
        existente = primero.issue_certificate_if_ready()
        with self.captureOnCommitCallbacks(execute=True):
            self.pendiente.delete()
        self.assertEqual(Certificate.all_objects.filter(enrollment=primero).count(), 1)
        self.assertEqual(Certificate.objects.get(enrollment=primero).pk, existente.pk)
        self.assertEqual(self._certificados(), 2)

    def test_un_fallo_no_frena_a_las_demas_ni_al_modulo(self):
        with patch(
            'apps.documents.services.store_certificate_pdf',
            side_effect=[RuntimeError('S3 caído'), 'certificates/test.pdf'],
        ), self.assertLogs('apps.enrollment.models', level='ERROR'):
            with self.captureOnCommitCallbacks(execute=True):
                self.pendiente.is_published = False
                self.pendiente.save()
        self.assertFalse(Module.objects.get(pk=self.pendiente.pk).is_published)
        self.assertEqual(self._certificados(), 1)

    @patch('apps.documents.services.store_certificate_pdf', return_value='certificates/test.pdf')
    def test_publicar_un_modulo_nuevo_no_cambia_el_certificado(self, _store):
        with self.captureOnCommitCallbacks(execute=True):
            self.pendiente.delete()
        antes = list(Certificate.objects.filter(enrollment__course=self.course).values_list('pk', 'codigo'))
        with self.captureOnCommitCallbacks(execute=True):
            Module.objects.create(course=self.course, slug='m4', order=4, titulo_es='M4')
        despues = list(Certificate.objects.filter(enrollment__course=self.course).values_list('pk', 'codigo'))
        self.assertEqual(antes, despues)


class EnrollmentInEffectQuerySetTests(TestCase):
    """SPEC 02 · D1: una sola regla de vigencia."""

    def setUp(self):
        self.course = Course.objects.create(slug='curso-vigencia', titulo_es='Curso')
        self.now = timezone.now()

    def _enrollment(self, email, active_access, expiration_date):
        user = User.objects.create_user(
            email=email,
            password='Secreta123!',
            name='Alumno',
            phone='3001234567',
            position='Jefe',
        )
        enrollment = Enrollment.objects.create(user=user, course=self.course)
        Enrollment.objects.filter(pk=enrollment.pk).update(
            active_access=active_access,
            expiration_date=expiration_date,
        )
        return enrollment

    def test_in_effect_solo_incluye_activas_sin_caducar(self):
        vigente = self._enrollment('vigente@test.com', True, self.now + relativedelta(months=1))
        self._enrollment('inactiva@test.com', False, self.now + relativedelta(months=1))
        self._enrollment('caducada@test.com', True, self.now - relativedelta(days=1))
        self._enrollment('sin-fecha@test.com', True, None)

        ids = list(Enrollment.objects.in_effect().values_list('id', flat=True))
        self.assertEqual(ids, [vigente.id])

    def test_expired_solo_incluye_activas_caducadas(self):
        self._enrollment('vigente@test.com', True, self.now + relativedelta(months=1))
        self._enrollment('inactiva@test.com', False, self.now - relativedelta(days=1))
        caducada = self._enrollment('caducada@test.com', True, self.now - relativedelta(days=1))
        self._enrollment('sin-fecha@test.com', True, None)

        ids = list(Enrollment.objects.expired().values_list('id', flat=True))
        self.assertEqual(ids, [caducada.id])

    def test_in_effect_coincide_con_is_in_effect(self):
        self._enrollment('vigente@test.com', True, self.now + relativedelta(months=1))
        self._enrollment('inactiva@test.com', False, self.now + relativedelta(months=1))
        self._enrollment('caducada@test.com', True, self.now - relativedelta(days=1))
        self._enrollment('sin-fecha@test.com', True, None)

        en_queryset = set(Enrollment.objects.in_effect().values_list('id', flat=True))
        por_instancia = {e.id for e in Enrollment.objects.all() if e.is_in_effect()}
        self.assertEqual(en_queryset, por_instancia)


class PorAvisarCaducidadTests(TestCase):
    """SPEC 04: selección de matrículas por avisar de su caducidad."""

    def setUp(self):
        self.course = Course.objects.create(slug='curso-aviso', titulo_es='Curso')
        self.now = timezone.now()
        self._n = 0

    def _enrollment(self, expira_en_dias, *, active_access=True, course=None, **user_kwargs):
        self._n += 1
        user = User.objects.create_user(
            email=f'aviso{self._n}@test.com',
            password='Secreta123!',
            name='Alumno',
            phone='3001234567',
            position='Jefe',
        )
        if user_kwargs:
            User.objects.filter(pk=user.pk).update(**user_kwargs)
        enrollment = Enrollment.objects.create(user=user, course=course or self.course)
        Enrollment.objects.filter(pk=enrollment.pk).update(
            active_access=active_access,
            expiration_date=self.now + relativedelta(days=expira_en_dias),
        )
        enrollment.refresh_from_db()
        return enrollment

    def _ids(self):
        return list(Enrollment.objects.por_avisar_caducidad().values_list('id', flat=True))

    def test_dentro_de_10_dias_entra_y_dentro_de_20_no(self):
        dentro = self._enrollment(10)
        self._enrollment(20)
        self.assertEqual(self._ids(), [dentro.id])

    def test_exactamente_15_dias_entra(self):
        # Un poco menos de 15 días exactos: la ventana se calcula unos instantes después.
        quince = self._enrollment(15)
        self.assertEqual(self._ids(), [quince.id])

    def test_caducada_o_desactivada_no_entra(self):
        self._enrollment(-1)
        self._enrollment(10, active_access=False)
        self.assertEqual(self._ids(), [])

    def test_avisada_para_su_fecha_no_entra(self):
        enrollment = self._enrollment(10)
        Enrollment.objects.filter(pk=enrollment.pk).update(
            aviso_caducidad_para=enrollment.expiration_date,
        )
        self.assertEqual(self._ids(), [])

    def test_avisada_para_fecha_anterior_entra(self):
        enrollment = self._enrollment(10)
        Enrollment.objects.filter(pk=enrollment.pk).update(
            aviso_caducidad_para=enrollment.expiration_date - relativedelta(months=6),
        )
        self.assertEqual(self._ids(), [enrollment.id])

    def test_excluye_inactivos_staff_certificados_y_cursos_sin_publicar(self):
        self._enrollment(10, is_active=False)
        self._enrollment(10, is_staff=True)
        con_certificado = self._enrollment(10)
        Certificate.objects.create(
            enrollment=con_certificado,
            idioma='es',
            codigo='codigo-aviso',
            generado_en=self.now,
            s3_key='certificates/x/y.pdf',
        )
        oculto = Course.objects.create(slug='curso-oculto', titulo_es='Oculto', is_published=False)
        self._enrollment(10, course=oculto)
        valida = self._enrollment(10)
        self.assertEqual(self._ids(), [valida.id])

    def test_ordena_por_fecha_de_caducidad(self):
        tarde = self._enrollment(12)
        pronto = self._enrollment(3)
        self.assertEqual(self._ids(), [pronto.id, tarde.id])


class AvisoCaducidadAdminTests(TestCase):
    """SPEC 04: columna, filtro y campo de solo lectura del aviso de caducidad."""

    def setUp(self):
        self.admin = User.objects.create_superuser(
            email='admin-aviso@test.com',
            password='Secreta123!',
            name='Admin',
            phone='3000000000',
            position='Admin',
        )
        self.course = Course.objects.create(slug='curso-aviso-admin', titulo_es='Curso')
        expira = timezone.now() + relativedelta(days=10)
        self.avisada = self._enrollment('avisada@test.com', expira, aviso=expira)
        self.renovada = self._enrollment(
            'renovada@test.com', expira, aviso=expira - relativedelta(months=6),
        )
        self.sin_avisar = self._enrollment('sinaviso@test.com', expira, aviso=None)
        self.client.force_login(self.admin)
        self.url = reverse('admin:enrollment_enrollment_changelist')

    def _enrollment(self, email, expiration_date, aviso):
        user = User.objects.create_user(
            email=email,
            password='Secreta123!',
            name='Alumno',
            phone='3001234567',
            position='Jefe',
        )
        enrollment = Enrollment.objects.create(user=user, course=self.course)
        Enrollment.objects.filter(pk=enrollment.pk).update(
            active_access=True,
            expiration_date=expiration_date,
            aviso_caducidad_para=aviso,
        )
        return enrollment

    def _ids(self, response):
        return {e.pk for e in response.context['cl'].result_list}

    def test_lista_responde_con_la_columna(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Aviso de caducidad')
        self.assertContains(response, 'column-aviso_caducidad')

    def test_filtro_avisada_y_sin_avisar(self):
        response = self.client.get(self.url, {'aviso_caducidad': 'avisada'})
        self.assertEqual(self._ids(response), {self.avisada.pk})

        response = self.client.get(self.url, {'aviso_caducidad': 'sin_avisar'})
        self.assertEqual(self._ids(response), {self.renovada.pk, self.sin_avisar.pk})

    def test_columna_solo_muestra_avisos_de_la_fecha_actual(self):
        model_admin = admin.site._registry[Enrollment]
        for enrollment, esperado in (
            (self.avisada, True),
            (self.renovada, False),
            (self.sin_avisar, False),
        ):
            enrollment.refresh_from_db()
            valor = model_admin.aviso_caducidad(enrollment)
            self.assertEqual(valor is not None, esperado, enrollment.user.email)

    def test_campo_no_editable_en_el_detalle(self):
        url = reverse('admin:enrollment_enrollment_change', args=[self.avisada.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('aviso_caducidad_para', response.context['adminform'].form.fields)
        self.assertContains(response, 'field-aviso_caducidad_para')


class ModuleCreatedSignalTests(TestCase):
    """SPEC 02 · D4: el signal post_save de Module crea los avances."""

    def setUp(self):
        self.course = Course.objects.create(slug='curso-signal', titulo_es='Curso')
        self.user = User.objects.create_user(
            email='signal@test.com',
            password='Secreta123!',
            name='Alumno',
            phone='3001234567',
            position='Jefe',
        )
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.enrollment.activate()

    def test_crear_modulo_crea_un_avance_pendiente(self):
        module = Module.objects.create(course=self.course, slug='nuevo', titulo_es='Nuevo')
        rows = ModuleCompletion.objects.filter(enrollment=self.enrollment, module=module)
        self.assertEqual(rows.count(), 1)
        self.assertEqual(rows.get().estado, ModuleCompletion.Estado.PENDIENTE)

    def test_editar_modulo_no_duplica_avances(self):
        module = Module.objects.create(course=self.course, slug='nuevo', titulo_es='Nuevo')
        module.titulo_es = 'Nuevo editado'
        module.save()
        self.assertEqual(
            ModuleCompletion.objects.filter(enrollment=self.enrollment, module=module).count(),
            1,
        )

    def test_matricula_no_vigente_no_recibe_avance(self):
        otro = User.objects.create_user(
            email='inactivo@test.com',
            password='Secreta123!',
            name='Inactivo',
            phone='3001234567',
            position='Jefe',
        )
        inactiva = Enrollment.objects.create(user=otro, course=self.course)
        module = Module.objects.create(course=self.course, slug='nuevo', titulo_es='Nuevo')
        self.assertFalse(
            ModuleCompletion.objects.filter(enrollment=inactiva, module=module).exists()
        )


@override_settings(ENGLISH_ENABLED=False)
class CertificateLanguageTests(TestCase):
    """SPEC 02 · D5: con inglés desactivado el certificado sale en español."""

    @patch('apps.documents.services.store_certificate_pdf', return_value='certificates/x/y.pdf')
    def test_certificado_en_espanol_aunque_prefiera_ingles(self, _mock_store):
        user = User.objects.create_user(
            email='english@test.com',
            password='Secreta123!',
            name='Alumno',
            phone='3001234567',
            position='Jefe',
            prefer_language='en',
        )
        course = Course.objects.create(slug='curso-cert-es', titulo_es='Curso', titulo_en='Course')
        module = Module.objects.create(course=course, slug='unico', titulo_es='Único')
        enrollment = Enrollment.objects.create(user=user, course=course)
        enrollment.activate()

        row = ModuleCompletion.objects.get(enrollment=enrollment, module=module)
        row.estado = ModuleCompletion.Estado.APROBADO
        row.save()

        self.assertEqual(Certificate.objects.get(enrollment=enrollment).idioma, 'es')


class AccessDeniedMaquetaTests(TestCase):
    """SPEC 06 · paso 6: acceso denegado con las variantes de la maqueta."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='denegado@test.com',
            password='Secreta123!',
            name='Denegado',
            phone='3001234567',
            position='Jefe',
        )
        self.course = Course.objects.create(slug='curso-denegado', titulo_es='Curso')
        self.client = Client()
        self.client.force_login(User.objects.get(email='denegado@test.com'))

    def test_sin_matricula_muestra_sin_acceso(self):
        response = self.client.get(reverse('curso:home'))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'badge--sin-acceso', status_code=403)
        self.assertContains(response, 'Aún no hay matrícula activa', status_code=403)
        self.assertNotContains(response, 'badge--caducada', status_code=403)

    def test_matricula_sin_activar_tambien_es_sin_acceso(self):
        Enrollment.objects.create(user=self.user, course=self.course)
        response = self.client.get(reverse('curso:home'))
        self.assertContains(response, 'badge--sin-acceso', status_code=403)

    def test_matricula_caducada_muestra_caducada_y_fecha(self):
        from datetime import datetime
        enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        expired_on = timezone.make_aware(datetime(2026, 9, 10, 12, 0))
        Enrollment.objects.filter(pk=enrollment.pk).update(
            active_access=True,
            activation_date=expired_on - relativedelta(months=6),
            expiration_date=expired_on,
        )
        response = self.client.get(reverse('curso:home'))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'badge--caducada', status_code=403)
        self.assertContains(response, 'Desde el 10 sep 2026', status_code=403)
        self.assertContains(response, 'caducó el 10 de septiembre de 2026', status_code=403)

    def test_mixin_por_curso_usa_la_matricula_de_ese_curso(self):
        from datetime import datetime
        enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        Enrollment.objects.filter(pk=enrollment.pk).update(
            active_access=True,
            expiration_date=timezone.make_aware(datetime(2026, 9, 10, 12, 0)),
        )
        otro = Course.objects.create(slug='otro-curso', titulo_es='Otro')
        Enrollment.objects.create(user=self.user, course=otro).activate()
        response = self.client.get(reverse('curso:module_list', kwargs={'course_slug': self.course.slug}))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'badge--caducada', status_code=403)

    def test_pagina_access_denied_directa_responde_403(self):
        response = self.client.get(reverse('accounts:access_denied'))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'Acceso no disponible', status_code=403)
        self.assertContains(response, 'badge--sin-acceso', status_code=403)


class CursoContextoMaquetaTests(TestCase):
    """SPEC 06b, paso 3: datos de las vistas para las pantallas 07, 08 y 09."""

    def setUp(self):
        from apps.catalog.models import Resource

        self.user = User.objects.create_user(
            email='ctx@test.com', password='Secreta123!', name='Ana Torres',
            phone='3001112233', position='Jefa',
        )
        self.course = Course.objects.create(slug='curso', titulo_es='Suma Claridad')
        self.mods = [
            Module.objects.create(
                course=self.course, slug=f'm{n}', order=n, titulo_es=f'Módulo {n}',
            )
            for n in range(1, 7)
        ]
        self.oculto = Module.objects.create(
            course=self.course, slug='oculto', order=7, titulo_es='Oculto', is_published=False,
        )
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.enrollment.activate()
        # Se aprueban por update() para no emitir el certificado (no es lo que se prueba).
        for module in self.mods[:3]:
            ModuleCompletion.objects.filter(
                enrollment=self.enrollment, module=module,
            ).update(estado=ModuleCompletion.Estado.APROBADO)
        ModuleCompletion.objects.filter(
            enrollment=self.enrollment, module=self.mods[3],
        ).update(estado=ModuleCompletion.Estado.RECHAZADO)

        # Vídeo no publicado con menor order que el publicado.
        Resource.objects.create(
            module=self.mods[0], tipo=Resource.Tipo.VIDEO, order=1,
            titulo_es='Borrador de vídeo', is_published=False,
        )
        Resource.objects.create(
            module=self.mods[0], tipo=Resource.Tipo.VIDEO, order=2,
            titulo_es='Vídeo publicado', is_published=True,
        )
        self.client.force_login(User.objects.get(email='ctx@test.com'))

    def _detail(self, module):
        return self.client.get(reverse(
            'curso:module_detail',
            kwargs={'course_slug': self.course.slug, 'module_slug': module.slug},
        ))

    def _list(self):
        return self.client.get(
            reverse('curso:module_list', kwargs={'course_slug': self.course.slug}),
        )

    def test_home_trae_imagen_numero_de_modulos_y_matricula(self):
        item = self.client.get(reverse('curso:home')).context['courses'][0]
        self.assertIsNone(item['image_url'])
        self.assertEqual(item['module_count'], 6)
        self.assertEqual(item['enrollment'], self.enrollment)

    def test_aprobado_es_completado_y_rechazado_no(self):
        items = {i['module'].slug: i for i in self._list().context['module_items']}
        self.assertTrue(items['m1']['completado'])
        self.assertFalse(items['m4']['completado'])  # rechazado
        self.assertFalse(items['m5']['completado'])  # pendiente
        self.assertEqual(items['m1']['num'], '01')

    def test_contadores_del_listado(self):
        context = self._list().context
        self.assertEqual(context['completed_count'], 3)
        self.assertEqual(context['module_count'], 6)
        self.assertEqual(context['missing_count'], 3)
        self.assertIsNone(context['course_image_url'])

    def test_anterior_y_siguiente_en_los_extremos(self):
        primero = self._detail(self.mods[0]).context
        self.assertIsNone(primero['prev_item'])
        self.assertEqual(primero['next_item']['module'], self.mods[1])
        ultimo = self._detail(self.mods[5]).context
        self.assertEqual(ultimo['prev_item']['module'], self.mods[4])
        self.assertIsNone(ultimo['next_item'])

    def test_hoja_marca_el_modulo_actual(self):
        context = self._detail(self.mods[2]).context
        self.assertEqual(context['num'], '03')
        self.assertTrue(context['completado'])
        actuales = [i['module'] for i in context['sheet_items'] if i['actual']]
        self.assertEqual(actuales, [self.mods[2]])
        self.assertEqual(len(context['sheet_items']), 6)

    def test_video_item_es_el_publicado(self):
        context = self._detail(self.mods[0]).context
        self.assertEqual(context['video_item']['titulo'], 'Vídeo publicado')

    def test_modulo_sin_video_da_video_item_none(self):
        self.assertIsNone(self._detail(self.mods[1]).context['video_item'])

    def test_staff_ve_no_publicado(self):
        staff = User.objects.create_user(
            email='staff@test.com', password='Secreta123!', name='Staff',
            phone='3000000000', position='Admin', is_staff=True,
        )
        self.client.force_login(staff)
        items = {i['module'].slug: i for i in self._list().context['module_items']}
        self.assertTrue(items['oculto']['no_publicado'])
        self.assertFalse(items['m1']['no_publicado'])
        self.assertFalse(items['m1']['completado'])  # staff sin matrícula
        context = self._detail(self.oculto).context
        self.assertTrue(context['no_publicado'])

    def test_staff_sin_video_publicado_ve_el_primero(self):
        from apps.catalog.models import Resource

        Resource.objects.filter(module=self.mods[0]).update(is_published=False)
        staff = User.objects.create_user(
            email='staff2@test.com', password='Secreta123!', name='Staff',
            phone='3000000000', position='Admin', is_staff=True,
        )
        self.client.force_login(staff)
        context = self._detail(self.mods[0]).context
        self.assertEqual(context['video_item']['titulo'], 'Borrador de vídeo')


class MisCursosMaquetaTests(TestCase):
    """SPEC 06b, paso 4: pantalla 07 Mis cursos."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='mis@test.com', password='Secreta123!', name='Ana Torres',
            phone='3001112233', position='Jefa',
        )
        self.course = Course.objects.create(
            slug='curso', titulo_es='Suma Claridad', descripcion_es='Curso para líderes.',
        )
        for n in (1, 2):
            Module.objects.create(course=self.course, slug=f'm{n}', order=n, titulo_es=f'M{n}')
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.enrollment.activate()
        self.client.force_login(User.objects.get(email='mis@test.com'))
        self.url = reverse('curso:home')

    def test_tarjeta_del_curso(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'class="course-card"')
        self.assertContains(response, 'Ver módulos')
        self.assertContains(response, '2 módulos · Vídeo, texto y PDF')
        self.assertContains(response, 'badge--vigente')
        self.assertContains(response, reverse('curso:module_list', args=['curso']))
        self.assertNotContains(response, 'css/app.css')

    def test_sin_imagen_muestra_marcador(self):
        self.assertContains(self.client.get(self.url), 'Imagen pendiente del cliente')

    def test_con_imagen_muestra_su_url(self):
        import tempfile

        from django.core.files.uploadedfile import SimpleUploadedFile

        from apps.catalog.tests import _png_bytes

        with tempfile.TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            self.course.image = SimpleUploadedFile('p.png', _png_bytes(), content_type='image/png')
            self.course.save()
            response = self.client.get(self.url)
        self.assertContains(response, self.course.image.url)
        self.assertNotContains(response, 'Imagen pendiente del cliente')

    def test_sin_cursos_muestra_estado_vacio(self):
        self.course.is_published = False
        self.course.save(update_fields=['is_published'])
        response = self.client.get(self.url)
        self.assertContains(response, 'Sin cursos')
        self.assertContains(response, 'Ir a mi cuenta')
        self.assertNotContains(response, 'class="course-card"')


class ModulosMaquetaTests(TestCase):
    """SPEC 06b, paso 5: pantallas 08 Módulos y 12 Curso completado."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='mod@test.com', password='Secreta123!', name='Ana María Torres',
            phone='3001112233', position='Jefa',
        )
        self.course = Course.objects.create(slug='curso', titulo_es='Suma Claridad')
        self.mods = [
            Module.objects.create(course=self.course, slug=f'm{n}', order=n, titulo_es=f'Módulo {n}')
            for n in range(1, 7)
        ]
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.enrollment.activate()
        self.client.force_login(User.objects.get(email='mod@test.com'))
        self.url = reverse('curso:module_list', kwargs={'course_slug': 'curso'})
        self.cert_url = reverse('curso:certificate_download', kwargs={'course_slug': 'curso'})

    def _set(self, modules, estado):
        ModuleCompletion.objects.filter(
            enrollment=self.enrollment, module__in=modules,
        ).update(estado=estado)

    def test_progreso_y_certificado_bloqueado(self):
        self._set(self.mods[:3], ModuleCompletion.Estado.APROBADO)
        response = self.client.get(self.url)
        self.assertContains(response, '<strong>3 de 6</strong> módulos completados', html=False)
        self.assertContains(response, 'Faltan 3 módulos por aprobación del equipo.')
        self.assertContains(response, 'class="cert-locked"')
        self.assertContains(response, 'aria-valuenow="3"')
        self.assertContains(response, '<span class="w600">Claridad</span>', html=False)
        self.assertNotContains(response, 'Curso <span class="w600">completado</span>', html=False)
        self.assertNotContains(response, 'css/app.css')

    def test_falta_un_modulo_en_singular(self):
        self._set(self.mods[:5], ModuleCompletion.Estado.APROBADO)
        self.assertContains(self.client.get(self.url), 'Falta 1 módulo por aprobación del equipo.')

    def test_rechazado_se_muestra_como_pendiente(self):
        self._set(self.mods, ModuleCompletion.Estado.RECHAZADO)
        response = self.client.get(self.url)
        self.assertContains(response, 'badge--pendiente', count=6)
        self.assertNotContains(response, 'badge--completado')
        self.assertNotContains(response, 'Rechazado')

    def test_todos_aprobados_muestra_curso_completado(self):
        self._set(self.mods, ModuleCompletion.Estado.APROBADO)
        response = self.client.get(self.url)
        self.assertContains(response, 'Curso <span class="w600">completado</span>', html=False)
        self.assertContains(response, 'Ana María Torres')
        self.assertContains(response, 'Suma Claridad · 6 de 6')
        self.assertContains(response, f'href="{self.cert_url}"')
        self.assertContains(response, 'Fotografía pendiente del cliente')
        self.assertNotContains(response, 'class="cert-locked"')

    def test_certificado_no_disponible_redirige_con_aviso(self):
        self._set(self.mods[:2], ModuleCompletion.Estado.APROBADO)
        response = self.client.get(self.cert_url)
        self.assertRedirects(response, self.url, fetch_redirect_response=False)
        self.assertContains(self.client.get(self.url), 'El certificado aún no está disponible.')

    def test_staff_ve_no_publicado_y_alumno_no(self):
        Module.objects.create(
            course=self.course, slug='oculto', order=7, titulo_es='Oculto', is_published=False,
        )
        self.assertNotContains(self.client.get(self.url), 'No publicado')
        staff = User.objects.create_user(
            email='st@test.com', password='Secreta123!', name='Staff',
            phone='3000000000', position='Admin', is_staff=True,
        )
        self.client.force_login(staff)
        self.assertContains(self.client.get(self.url), 'badge--no-publicado', count=1)


class DetalleModuloMaquetaTests(TestCase):
    """SPEC 06b, paso 6: pantalla 09 Detalle de módulo (estructura y contenido)."""

    def setUp(self):
        from apps.catalog.models import Resource

        self.user = User.objects.create_user(
            email='det@test.com', password='Secreta123!', name='Ana Torres',
            phone='3001112233', position='Jefa',
        )
        self.course = Course.objects.create(slug='curso', titulo_es='Suma Claridad')
        self.mods = [
            Module.objects.create(
                course=self.course, slug=f'm{n}', order=n, titulo_es=f'Módulo {n}',
                intro_es=f'Intro del módulo {n}',
            )
            for n in range(1, 4)
        ]
        Resource.objects.create(
            module=self.mods[1], tipo=Resource.Tipo.TEXTO, order=1,
            titulo_es='Ideas clave', texto_es='Primer párrafo.\n\nSegundo párrafo.',
        )
        Resource.objects.create(
            module=self.mods[1], tipo=Resource.Tipo.TEXTO, order=2,
            titulo_es='Preguntas', texto_es='¿Qué delegas?',
        )
        Resource.objects.create(
            module=self.mods[1], tipo=Resource.Tipo.PDF, order=3,
            titulo_es='Guía', pdf_ref='pending://guia',
        )
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.enrollment.activate()
        self.client.force_login(User.objects.get(email='det@test.com'))

    def _get(self, module):
        return self.client.get(reverse(
            'curso:module_detail',
            kwargs={'course_slug': 'curso', 'module_slug': module.slug},
        ))

    def test_aprobado_muestra_aviso_y_completado(self):
        ModuleCompletion.objects.filter(
            enrollment=self.enrollment, module=self.mods[1],
        ).update(estado=ModuleCompletion.Estado.APROBADO)
        response = self._get(self.mods[1])
        self.assertContains(response, 'El equipo marcó este módulo como completado.')
        self.assertContains(response, 'badge--completado')
        self.assertNotContains(response, 'no tienes que hacer nada aquí')

    def test_pendiente_muestra_insignia_y_nota_del_alumno(self):
        response = self._get(self.mods[1])
        self.assertContains(response, 'badge--pendiente')
        self.assertContains(response, 'no tienes que hacer nada aquí')
        self.assertNotContains(response, 'El equipo marcó este módulo como completado.')
        self.assertContains(response, '<title>02 · Módulo 2 · Suma Claridad</title>', html=False)
        self.assertNotContains(response, 'css/app.css')

    def test_varios_textos_en_un_solo_prose_con_h3(self):
        html = self._get(self.mods[1]).content.decode()
        self.assertEqual(html.count('class="prose"'), 1)
        prose = html.split('class="prose"', 1)[1].split('</div>', 1)[0]
        self.assertIn('<h3>Ideas clave</h3>', prose)
        self.assertIn('<h3>Preguntas</h3>', prose)
        self.assertIn('<p>Primer párrafo.</p>', prose)
        self.assertIn('<p>Segundo párrafo.</p>', prose)

    def test_pdf_sin_configurar_y_modulo_sin_video(self):
        response = self._get(self.mods[1])
        self.assertContains(response, 'Aún no disponible')
        self.assertNotContains(response, '>Descargar</a>', html=False)
        self.assertContains(response, 'Este módulo todavía no tiene vídeo.')

    def test_modulo_sin_recursos_muestra_estados_vacios(self):
        response = self._get(self.mods[0])
        self.assertContains(response, 'Este módulo todavía no tiene vídeo.')
        self.assertContains(response, 'Este módulo todavía no tiene documentos PDF.')

    def test_primer_modulo_no_tiene_anterior(self):
        response = self._get(self.mods[0])
        self.assertNotContains(response, '← Anterior')
        self.assertContains(response, 'Siguiente →')
        ultimo = self._get(self.mods[2])
        self.assertContains(ultimo, '← Anterior')
        self.assertNotContains(ultimo, 'Siguiente →')

    def test_hoja_con_todos_los_modulos_y_el_actual_marcado(self):
        html = self._get(self.mods[1]).content.decode()
        hoja = html.split('id="modules-sheet"', 1)[1]
        self.assertEqual(hoja.count('class="sheet-mod"'), 3)
        self.assertEqual(hoja.count('aria-current="page"'), 1)
        actual = hoja.split('aria-current="page"', 1)[1].split('</a>', 1)[0]
        self.assertIn('Estás aquí', actual)
        self.assertIn('Módulo 2', actual)
        self.assertIn('data-sheet-open="modules-sheet"', html)


@override_settings(BUNNY_LIBRARY_ID='12345', BUNNY_TOKEN_SECURITY_KEY='clave-de-prueba')
class VideoPosterMaquetaTests(TestCase):
    """SPEC 06b, paso 7: vídeo de la pantalla 09 con póster y play."""

    VIDEO_ID = '3f2b8c1e-0000-4000-8000-000000000001'

    def setUp(self):
        from apps.catalog.models import Resource

        self.user = User.objects.create_user(
            email='vid@test.com', password='Secreta123!', name='Ana Torres',
            phone='3001112233', position='Jefa',
        )
        self.course = Course.objects.create(slug='curso', titulo_es='Suma Claridad')
        self.module = Module.objects.create(course=self.course, slug='m1', order=1, titulo_es='M1')
        self.video = Resource.objects.create(
            module=self.module, tipo=Resource.Tipo.VIDEO, order=1,
            titulo_es='Delegación efectiva', video_ref=self.VIDEO_ID,
        )
        Enrollment.objects.create(user=self.user, course=self.course).activate()
        self.client.force_login(User.objects.get(email='vid@test.com'))
        self.url = reverse('curso:module_detail', kwargs={'course_slug': 'curso', 'module_slug': 'm1'})

    def test_poster_y_play_con_la_url_firmada(self):
        response = self.client.get(self.url)
        embed_url = response.context['video_item']['embed_url']
        self.assertIn(f'/embed/12345/{self.VIDEO_ID}?token=', embed_url)
        self.assertContains(response, 'data-video-play')
        self.assertContains(response, 'class="video__poster"')
        from django.utils.html import escape

        self.assertContains(response, f'data-embed-src="{escape(embed_url)}"', html=False)
        self.assertContains(response, 'Delegación efectiva · Vídeo del módulo')

    def test_sin_js_avisa_en_vez_de_cargar_el_reproductor(self):
        # SPEC 09, paso 10: el reproductor de Bunny necesita JS, así que sin JS no se carga ningún iframe.
        html = self.client.get(self.url).content.decode()
        self.assertNotIn('<iframe', html)
        frame = html.split('class="video__frame"', 1)[1].split('<figcaption', 1)[0]
        noscript = frame.split('<noscript>', 1)[1].split('</noscript>', 1)[0]
        self.assertIn('Para ver el vídeo, activa JavaScript en tu navegador.', noscript)
        self.assertIn('position:absolute;inset:0', noscript)

    def test_video_pendiente_muestra_estado_vacio(self):
        self.video.video_ref = 'pending://m1-video'
        self.video.save()
        response = self.client.get(self.url)
        self.assertContains(response, 'Este módulo todavía no tiene vídeo.')
        self.assertNotContains(response, 'data-video-play')

    def test_estado_del_video_subido_desde_el_admin(self):
        """SPEC 14, 3.7. La página lee la base de datos: nunca llama a Bunny."""
        from unittest.mock import patch

        from apps.media_video.models import Video

        VIDEO, PREPARANDO, SIN_VIDEO = (
            'data-video-play',
            'El vídeo se está preparando. Vuelve en unos minutos.',
            'Este módulo todavía no tiene vídeo.',
        )
        casos = (
            (self.VIDEO_ID, None, VIDEO),
            (self.VIDEO_ID, 'procesando', VIDEO),
            (self.VIDEO_ID, 'error', VIDEO),
            ('', 'procesando', PREPARANDO),
            ('pending://m1-video', 'procesando', PREPARANDO),
            ('', None, SIN_VIDEO),
            ('', 'subiendo', SIN_VIDEO),
            ('', 'error', SIN_VIDEO),
        )
        with override_settings(BUNNY_API_KEY='clave'), \
                patch('apps.media_video.bunny.urlopen') as urlopen:
            for video_ref, estado, esperado in casos:
                with self.subTest(video_ref=video_ref, estado=estado):
                    self.video.video_ref = video_ref
                    self.video.save()
                    Video.objects.all().delete()
                    if estado:
                        Video.objects.create(resource=self.video, guid='nuevo', estado=estado)
                    response = self.client.get(self.url)
                    for texto in (VIDEO, PREPARANDO, SIN_VIDEO):
                        comprobar = (
                            self.assertContains if texto == esperado else self.assertNotContains
                        )
                        comprobar(response, texto)
        urlopen.assert_not_called()

    def test_un_video_que_se_va_a_borrar_no_se_anuncia(self):
        from apps.media_video.models import Video

        self.video.video_ref = ''
        self.video.save()
        Video.objects.create(
            resource=self.video, guid='v', estado='procesando', borrar_desde=timezone.now(),
        )
        self.assertContains(self.client.get(self.url), 'Este módulo todavía no tiene vídeo.')


class SinAppCssTests(TestCase):
    """SPEC 06b, paso 8: app.css ya no existe y ninguna página lo carga."""

    def test_el_archivo_no_existe(self):
        from django.contrib.staticfiles import finders

        self.assertIsNone(finders.find('css/app.css'))

    def test_ninguna_pagina_de_curso_ni_de_cuenta_lo_carga(self):
        user = User.objects.create_user(
            email='css@test.com', password='Secreta123!', name='Ana Torres',
            phone='3001112233', position='Jefa',
        )
        course = Course.objects.create(slug='curso', titulo_es='Suma Claridad')
        Module.objects.create(course=course, slug='m1', order=1, titulo_es='M1')

        anonimas = [
            reverse('accounts:login'),
            reverse('accounts:register'),
            reverse('accounts:password_reset'),
        ]
        for url in anonimas:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, 'app.css')

        self.client.force_login(User.objects.get(email='css@test.com'))
        denegada = self.client.get(reverse('curso:home'))  # sin matrícula: 403
        self.assertEqual(denegada.status_code, 403)
        self.assertNotContains(denegada, 'app.css', status_code=403)

        Enrollment.objects.create(user=user, course=course).activate()
        con_sesion = [
            reverse('accounts:profile'),
            reverse('curso:home'),
            reverse('curso:module_list', args=['curso']),
            reverse('curso:module_detail', args=['curso', 'm1']),
        ]
        for url in con_sesion:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, 'app.css')


class BotonCertificadoLimiteTests(TestCase):
    """SPEC 09 · paso 7: en la pantalla 08 el botón cambia según el límite de descarga."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='boton08@test.com',
            password='Secreta123!',
            name='Ana Boton',
            phone='3001234567',
            position='Jefe',
        )
        self.course = Course.objects.create(slug='curso-boton', titulo_es='Curso Botón', is_published=True)
        self.module = Module.objects.create(
            course=self.course, slug='unico', order=1, titulo_es='Único', is_published=True,
        )
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.enrollment.activate()
        ModuleCompletion.objects.filter(enrollment=self.enrollment).update(
            estado=ModuleCompletion.Estado.APROBADO,
        )
        self.url = reverse('curso:module_list', kwargs={'course_slug': self.course.slug})
        self.cert_url = reverse('curso:certificate_download', kwargs={'course_slug': self.course.slug})
        self.client.force_login(self.user)

    def _certificado(self, ultima_descarga=None):
        return Certificate.objects.create(
            enrollment=self.enrollment,
            idioma='es',
            codigo='cert-08',
            generado_en=timezone.now(),
            s3_key='certificates/1/cert-08.pdf',
            ultima_descarga=ultima_descarga,
        )

    def test_sin_certificado_aun_muestra_el_boton(self):
        response = self.client.get(self.url)
        self.assertIsNone(response.context['certificate'])
        self.assertTrue(response.context['puede_descargar'])
        self.assertContains(response, self.cert_url)
        self.assertContains(response, 'Descargar certificado')

    def test_certificado_sin_descargar_muestra_el_boton(self):
        self._certificado()
        response = self.client.get(self.url)
        self.assertTrue(response.context['puede_descargar'])
        self.assertContains(response, self.cert_url)
        self.assertNotContains(response, 'Podrás volver a descargarlo')

    def test_con_el_limite_activo_muestra_la_fecha_en_vez_del_boton(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        self._certificado(ultima_descarga=datetime(2026, 12, 19, 20, 30, tzinfo=ZoneInfo('UTC')))
        with patch('django.utils.timezone.now', return_value=datetime(2026, 12, 20, 1, 0, tzinfo=ZoneInfo('UTC'))):
            response = self.client.get(self.url)
        self.assertFalse(response.context['puede_descargar'])
        self.assertNotContains(response, self.cert_url)
        self.assertContains(
            response,
            'Podrás volver a descargarlo a partir del 20 de diciembre de 2026 a las 15:30.',
        )

    def test_pasado_el_limite_vuelve_el_boton(self):
        from datetime import timedelta
        self._certificado(ultima_descarga=timezone.now() - timedelta(hours=25))
        response = self.client.get(self.url)
        self.assertTrue(response.context['puede_descargar'])
        self.assertContains(response, self.cert_url)


class BarraCursoModuloTests(TestCase):
    """SPEC 09 · paso 8: barra del curso de la pantalla 09 (course-bar y module-index)."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='barra@test.com', password='Secreta123!', name='Ana Barra',
            phone='3001112233', position='Jefa',
        )
        self.staff = User.objects.create_superuser(
            email='staff-barra@test.com', password='Secreta123!', name='Staff',
            phone='3000000000', position='Admin',
        )
        self.course = Course.objects.create(slug='curso-barra', titulo_es='Suma Claridad', is_published=True)
        self.mods = [
            Module.objects.create(
                course=self.course, slug=f'm{n}', order=n, titulo_es=f'Tema {n}', is_published=True,
            )
            for n in range(1, 5)
        ]
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.enrollment.activate()
        ModuleCompletion.objects.filter(enrollment=self.enrollment, module=self.mods[0]).update(
            estado=ModuleCompletion.Estado.APROBADO,
        )
        self.client.force_login(User.objects.get(email='barra@test.com'))

    def _get(self, module):
        return self.client.get(reverse(
            'curso:module_detail',
            kwargs={'course_slug': self.course.slug, 'module_slug': module.slug},
        ))

    def _partes(self, response):
        html = response.content.decode()
        antes_de_main, _, en_main = html.partition('<main id="main">')
        return antes_de_main, en_main

    def _indice(self, response):
        antes_de_main, _ = self._partes(response)
        inicio = antes_de_main.index('<nav class="container module-index"')
        return antes_de_main[inicio:antes_de_main.index('</nav>', inicio)]

    def test_la_barra_va_fuera_de_main(self):
        antes_de_main, en_main = self._partes(self._get(self.mods[1]))
        self.assertIn('class="course-bar"', antes_de_main)
        self.assertIn('module-index', antes_de_main)
        self.assertNotIn('course-bar', en_main)

    def test_migas_con_enlace_a_la_08_y_boton_modulos(self):
        response = self._get(self.mods[1])
        antes_de_main, _ = self._partes(response)
        url_08 = reverse('curso:module_list', kwargs={'course_slug': self.course.slug})
        self.assertInHTML(
            f'<ol class="crumbs"><li><a href="{url_08}">Suma Claridad</a></li>'
            '<li><span aria-current="page">Módulo 02</span></li></ol>',
            antes_de_main,
        )
        self.assertInHTML(
            '<button type="button" class="btn btn--outline btn--sm course-bar__btn" '
            'data-sheet-open="modules-sheet" aria-controls="modules-sheet" '
            'aria-expanded="false">Módulos</button>',
            antes_de_main,
        )
        # Se mantiene «Ver todos los módulos» en el paginador.
        self.assertContains(response, 'Ver todos los módulos')

    def test_un_elemento_por_modulo_visible_y_aria_current_solo_en_el_actual(self):
        indice = self._indice(self._get(self.mods[2]))
        self.assertEqual(indice.count('class="module-index__link"'), 4)
        self.assertEqual(indice.count('aria-current="page"'), 1)
        actual = reverse('curso:module_detail', kwargs={'course_slug': self.course.slug, 'module_slug': 'm3'})
        self.assertIn(f'href="{actual}" aria-current="page"', indice)
        for n in range(1, 5):
            self.assertIn(f'Tema {n}', indice)

    def test_check_solo_en_los_aprobados(self):
        indice = self._indice(self._get(self.mods[1]))
        self.assertEqual(indice.count('module-index__done'), 1)
        elementos = indice.split('<li>')[1:]
        self.assertEqual(len(elementos), 4)
        self.assertIn('module-index__done', elementos[0])
        self.assertIn('<span class="sr-only">Completado</span>', elementos[0])
        for elemento in elementos[1:]:
            self.assertNotIn('module-index__done', elemento)

    def test_columnas_segun_modulos_visibles(self):
        Module.objects.create(
            course=self.course, slug='borrador', order=9, titulo_es='Borrador', is_published=False,
        )
        indice = self._indice(self._get(self.mods[0]))
        # El alumno no ve el módulo sin publicar.
        self.assertIn('repeat(4, 1fr)', indice)
        self.assertNotIn('Borrador', indice)

    def test_con_7_modulos_en_la_vista_de_staff(self):
        for n in range(5, 7):
            Module.objects.create(course=self.course, slug=f'm{n}', order=n, titulo_es=f'Tema {n}', is_published=True)
        Module.objects.create(course=self.course, slug='m7', order=7, titulo_es='Tema 7', is_published=False)
        self.client.logout()
        self.client.force_login(User.objects.get(email='staff-barra@test.com'))
        indice = self._indice(self._get(self.mods[0]))
        self.assertIn('repeat(7, 1fr)', indice)
        self.assertEqual(indice.count('class="module-index__link"'), 7)


class AvisoCursoCompletadoTests(TestCase):
    """SPEC 09 · paso 9: aviso «Curso completado» arriba de la pantalla 08."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='aviso08@test.com', password='Secreta123!', name='Ana Aviso',
            phone='3001112233', position='Jefa',
        )
        self.course = Course.objects.create(slug='curso-aviso', titulo_es='Suma Claridad', is_published=True)
        self.client.force_login(self.user)

    def _matricular(self, n_modulos, aprobar=True):
        for n in range(1, n_modulos + 1):
            Module.objects.create(
                course=self.course, slug=f'm{n}', order=n, titulo_es=f'Tema {n}', is_published=True,
            )
        enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        enrollment.activate()
        if aprobar:
            ModuleCompletion.objects.filter(enrollment=enrollment).update(
                estado=ModuleCompletion.Estado.APROBADO,
            )
        return enrollment

    def _partes(self):
        response = self.client.get(reverse('curso:module_list', kwargs={'course_slug': self.course.slug}))
        self.assertEqual(response.status_code, 200)
        antes_de_main, _, en_main = response.content.decode().partition('<main id="main">')
        return antes_de_main, en_main

    def test_completado_muestra_el_aviso_fuera_de_main_con_la_cifra(self):
        self._matricular(6)
        antes_de_main, en_main = self._partes()
        self.assertInHTML(
            '<p class="sysmsg__text">Completaste los 6 módulos. Tu certificado ya está disponible.</p>',
            antes_de_main,
        )
        self.assertIn('sysmsg sysmsg--success', antes_de_main)
        self.assertIn('<button type="button" class="sysmsg__close" data-dismiss aria-label="Cerrar mensaje">', antes_de_main)
        self.assertNotIn('Tu certificado ya está disponible.', en_main)

    def test_con_un_modulo_va_en_singular(self):
        self._matricular(1)
        antes_de_main, _ = self._partes()
        self.assertInHTML(
            '<p class="sysmsg__text">Completaste el módulo. Tu certificado ya está disponible.</p>',
            antes_de_main,
        )

    def test_sin_completar_no_aparece(self):
        enrollment = self._matricular(3, aprobar=False)
        ModuleCompletion.objects.filter(enrollment=enrollment, module__order__lt=3).update(
            estado=ModuleCompletion.Estado.APROBADO,
        )
        antes_de_main, en_main = self._partes()
        self.assertNotIn('Tu certificado ya está disponible.', antes_de_main + en_main)
        self.assertNotIn('sysmsg--success', antes_de_main)
