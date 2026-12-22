from datetime import datetime, timedelta
from io import StringIO
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.mail.backends.locmem import EmailBackend
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.catalog.models import Course, Module
from apps.enrollment.models import Certificate, Enrollment, ModuleCompletion
from apps.notifications.models import SentEmail
from apps.notifications.motores import ErrorEnvioCorreo
from apps.notifications.services import contexto_aviso_caducidad, enviar_aviso_caducidad

User = get_user_model()

BOGOTA = ZoneInfo('America/Bogota')
ENVIO_BACKEND = 'django.core.mail.backends.locmem.EmailBackend.send_messages'


class AvisoCaducidadBase(TestCase):
    def setUp(self):
        self.course = Course.objects.create(
            slug='suma-claridad',
            titulo_es='Suma Claridad',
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

    def test_asunto_y_cuerpo_con_curso_y_fecha_larga(self):
        caducidad = datetime(2027, 6, 18, 10, 0, tzinfo=BOGOTA)
        enrollment = self._enrollment(caducidad)

        enviar_aviso_caducidad(enrollment)

        correo = mail.outbox[0]
        self.assertEqual(
            correo.subject,
            'Tu acceso a Suma Claridad caduca el 18 de junio de 2027',
        )
        self.assertIn('Tu acceso al curso Suma Claridad caduca', correo.body)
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
        self.assertIn('https://cursos.ejemplo.com/curso/suma-claridad/', mail.outbox[0].body)

    @override_settings(SITE_URL='https://cursos.ejemplo.com')
    def test_html_con_el_boton_al_curso(self):
        enrollment = self._enrollment(datetime(2027, 6, 18, 10, 0, tzinfo=BOGOTA))

        enviar_aviso_caducidad(enrollment)

        html, tipo_mime = mail.outbox[0].alternatives[0]
        enlace = f'https://cursos.ejemplo.com/curso/{self.course.slug}/'
        self.assertEqual(tipo_mime, 'text/html')
        self.assertRegex(html, rf'<a href="{enlace}"[^>]*>Ir a mi curso</a>')
        self.assertIn(self.course.titulo_es, html)
        self.assertIn('18 de junio de 2027', html)
        self.assertIn(enrollment.user.name, html)
        self.assertIn('porque tienes una matrícula activa en Suma Claridad.', html)

    @override_settings(SITE_URL='https://cursos.ejemplo.com')
    def test_texto_plano_completo(self):
        enrollment = self._enrollment(self._en_dias(12))

        enviar_aviso_caducidad(enrollment)

        datos = contexto_aviso_caducidad(enrollment)
        self.assertEqual(
            mail.outbox[0].body.strip(),
            f'Hola, {enrollment.user.name}:\n\n'
            f'Tu acceso al curso {self.course.titulo_es} caduca el {datos["fecha"]}. '
            'Te quedan 12 días.\n\n'
            'Aprovecha este tiempo para terminar los módulos que tengas pendientes '
            'antes de esa fecha.\n\n'
            'Entra a tu curso aquí:\n'
            f'{datos["enlace"]}\n\n'
            '—\n'
            'Suma Claridad · https://cursos.ejemplo.com\n'
            'Recibes este correo porque tienes una matrícula activa en Suma Claridad.',
        )

    def test_registra_el_envio_en_sentemail(self):
        enrollment = self._enrollment(self._en_dias(10))

        enviar_aviso_caducidad(enrollment)

        registro = SentEmail.objects.get()
        self.assertEqual(registro.tipo, SentEmail.Tipo.CADUCIDAD)
        self.assertEqual(registro.destinatario, enrollment.user.email)
        self.assertTrue(registro.exito)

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

    @patch(ENVIO_BACKEND, side_effect=ConnectionError('SMTP caído'))
    def test_si_falla_el_envio_la_excepcion_sube_y_no_marca(self, _mock_send):
        enrollment = self._enrollment(self._en_dias(10))

        with self.assertRaises(ErrorEnvioCorreo):
            enviar_aviso_caducidad(enrollment)

        enrollment.refresh_from_db()
        self.assertIsNone(enrollment.aviso_caducidad_para)
        registro = SentEmail.objects.get()
        self.assertFalse(registro.exito)
        self.assertEqual(registro.error, 'SMTP caído')

    def test_marcar_no_cambia_rol_ni_crea_avances_ni_certificados(self):
        Module.objects.create(course=self.course, slug='unico', titulo_es='Único')
        enrollment = self._enrollment(self._en_dias(10))
        rol_antes = enrollment.user.role

        enviar_aviso_caducidad(enrollment)

        enrollment.user.refresh_from_db()
        self.assertEqual(enrollment.user.role, rol_antes)
        self.assertFalse(ModuleCompletion.objects.filter(enrollment=enrollment).exists())
        self.assertFalse(Certificate.objects.filter(enrollment=enrollment).exists())


class AvisarCaducidadCommandTests(AvisoCaducidadBase):
    """SPEC 04: comando avisar_caducidad."""

    def _run(self, *args):
        out, err = StringIO(), StringIO()
        call_command('avisar_caducidad', *args, stdout=out, stderr=err)
        return out.getvalue(), err.getvalue()

    def _marcada(self, enrollment):
        enrollment.refresh_from_db()
        return enrollment.aviso_caducidad_para == enrollment.expiration_date

    def test_envia_y_marca_las_matriculas_por_avisar(self):
        a = self._enrollment(self._en_dias(5))
        b = self._enrollment(self._en_dias(14))
        fuera = self._enrollment(self._en_dias(30))

        out, _ = self._run()

        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(
            sorted(m.to[0] for m in mail.outbox),
            sorted([a.user.email, b.user.email]),
        )
        self.assertTrue(self._marcada(a))
        self.assertTrue(self._marcada(b))
        self.assertFalse(self._marcada(fuera))
        self.assertIn(f'Avisado: {a.user.email} — Suma Claridad — caduca el ', out)
        self.assertIn('Avisos enviados: 2. Fallos: 0.', out)

    def test_segunda_ejecucion_no_envia_ninguno(self):
        self._enrollment(self._en_dias(5))
        self._enrollment(self._en_dias(14))

        self._run()
        mail.outbox.clear()
        out, _ = self._run()

        self.assertEqual(len(mail.outbox), 0)
        self.assertIn('Avisos enviados: 0. Fallos: 0.', out)

    def test_matricula_renovada_vuelve_a_avisarse(self):
        enrollment = self._enrollment(self._en_dias(5))
        Enrollment.objects.filter(pk=enrollment.pk).update(
            aviso_caducidad_para=enrollment.expiration_date - timedelta(days=180),
        )

        self._run()

        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(self._marcada(enrollment))

    def test_dry_run_lista_sin_enviar_ni_marcar(self):
        a = self._enrollment(self._en_dias(5))
        b = self._enrollment(self._en_dias(14))

        out, _ = self._run('--dry-run')

        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(self._marcada(a))
        self.assertFalse(self._marcada(b))
        self.assertIn(f'Se avisaría: {a.user.email} — Suma Claridad — caduca el ', out)
        self.assertIn(f'Se avisaría: {b.user.email} — Suma Claridad — caduca el ', out)
        self.assertIn('Simulación: 2 aviso(s) por enviar.', out)

    def test_si_falla_un_envio_sigue_con_los_demas_y_termina_con_error(self):
        falla = self._enrollment(self._en_dias(5))
        ok = self._enrollment(self._en_dias(14))

        envio_real = EmailBackend.send_messages

        def envio_que_falla(backend, mensajes):
            if mensajes[0].to == [falla.user.email]:
                raise ConnectionError('SMTP caído')
            return envio_real(backend, mensajes)

        out, err = StringIO(), StringIO()
        with patch(ENVIO_BACKEND, autospec=True, side_effect=envio_que_falla):
            with self.assertRaises(CommandError):
                call_command('avisar_caducidad', stdout=out, stderr=err)

        self.assertEqual([m.to for m in mail.outbox], [[ok.user.email]])
        self.assertTrue(self._marcada(ok))
        self.assertFalse(self._marcada(falla))
        self.assertIn(f'Error: {falla.user.email} — Suma Claridad: SMTP caído', err.getvalue())
        self.assertIn('Avisos enviados: 1. Fallos: 1.', out.getvalue())

    def test_sin_matriculas_por_avisar_termina_sin_error(self):
        out, err = self._run()

        self.assertEqual(len(mail.outbox), 0)
        self.assertIn('Avisos enviados: 0. Fallos: 0.', out)
        self.assertEqual(err, '')
