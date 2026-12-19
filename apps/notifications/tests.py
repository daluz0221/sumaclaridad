from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.catalog.models import Course, Module
from apps.enrollment.models import Certificate, Enrollment, ModuleCompletion
from apps.notifications.services import enviar_aviso_caducidad

User = get_user_model()

BOGOTA = ZoneInfo('America/Bogota')


class AvisoCaducidadBase(TestCase):
    def setUp(self):
        self.course = Course.objects.create(
            slug='jefes-a-punto',
            titulo_es='Jefes a Punto',
            titulo_en='Leaders Ready',
        )
        self._n = 0

    def _enrollment(self, expiration_date, course=None):
        """Matrícula vigente creada sin pasar por save() ni activate()."""
        self._n += 1
        user = User.objects.create_user(
            email=f'alumno{self._n}@test.com',
            password='Secreta123!',
            name=f'Ana Pérez {self._n}',
            phone='3001234567',
            position='Jefe',
        )
        enrollment = Enrollment.objects.create(user=user, course=course or self.course)
        Enrollment.objects.filter(pk=enrollment.pk).update(
            active_access=True,
            expiration_date=expiration_date,
        )
        return Enrollment.objects.select_related('user', 'course').get(pk=enrollment.pk)

    def _en_dias(self, dias):
        return timezone.now() + timedelta(days=dias)


class EnviarAvisoCaducidadTests(AvisoCaducidadBase):
    """SPEC 04: servicio enviar_aviso_caducidad."""

    def test_envia_un_correo_al_alumno_desde_default_from_email(self):
        enrollment = self._enrollment(self._en_dias(10))

        with override_settings(DEFAULT_FROM_EMAIL='avisos@ejemplo.com'):
            enviar_aviso_caducidad(enrollment)

        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(correo.to, [enrollment.user.email])
        self.assertEqual(correo.from_email, 'avisos@ejemplo.com')
        self.assertEqual(correo.alternatives, [])

    def test_asunto_y_cuerpo_con_curso_y_fecha_larga(self):
        caducidad = datetime(2027, 6, 18, 10, 0, tzinfo=BOGOTA)
        enrollment = self._enrollment(caducidad)

        enviar_aviso_caducidad(enrollment)

        correo = mail.outbox[0]
        self.assertEqual(
            correo.subject,
            'Tu acceso a Jefes a Punto caduca el 18 de junio de 2027',
        )
        self.assertIn('Jefes a Punto', correo.body)
        self.assertIn('18 de junio de 2027', correo.body)
        self.assertIn(enrollment.user.name, correo.body)

    def test_fecha_en_zona_horaria_del_proyecto(self):
        # 2027-06-19 03:00 UTC es todavía el 18 de junio en Bogotá.
        caducidad = datetime(2027, 6, 19, 3, 0, tzinfo=ZoneInfo('UTC'))
        enviar_aviso_caducidad(self._enrollment(caducidad))
        self.assertIn('18 de junio de 2027', mail.outbox[0].subject)

    @override_settings(SITE_URL='https://cursos.ejemplo.com')
    def test_cuerpo_con_enlace_absoluto_al_curso(self):
        enviar_aviso_caducidad(self._enrollment(self._en_dias(10)))
        self.assertIn('https://cursos.ejemplo.com/curso/jefes-a-punto/', mail.outbox[0].body)

    def test_un_dia_en_singular(self):
        enviar_aviso_caducidad(self._enrollment(self._en_dias(1)))
        body = mail.outbox[0].body
        self.assertIn('1 día.', body)
        self.assertNotIn('1 días', body)

    def test_doce_dias_en_plural(self):
        enviar_aviso_caducidad(self._enrollment(self._en_dias(12)))
        self.assertIn('12 días', mail.outbox[0].body)

    def test_no_menciona_renovacion_ni_contacto(self):
        enviar_aviso_caducidad(self._enrollment(self._en_dias(10)))
        texto = (mail.outbox[0].subject + mail.outbox[0].body).lower()
        for palabra in ('renov', 'contact', 'responde'):
            self.assertNotIn(palabra, texto)

    def test_marca_la_fecha_de_caducidad_avisada(self):
        enrollment = self._enrollment(self._en_dias(10))

        enviar_aviso_caducidad(enrollment)

        enrollment.refresh_from_db()
        self.assertEqual(enrollment.aviso_caducidad_para, enrollment.expiration_date)

    @patch('apps.notifications.services.send_mail', side_effect=ConnectionError('SMTP caído'))
    def test_si_falla_el_envio_la_excepcion_sube_y_no_marca(self, _mock_send):
        enrollment = self._enrollment(self._en_dias(10))

        with self.assertRaises(ConnectionError):
            enviar_aviso_caducidad(enrollment)

        enrollment.refresh_from_db()
        self.assertIsNone(enrollment.aviso_caducidad_para)

    def test_marcar_no_cambia_rol_ni_crea_avances_ni_certificados(self):
        Module.objects.create(course=self.course, slug='unico', titulo_es='Único')
        enrollment = self._enrollment(self._en_dias(10))
        rol_antes = enrollment.user.role

        enviar_aviso_caducidad(enrollment)

        enrollment.user.refresh_from_db()
        self.assertEqual(enrollment.user.role, rol_antes)
        self.assertFalse(ModuleCompletion.objects.filter(enrollment=enrollment).exists())
        self.assertFalse(Certificate.objects.filter(enrollment=enrollment).exists())
