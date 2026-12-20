from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Course, Module, Resource
from apps.enrollment.models import Certificate, Enrollment, ModuleCompletion
from apps.notifications.models import SentEmail
from apps.pages.models import FaqItem, HomePage, HomeStep
from apps.reviews.models import Review

User = get_user_model()


def crear_usuario(email='ana@test.com', **extra):
    datos = {
        'password': 'Secreta123!',
        'name': 'Ana Pérez',
        'phone': '3001234567',
        'position': 'Jefa',
    }
    datos.update(extra)
    return User.objects.create_user(email=email, **datos)


def caducar_matriculas(course):
    Enrollment.objects.filter(course=course).update(
        expiration_date=timezone.now() - timedelta(days=1),
    )


class SoftDeleteCursoTests(TestCase):
    def setUp(self):
        self.course = Course.objects.create(slug='curso', titulo_es='Curso')
        self.module = Module.objects.create(
            course=self.course, slug='m1', order=1, titulo_es='M1',
        )
        self.resource = Resource.objects.create(
            module=self.module, tipo=Resource.Tipo.TEXTO, order=1, titulo_es='Notas',
        )
        self.user = crear_usuario()
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.enrollment.activate()
        # SPEC 09: un curso con matrículas vigentes no se elimina. Se caduca la matrícula.
        caducar_matriculas(self.course)

    def test_borrar_curso_no_lo_quita_de_la_base_y_arrastra_hijos(self):
        self.course.delete()

        self.assertFalse(Course.objects.filter(pk=self.course.pk).exists())
        self.assertTrue(Course.all_objects.filter(pk=self.course.pk, deleted_at__isnull=False).exists())
        self.assertFalse(Module.objects.filter(pk=self.module.pk).exists())
        self.assertFalse(Resource.objects.filter(pk=self.resource.pk).exists())
        self.assertFalse(Enrollment.objects.filter(pk=self.enrollment.pk).exists())
        self.assertFalse(
            ModuleCompletion.objects.filter(enrollment=self.enrollment).exists()
        )

    def test_restaurar_curso_recupera_la_cascada(self):
        self.course.delete()
        Course.all_objects.get(pk=self.course.pk).restore()

        self.assertTrue(Course.objects.filter(pk=self.course.pk).exists())
        self.assertTrue(Module.objects.filter(pk=self.module.pk).exists())
        self.assertTrue(Resource.objects.filter(pk=self.resource.pk).exists())
        self.assertTrue(Enrollment.objects.filter(pk=self.enrollment.pk).exists())

    def test_modulo_borrado_antes_no_vuelve_al_restaurar_el_curso(self):
        otro = Module.objects.create(
            course=self.course, slug='m2', order=2, titulo_es='M2',
        )
        otro.delete()
        self.course.delete()
        Course.all_objects.get(pk=self.course.pk).restore()

        self.assertTrue(Module.objects.filter(pk=self.module.pk).exists())
        self.assertFalse(Module.objects.filter(pk=otro.pk).exists())

    def test_slug_de_curso_eliminado_se_puede_reutilizar(self):
        self.course.delete()
        nuevo = Course.objects.create(slug='curso', titulo_es='Otro')
        self.assertEqual(nuevo.slug, 'curso')
        self.assertEqual(Course.objects.filter(slug='curso').count(), 1)

    def test_curso_eliminado_no_aparece_en_mis_cursos(self):
        staff = crear_usuario(email='staff@test.com', is_staff=True)
        self.client.force_login(staff)
        self.course.titulo_es = 'Admin curso'
        self.course.save(update_fields=['titulo_es'])
        self.course.delete()
        response = self.client.get(reverse('curso:home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Sin cursos')
        self.assertNotContains(response, 'Admin curso')
        detalle = self.client.get(reverse('curso:module_list', args=[self.course.slug]))
        self.assertEqual(detalle.status_code, 404)


class SoftDeleteUsuarioTests(TestCase):
    @override_settings(AXES_ENABLED=False)  # client.login() no pasa request a AxesBackend
    def test_usuario_eliminado_no_entra_y_el_email_sigue_reservado(self):
        user = crear_usuario()
        user.delete()
        user.refresh_from_db()

        self.assertFalse(User.objects.filter(email='ana@test.com').exists())
        self.assertFalse(user.is_active)
        self.assertFalse(self.client.login(email='ana@test.com', password='Secreta123!'))
        self.assertTrue(User.all_objects.filter(email='ana@test.com').exists())

    def test_borrar_usuario_arrastra_matricula_y_opinion(self):
        user = crear_usuario()
        course = Course.objects.create(slug='c', titulo_es='C')
        enrollment = Enrollment.objects.create(user=user, course=course)
        review = Review.objects.create(user=user, texto='Una opinión de prueba con más de veinte.')
        user.delete()

        self.assertFalse(Enrollment.objects.filter(pk=enrollment.pk).exists())
        self.assertFalse(Review.objects.filter(pk=review.pk).exists())
        User.all_objects.get(pk=user.pk).restore()
        self.assertTrue(User.objects.filter(pk=user.pk, is_active=True).exists())
        self.assertTrue(Enrollment.objects.filter(pk=enrollment.pk).exists())
        self.assertTrue(Review.objects.filter(pk=review.pk).exists())


class SoftDeleteHomeYCorreoTests(TestCase):
    def test_paso_de_home_eliminado_no_sale_en_la_portada(self):
        home = HomePage.load()
        paso = home.steps.first()
        titulo = paso.titulo_es
        paso.delete()

        response = self.client.get('/')
        self.assertNotContains(response, titulo)
        self.assertTrue(HomeStep.all_objects.filter(pk=paso.pk, deleted_at__isnull=False).exists())

    def test_pregunta_eliminada_no_sale_aunque_este_activa(self):
        home = HomePage.load()
        faq = home.faqs.filter(activa=True, mostrar_en_home=True).first()
        pregunta = faq.pregunta_es
        faq.delete()

        response = self.client.get('/')
        self.assertNotContains(response, pregunta)

    def test_correo_de_reset_queda_registrado_y_se_puede_retirar(self):
        crear_usuario(email='reset@test.com')
        self.client.post(reverse('accounts:password_reset'), {'email': 'reset@test.com'})

        correo = SentEmail.objects.get(destinatario='reset@test.com')
        self.assertEqual(correo.tipo, SentEmail.Tipo.RESET)
        self.assertTrue(correo.exito)
        correo.delete()
        self.assertFalse(SentEmail.objects.filter(pk=correo.pk).exists())
        self.assertTrue(SentEmail.all_objects.filter(pk=correo.pk).exists())


class SoftDeleteAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            email='admin@test.com',
            password='Secreta123!',
            name='Admin',
            phone='3000000000',
            position='Admin',
        )
        self.client.force_login(self.admin)
        self.course = Course.objects.create(slug='admin-curso', titulo_es='Admin curso')

    def test_borrar_desde_el_admin_es_logico(self):
        url = reverse('admin:catalog_course_delete', args=[self.course.pk])
        response = self.client.post(url, {'post': 'yes'})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Course.objects.filter(pk=self.course.pk).exists())
        self.assertTrue(Course.all_objects.filter(pk=self.course.pk).exists())

    def test_listado_oculta_eliminados_y_el_filtro_los_muestra(self):
        self.course.delete()
        lista = reverse('admin:catalog_course_changelist')
        self.assertNotContains(self.client.get(lista), 'Admin curso')
        self.assertContains(self.client.get(lista, {'eliminado': 'si'}), 'Admin curso')

    def test_accion_restaurar(self):
        self.course.delete()
        lista = reverse('admin:catalog_course_changelist')
        self.client.post(lista + '?eliminado=si', {
            'action': 'restaurar_seleccionados',
            '_selected_action': [str(self.course.pk)],
        })
        self.assertTrue(Course.objects.filter(pk=self.course.pk).exists())

    def test_admin_no_puede_eliminarse_a_si_mismo(self):
        url = reverse('admin:accounts_user_delete', args=[self.admin.pk])
        response = self.client.post(url, {'post': 'yes'})
        self.assertEqual(response.status_code, 403)
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())


class SoftDeleteCertificadoTests(TestCase):
    def test_certificado_eliminado_no_cuenta_como_emitido(self):
        user = crear_usuario()
        course = Course.objects.create(slug='cert', titulo_es='Cert')
        Module.objects.create(course=course, slug='unico', titulo_es='Único')
        enrollment = Enrollment.objects.create(user=user, course=course)
        enrollment.activate()
        row = ModuleCompletion.objects.get(enrollment=enrollment)
        row.estado = ModuleCompletion.Estado.APROBADO
        row.save()
        certificate = Certificate.objects.get(enrollment=enrollment)
        certificate.delete()

        self.assertFalse(
            Enrollment.objects.filter(pk=enrollment.pk).filter(
                certificate__isnull=False, certificate__deleted_at__isnull=True,
            ).exists()
        )
        enrollment.issue_certificate_if_ready()
        self.assertTrue(Certificate.objects.filter(enrollment=enrollment).exists())


@patch('apps.documents.services.store_certificate_pdf', return_value='certificates/test.pdf')
class CertificadoFueraDeCascadaTests(TestCase):
    """SPEC 09, paso 2: los certificados no entran en la cascada del borrado lógico."""

    def setUp(self):
        self.user = crear_usuario(email='cascada@test.com')
        self.course = Course.objects.create(slug='cascada', titulo_es='Cascada')
        self.module = Module.objects.create(course=self.course, slug='unico', order=1, titulo_es='Único')
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        with patch('apps.documents.services.store_certificate_pdf', return_value='certificates/test.pdf'):
            self.enrollment.activate()
            row = ModuleCompletion.objects.get(enrollment=self.enrollment)
            row.estado = ModuleCompletion.Estado.APROBADO
            row.save()
        self.certificate = Certificate.objects.get(enrollment=self.enrollment)

    def test_eliminar_curso_no_marca_el_certificado(self, _store):
        caducar_matriculas(self.course)
        self.course.delete()

        self.assertFalse(Module.objects.filter(pk=self.module.pk).exists())
        self.assertFalse(Enrollment.objects.filter(pk=self.enrollment.pk).exists())
        self.assertFalse(ModuleCompletion.objects.filter(enrollment=self.enrollment).exists())
        self.assertTrue(Certificate.objects.filter(pk=self.certificate.pk).exists())

    def test_eliminar_matricula_no_marca_el_certificado(self, _store):
        self.enrollment.delete()
        self.assertTrue(Certificate.objects.filter(pk=self.certificate.pk).exists())

    def test_eliminar_usuario_no_marca_el_certificado(self, _store):
        self.user.delete()
        self.assertTrue(Certificate.objects.filter(pk=self.certificate.pk).exists())

    def test_restaurar_curso_no_cambia_el_certificado(self, _store):
        caducar_matriculas(self.course)
        self.course.delete()
        Course.all_objects.get(pk=self.course.pk).restore()

        cert = Certificate.all_objects.get(pk=self.certificate.pk)
        self.assertIsNone(cert.deleted_at)
        self.assertEqual(cert.codigo, self.certificate.codigo)
        self.assertEqual(Certificate.all_objects.filter(enrollment=self.enrollment).count(), 1)

    def test_curso_eliminado_no_emite_certificados(self, _store):
        otro = crear_usuario(email='otro@test.com')
        enrollment = Enrollment.objects.create(user=otro, course=self.course)
        enrollment.activate()
        ModuleCompletion.objects.filter(enrollment=enrollment).update(
            estado=ModuleCompletion.Estado.APROBADO,
        )
        Course.all_objects.filter(pk=self.course.pk).update(deleted_at=timezone.now())
        enrollment = Enrollment.objects.get(pk=enrollment.pk)

        self.assertIsNone(enrollment.issue_certificate_if_ready())
        self.assertFalse(Certificate.all_objects.filter(enrollment=enrollment).exists())
