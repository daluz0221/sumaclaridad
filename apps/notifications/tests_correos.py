"""SPEC 13: motores de correo y servicio de envío."""
import ast
from io import StringIO
from unittest.mock import patch

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.notifications.correos import CORREOS, enviar, renderizar
from apps.notifications.models import SentEmail
from apps.notifications.motores import (
    Correo, ErrorEnvioCorreo, MotorCorreo, MotorDjango, obtener_motor,
)

RUTA_TESTS = 'apps.notifications.tests_correos'
ENVIO_BACKEND = 'django.core.mail.backends.locmem.EmailBackend.send_messages'

# Correo de prueba en memoria, sobre las plantillas base reales.
PLANTILLAS = {
    'emails/prueba/asunto.txt': '{% autoescape off %}Hola,\n{{ nombre }}\n{% endautoescape %}\n',
    'emails/prueba/cuerpo.txt': (
        '{% extends "emails/base.txt" %}'
        '{% block contenido %}Texto para {{ nombre }}{% endblock %}'
        '{% block motivo %}Motivo de prueba{% endblock %}'
    ),
    'emails/prueba/cuerpo.html': (
        '{% extends "emails/base.html" %}'
        '{% block titulo %}Título{% endblock %}'
        '{% block contenido %}<p>HTML para {{ nombre }}</p>'
        '{% include "emails/_boton.html" with texto="Abrir" url="https://ejemplo.com/x/" %}'
        '{% endblock %}'
        '{% block motivo %}Motivo de prueba{% endblock %}'
    ),
}
TEMPLATES_PRUEBA = [{
    **settings.TEMPLATES[0],
    'APP_DIRS': False,
    'OPTIONS': {
        **settings.TEMPLATES[0]['OPTIONS'],
        'loaders': [
            ('django.template.loaders.locmem.Loader', PLANTILLAS),
            'django.template.loaders.filesystem.Loader',
        ],
    },
}]


class MotorDePrueba(MotorCorreo):
    """Guarda los correos que recibe, sin pasar por django.core.mail."""

    recibidos = []

    def enviar(self, correo):
        self.recibidos.append(correo)


class NoEsUnMotor:
    pass


@override_settings(
    TEMPLATES=TEMPLATES_PRUEBA,
    DEFAULT_FROM_EMAIL='Marca <avisos@ejemplo.com>',
    SITE_URL='https://cursos.ejemplo.com',
)
class EnviarTests(TestCase):
    def setUp(self):
        MotorDePrueba.recibidos.clear()

    def _enviar(self, **kwargs):
        enviar('prueba', {'nombre': 'Ana & Luis'}, ['ana@test.com'], **kwargs)

    def test_envia_texto_y_html_desde_default_from_email(self):
        self._enviar()

        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(correo.from_email, 'Marca <avisos@ejemplo.com>')
        self.assertEqual(correo.to, ['ana@test.com'])
        self.assertIn('Texto para Ana & Luis', correo.body)
        self.assertEqual(len(correo.alternatives), 1)
        html, tipo_mime = correo.alternatives[0]
        self.assertEqual(tipo_mime, 'text/html')
        self.assertIn('HTML para Ana &amp; Luis', html)

    def test_las_bases_llevan_marca_enlace_y_motivo_sin_recursos_externos(self):
        _, texto, html = renderizar('prueba', {'nombre': 'Ana'})

        self.assertIn('—\nSuma Claridad · https://cursos.ejemplo.com\nMotivo de prueba', texto)
        self.assertIn('Suma Claridad</td>', html)
        self.assertIn('href="https://cursos.ejemplo.com"', html)
        self.assertIn('href="https://ejemplo.com/x/"', html)
        self.assertIn('Motivo de prueba', html)
        for externo in ('<img', '<link', '<style', '<script', '@import', 'url('):
            self.assertNotIn(externo, html)

    def test_el_asunto_sale_en_una_sola_linea(self):
        self._enviar()
        self.assertEqual(mail.outbox[0].subject, 'Hola, Ana & Luis')

    def test_con_tipo_registra_el_envio_con_el_texto_plano(self):
        self._enviar(tipo=SentEmail.Tipo.BIENVENIDA)

        registro = SentEmail.objects.get()
        self.assertTrue(registro.exito)
        self.assertEqual(registro.error, '')
        self.assertEqual(registro.tipo, SentEmail.Tipo.BIENVENIDA)
        self.assertEqual(registro.destinatario, 'ana@test.com')
        self.assertEqual(registro.asunto, 'Hola, Ana & Luis')
        self.assertEqual(registro.cuerpo, mail.outbox[0].body)

    @patch(ENVIO_BACKEND, side_effect=ConnectionError('SMTP caído'))
    def test_con_tipo_registra_el_fallo_y_relanza(self, _mock):
        with self.assertRaises(ErrorEnvioCorreo):
            self._enviar(tipo=SentEmail.Tipo.RESET)

        registro = SentEmail.objects.get()
        self.assertFalse(registro.exito)
        self.assertEqual(registro.error, 'SMTP caído')

    def test_sin_tipo_no_registra(self):
        self._enviar()
        self.assertFalse(SentEmail.objects.exists())

    @patch(ENVIO_BACKEND, side_effect=ConnectionError('SMTP caído'))
    def test_sin_tipo_el_fallo_sube_y_no_registra(self, _mock):
        with self.assertRaises(ErrorEnvioCorreo):
            self._enviar()
        self.assertFalse(SentEmail.objects.exists())

    @override_settings(MOTOR_CORREO=f'{RUTA_TESTS}.MotorDePrueba')
    def test_entrega_el_correo_completo_al_motor_configurado(self):
        self._enviar(reply_to=['visitante@test.com'])

        _, texto, html = renderizar('prueba', {'nombre': 'Ana & Luis'})
        self.assertEqual(MotorDePrueba.recibidos, [Correo(
            asunto='Hola, Ana & Luis',
            texto=texto,
            html=html,
            remitente='Marca <avisos@ejemplo.com>',
            destinatarios=('ana@test.com',),
            reply_to=('visitante@test.com',),
        )])
        self.assertEqual(mail.outbox, [])

    @override_settings(MOTOR_CORREO='no.existe.Motor')
    def test_con_un_motor_no_valido_registra_el_fallo_y_relanza(self):
        with self.assertRaises(ImproperlyConfigured):
            self._enviar(tipo=SentEmail.Tipo.CADUCIDAD)

        registro = SentEmail.objects.get()
        self.assertFalse(registro.exito)
        self.assertIn('no.existe.Motor', registro.error)


class MotoresTests(SimpleTestCase):
    def test_motor_django_convierte_el_error_y_conserva_su_texto(self):
        correo = Correo('Asunto', 'Texto', '<p>HTML</p>', 'a@test.com', ('b@test.com',))
        original = ConnectionError('SMTP caído')

        with patch(ENVIO_BACKEND, side_effect=original):
            with self.assertRaisesMessage(ErrorEnvioCorreo, 'SMTP caído') as cm:
                MotorDjango().enviar(correo)

        self.assertIs(cm.exception.__cause__, original)

    def test_motor_por_defecto(self):
        self.assertIsInstance(obtener_motor(), MotorDjango)

    def test_obtener_motor_rechaza_rutas_y_clases_no_validas(self):
        for ruta in ('', 'no.existe.Motor', f'{RUTA_TESTS}.NoExiste', f'{RUTA_TESTS}.NoEsUnMotor'):
            with self.subTest(ruta=ruta), override_settings(MOTOR_CORREO=ruta):
                with self.assertRaises(ImproperlyConfigured):
                    obtener_motor()

    @override_settings(MOTOR_CORREO='no.existe.Motor')
    def test_ready_con_un_motor_no_valido_solo_escribe_en_el_log(self):
        with self.assertLogs('apps.notifications.apps', level='ERROR') as logs:
            apps.get_app_config('notifications').ready()

        self.assertIn('MOTOR_CORREO no es válido: no se enviará ningún correo', logs.output[0])
        self.assertIn('no.existe.Motor', logs.output[0])


class ImportacionesTests(SimpleTestCase):
    """Solo motores.py conoce django.core.mail: cambiar de proveedor no toca nada más."""

    @staticmethod
    def _importa_correo_de_django(codigo):
        for nodo in ast.walk(ast.parse(codigo)):
            if isinstance(nodo, ast.Import):
                nombres = [alias.name for alias in nodo.names]
            elif isinstance(nodo, ast.ImportFrom) and not nodo.level:
                nombres = [nodo.module, *(f'{nodo.module}.{alias.name}' for alias in nodo.names)]
            else:
                continue
            if any(f'{nombre}.'.startswith('django.core.mail.') for nombre in nombres):
                return True
        return False

    def test_solo_motores_importa_django_core_mail(self):
        encontrados = [
            ruta.relative_to(settings.BASE_DIR).as_posix()
            for carpeta in ('apps', 'core')
            for ruta in sorted((settings.BASE_DIR / carpeta).rglob('*.py'))
            if not ruta.name.startswith('test')
            and self._importa_correo_de_django(ruta.read_text(encoding='utf-8'))
        ]
        self.assertEqual(encontrados, ['apps/notifications/motores.py'])


@override_settings(
    CORREO_LUFEP_VALIDACION='validacion@test.com',
    SITE_URL='https://cursos.ejemplo.com',
)
class VerificarCorreoTests(TestCase):
    """Comando verificar_correo, que se ejecuta en cada arranque del contenedor."""

    def _run(self):
        out = StringIO()
        call_command('verificar_correo', stdout=out)
        return out.getvalue()

    def _comprobar_fallo(self, texto):
        with self.assertRaisesMessage(CommandError, texto):
            self._run()
        registro = SentEmail.objects.get()
        self.assertEqual(registro.tipo, SentEmail.Tipo.VERIFICACION)
        self.assertFalse(registro.exito)
        self.assertIn(texto, registro.error)

    def test_envia_la_verificacion_y_la_registra(self):
        salida = self._run()

        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(correo.to, ['validacion@test.com'])
        self.assertEqual(
            correo.subject, 'Correo healthcheck para sistema de correos web sumaclaridad')
        for cuerpo in (correo.body, correo.alternatives[0][0]):
            self.assertIn('El sistema de correos de https://cursos.ejemplo.com funciona.', cuerpo)
            self.assertIn(settings.MOTOR_CORREO, cuerpo)
        self.assertIn(
            'Correo de verificación enviado a validacion@test.com. Comprueba que ha llegado.',
            salida,
        )
        registro = SentEmail.objects.get()
        self.assertEqual(registro.tipo, SentEmail.Tipo.VERIFICACION)
        self.assertTrue(registro.exito)

    @override_settings(CORREO_LUFEP_VALIDACION='')
    def test_sin_la_variable_no_envia_nada_y_termina_bien(self):
        self.assertIn('no se envía la verificación', self._run())
        self.assertEqual(mail.outbox, [])
        self.assertFalse(SentEmail.objects.exists())

    @patch(ENVIO_BACKEND, side_effect=ConnectionError('SMTP caído'))
    def test_si_el_motor_falla_termina_con_error(self, _mock):
        self._comprobar_fallo('SMTP caído')

    @override_settings(MOTOR_CORREO='no.existe.Motor')
    def test_con_un_motor_no_valido_termina_con_error(self):
        self._comprobar_fallo('no.existe.Motor')


@override_settings(SITE_URL='https://cursos.ejemplo.com')
class VistaPreviaTests(TestCase):
    """/admin/correos/: vista previa para el staff, sin enviar nada."""

    def _entrar(self, **extra):
        user = get_user_model().objects.create_user(
            email='persona@test.com', password='Secreta123!', name='Persona',
            phone='3001234567', position='Jefa', **extra,
        )
        self.client.force_login(user)

    def _urls(self):
        return [reverse('correos_lista'), *(reverse('correos_ver', args=[n]) for n in CORREOS)]

    def test_el_staff_ve_la_lista_con_los_enlaces(self):
        self._entrar(is_staff=True)

        response = self.client.get('/admin/correos/')

        for nombre in CORREOS:
            self.assertContains(response, f'href="/admin/correos/{nombre}/"')
            self.assertContains(response, f'href="/admin/correos/{nombre}/?formato=texto"')
        self.assertContains(response, 'Restablece tu contraseña — Suma Claridad')

    def test_el_staff_ve_cada_correo_en_html_y_en_texto(self):
        self._entrar(is_staff=True)
        for nombre in CORREOS:
            with self.subTest(correo=nombre):
                url = f'/admin/correos/{nombre}/'
                html = self.client.get(url)
                self.assertEqual(html['Content-Type'], 'text/html; charset=utf-8')
                self.assertContains(html, 'Suma Claridad</td>')
                for externo in ('<img', '<link', '<style', '<script', '@import', 'url('):
                    self.assertNotContains(html, externo)

                texto = self.client.get(url, {'formato': 'texto'})
                self.assertEqual(texto['Content-Type'], 'text/plain; charset=utf-8')
                self.assertContains(texto, 'Suma Claridad · https://cursos.ejemplo.com')
                self.assertNotContains(texto, '<')

    @override_settings(TEMPLATES=[{
        **settings.TEMPLATES[0],
        'OPTIONS': {**settings.TEMPLATES[0]['OPTIONS'], 'string_if_invalid': 'FALTA-%s'},
    }])
    def test_los_ejemplos_rellenan_todas_las_variables(self):
        self._entrar(is_staff=True)
        for nombre in CORREOS:
            for formato in ('html', 'texto'):
                with self.subTest(correo=nombre, formato=formato):
                    response = self.client.get(f'/admin/correos/{nombre}/', {'formato': formato})
                    self.assertNotContains(response, 'FALTA-')

    def test_sin_staff_va_al_login_del_admin(self):
        for sesion in ('sin sesión', 'alumno'):
            if sesion == 'alumno':
                self._entrar()
            for url in self._urls():
                with self.subTest(sesion=sesion, url=url):
                    self.assertRedirects(
                        self.client.get(url), f'{reverse("admin:login")}?next={url}',
                        fetch_redirect_response=False,
                    )

    def test_un_nombre_desconocido_da_404(self):
        self._entrar(is_staff=True)
        self.assertEqual(self.client.get('/admin/correos/no-existe/').status_code, 404)

    def test_la_vista_previa_no_envia_ni_registra(self):
        self._entrar(is_staff=True)
        for url in self._urls():
            self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(mail.outbox, [])
        self.assertFalse(SentEmail.objects.exists())
