from datetime import date

from django.contrib.auth import get_user_model
from django.template.defaultfilters import date as date_filter
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Course
from apps.enrollment.models import Enrollment
from apps.pages.models import LegalDocument, LegalSection

User = get_user_model()


class UserModelTests(TestCase):
    def test_create_user_with_email_login(self):
        user = User.objects.create_user(
            email='alumno@test.com',
            password='Secreta123!',
            name='Ana Pérez',
            phone='3001234567',
            position='Gerente',
        )
        self.assertEqual(user.email, 'alumno@test.com')
        self.assertEqual(user.USERNAME_FIELD, 'email')
        self.assertTrue(user.check_password('Secreta123!'))
        self.assertEqual(user.role, User.Role.VISITANT)
        self.assertFalse(user.is_staff)

    def test_create_superuser_flags(self):
        admin = User.objects.create_superuser(
            email='admin@test.com',
            password='Secreta123!',
            name='Admin Uno',
            phone='3000000001',
            position='Admin',
        )
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertEqual(admin.role, User.Role.ADMIN)

    def test_register_requires_consent(self):
        client = Client()
        url = reverse('accounts:register')
        payload = {
            'email': 'nuevo@test.com',
            'name': 'Nuevo',
            'phone_prefix': '+57',
            'phone_number': '3001112233',
            'position': 'Analista',
            'company': '',
            'profession': '',
            'password1': 'Secreta123!',
            'password2': 'Secreta123!',
            # sin accepted_consent
        }
        response = client.post(url, payload)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email='nuevo@test.com').exists())

    def test_register_with_consent_creates_user_and_logs_in(self):
        client = Client()
        url = reverse('accounts:register')
        payload = {
            'email': 'ok@test.com',
            'name': 'Ok User',
            'phone_prefix': '+57',
            'phone_number': '3001112233',
            'position': 'Analista',
            'company': 'ACME',
            'profession': '',
            'password1': 'Secreta123!',
            'password2': 'Secreta123!',
            'accepted_consent': True,
        }
        response = client.post(url, payload)
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(email='ok@test.com')
        self.assertTrue(user.accepted_consent)
        self.assertIsNotNone(user.consent_date)
        self.assertEqual(user.role, User.Role.VISITANT)

    @override_settings(AXES_ENABLED=False)  # client.login() no pasa request a AxesBackend
    def test_login_with_email(self):
        User.objects.create_user(
            email='login@test.com',
            password='Secreta123!',
            name='Login',
            phone='3009998877',
            position='Cargo',
        )
        client = Client()
        logged = client.login(email='login@test.com', password='Secreta123!')
        self.assertTrue(logged)

    def test_profile_muestra_estado_de_matricula(self):

        user = User.objects.create_user(
            email='cuenta@test.com',
            password='Secreta123!',
            name='Cuenta',
            phone='3000001111',
            position='Jefe',
        )
        course = Course.objects.create(slug='suma-claridad', titulo_es='Suma Claridad')
        enrollment = Enrollment.objects.create(user=user, course=course)
        enrollment.activate()
        client = Client()
        client.force_login(User.objects.get(email='cuenta@test.com'))
        response = client.get(reverse('accounts:profile'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Vigente')
        self.assertContains(response, 'data-label="Curso">Suma Claridad</td>')

    def test_usuario_sin_registro_nuevo_queda_sin_ambito_ni_version(self):
        """SPEC 05b · paso 1: los usuarios anteriores quedan con '' y None."""
        user = User.objects.create_user(
            email='antiguo@test.com',
            password='Secreta123!',
            name='Antiguo',
            phone='3000002222',
            position='Jefe',
        )
        user.refresh_from_db()
        self.assertEqual(user.consent_scope, '')
        self.assertIsNone(user.consent_version)


class SoloEspanolUITests(TestCase):
    """SPEC 02 · D5: la interfaz del alumno no muestra el inglés."""

    def test_registro_no_muestra_selector_de_idioma(self):
        response = Client().get(reverse('accounts:register'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'prefer_language')
        self.assertNotContains(response, 'English')

    def test_registro_ignora_idioma_enviado_y_guarda_espanol(self):
        payload = {
            'email': 'es@test.com',
            'name': 'Usuario',
            'phone_prefix': '+57',
            'phone_number': '3001112233',
            'position': 'Analista',
            'prefer_language': 'en',  # campo ya no existe en el form: se ignora
            'password1': 'Secreta123!',
            'password2': 'Secreta123!',
            'accepted_consent': True,
        }
        response = Client().post(reverse('accounts:register'), payload)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(User.objects.get(email='es@test.com').prefer_language, 'es')

    def test_perfil_no_muestra_idioma(self):
        User.objects.create_user(
            email='perfil@test.com',
            password='Secreta123!',
            name='Perfil',
            phone='3001112233',
            position='Analista',
        )
        client = Client()
        client.force_login(User.objects.get(email='perfil@test.com'))
        response = client.get(reverse('accounts:profile'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Idioma')
        self.assertNotContains(response, 'English')


class MaquetaStaticAssetsTests(TestCase):
    """SPEC 06 · paso 1: CSS y fuentes de la maqueta disponibles como estáticos."""

    FONT_FILES = [
        'bodoni-moda-normal-latin.woff2',
        'bodoni-moda-normal-latin-ext.woff2',
        'bodoni-moda-italic-latin.woff2',
        'bodoni-moda-italic-latin-ext.woff2',
        'poppins-400-latin.woff2',
        'poppins-400-latin-ext.woff2',
        'poppins-600-latin.woff2',
        'poppins-600-latin-ext.woff2',
    ]

    def test_css_de_la_maqueta_y_fuentes_se_encuentran(self):
        from django.contrib.staticfiles import finders
        for path in ['css/styles.css', 'css/fonts.css'] + [f'fonts/{f}' for f in self.FONT_FILES]:
            with self.subTest(path=path):
                self.assertIsNotNone(finders.find(path))

    def test_fonts_css_solo_referencia_archivos_locales(self):
        import re
        from django.contrib.staticfiles import finders
        css = open(finders.find('css/fonts.css'), encoding='utf-8').read()
        urls = re.findall(r'url\(([^)]+)\)', css)
        self.assertTrue(urls)
        for url in urls:
            with self.subTest(url=url):
                self.assertTrue(url.startswith('../fonts/'))
                self.assertIsNotNone(finders.find(url.replace('../', '')))


class SiteChromeTests(TestCase):
    """SPEC 06 · paso 2: cabecera, menú y pie de la maqueta."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='chrome@test.com',
            password='Secreta123!',
            name='Ana María Torres',
            phone='3001112233',
            position='Jefa',
        )
        self.course = Course.objects.create(slug='curso-chrome', titulo_es='Curso')

    def test_anonimo_ve_entrar_y_crear_cuenta(self):
        response = Client().get(reverse('accounts:login'))
        self.assertContains(response, 'Suma Claridad')
        self.assertContains(response, 'Crear cuenta')
        self.assertContains(response, f'href="{reverse("accounts:login")}"')
        self.assertNotContains(response, 'Hola,')

    def test_con_sesion_saluda_con_el_primer_nombre(self):
        client = Client()
        client.force_login(User.objects.get(email='chrome@test.com'))
        response = client.get(reverse('accounts:profile'))
        self.assertContains(response, 'Hola, Ana')
        self.assertContains(response, f'action="{reverse("accounts:logout")}" method="post"')

    def test_enlace_curso_sin_matricula_va_al_perfil(self):
        client = Client()
        client.force_login(User.objects.get(email='chrome@test.com'))
        response = client.get(reverse('accounts:profile'))
        self.assertEqual(response.context['nav_course_url'], reverse('accounts:profile') + '#matricula')

    def test_enlace_curso_con_matricula_vigente_va_al_curso(self):
        Enrollment.objects.create(user=self.user, course=self.course).activate()
        client = Client()
        client.force_login(User.objects.get(email='chrome@test.com'))
        response = client.get(reverse('accounts:profile'))
        self.assertEqual(response.context['nav_course_url'], reverse('curso:home'))

    def test_title_y_pie_de_la_maqueta(self):
        response = Client().get(reverse('accounts:login'))
        self.assertRegex(response.content.decode(), r'<title>[^<]*· Suma Claridad</title>')
        self.assertContains(response, '© 2026 Suma Claridad')

    def test_sin_google_fonts(self):
        # Los enlaces legales y el selector de ámbito del pie llegan con la SPEC 05b (apps/pages/tests.py).
        client = Client()
        for url in [reverse('accounts:login'), reverse('accounts:register')]:
            with self.subTest(url=url):
                html = client.get(url).content.decode()
                self.assertNotIn('fonts.googleapis.com', html)
                self.assertNotIn('fonts.gstatic.com', html)

    def test_mis_cursos_carga_solo_la_maqueta(self):
        # SPEC 06b: la pantalla 07 ya no carga el app.css provisional.
        Enrollment.objects.create(user=self.user, course=self.course).activate()
        client = Client()
        client.force_login(User.objects.get(email='chrome@test.com'))
        response = client.get(reverse('curso:home'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'css/app.css')
        self.assertContains(response, 'css/styles.css')


class RegisterMaquetaTests(TestCase):
    """SPEC 06 · paso 3: registro con el marcado de la maqueta."""

    def _payload(self, **overrides):
        data = {
            'name': 'Ana María Torres',
            'email': 'ana@empresa.com',
            'phone_prefix': '+57',
            'phone_number': '300 123 4567',
            'position': 'Jefa de operaciones',
            'company': '',
            'profession': '',
            'password1': 'Claridad2026!',
            'password2': 'Claridad2026!',
            'accepted_consent': True,
        }
        data.update(overrides)
        return data

    def _register(self, **overrides):
        return Client().post(reverse('accounts:register'), self._payload(**overrides))

    def test_compone_indicativo_y_numero(self):
        self._register()
        self.assertEqual(User.objects.get(email='ana@empresa.com').phone, '+57 300 123 4567')

    def test_puerto_rico_guarda_mas_uno(self):
        self._register(phone_prefix='+1-pr', phone_number='787 555 0101')
        self.assertEqual(User.objects.get(email='ana@empresa.com').phone, '+1 787 555 0101')

    def test_otro_pais_guarda_el_numero_tal_cual(self):
        self._register(phone_prefix='otro', phone_number='+44 7700 900123')
        self.assertEqual(User.objects.get(email='ana@empresa.com').phone, '+44 7700 900123')

    def test_sin_indicativo_marca_error_en_el_campo(self):
        response = self._register(phone_prefix='')
        self.assertEqual(response.status_code, 200)
        self.assertIn('phone_prefix', response.context['form'].errors)
        self.assertContains(response, 'id="id_phone_prefix_error"')
        self.assertFalse(User.objects.filter(email='ana@empresa.com').exists())

    def test_email_repetido_muestra_field_error(self):
        self._register()
        response = self._register()
        self.assertContains(response, 'field--error')
        self.assertContains(response, 'Este email ya tiene una cuenta')
        self.assertContains(response, 'aria-invalid="true"')

    def test_dos_errores_muestran_el_resumen(self):
        response = self._register(email='', accepted_consent='')
        html = response.content.decode()
        self.assertIn('Revisa 2 campos antes de continuar', html)
        self.assertIn('href="#id_email"', html)

    def test_un_error_no_muestra_el_resumen(self):
        response = self._register(accepted_consent='')
        self.assertContains(response, 'data-error-summary tabindex="-1" role="alert" hidden')

    def test_exito_lleva_al_perfil_con_mensaje(self):
        client = Client()
        response = client.post(reverse('accounts:register'), self._payload(), follow=True)
        self.assertEqual(response.resolver_match.url_name, 'profile')
        self.assertContains(response, 'Cuenta creada correctamente.')
        self.assertContains(response, 'sysmsg--success')

    def test_estructura_de_la_maqueta_sin_idioma(self):
        response = Client().get(reverse('accounts:register'))
        for fragment in ['page-hero on-dark', 'site-header--dark', 'class="phone"',
                         'note note--box', 'data-validate']:
            with self.subTest(fragment=fragment):
                self.assertContains(response, fragment)
        self.assertNotContains(response, 'Idioma preferido')
        self.assertNotContains(response, 'English')


class BienvenidaTests(TestCase):
    """SPEC 13 · paso 5: correo de bienvenida al registrarse."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.addCleanup(cache.clear)

    def _registrar(self, **overrides):
        return self.client.post(reverse('accounts:register'), {
            'name': 'Ana & Luis',
            'email': 'nueva@empresa.com',
            'phone_prefix': '+57',
            'phone_number': '300 123 4567',
            'position': 'Analista',
            'company': '',
            'profession': '',
            'password1': 'Claridad2026!',
            'password2': 'Claridad2026!',
            'accepted_consent': True,
            **overrides,
        })

    def _nada_enviado(self):
        from django.core import mail
        from apps.notifications.models import SentEmail
        self.assertEqual(mail.outbox, [])
        self.assertFalse(SentEmail.objects.exists())

    @override_settings(SITE_URL='https://cursos.ejemplo.com')
    def test_registrarse_envia_la_bienvenida(self):
        from django.core import mail
        from apps.notifications.models import SentEmail

        self._registrar()

        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        enlace = 'https://cursos.ejemplo.com' + reverse('accounts:profile')
        self.assertEqual(correo.to, ['nueva@empresa.com'])
        self.assertEqual(correo.subject, 'Te damos la bienvenida a Suma Claridad')
        self.assertIn('Hola, Ana & Luis:', correo.body)
        self.assertIn(enlace, correo.body)
        html, tipo_mime = correo.alternatives[0]
        self.assertEqual(tipo_mime, 'text/html')
        self.assertIn('Hola, Ana &amp; Luis:', html)
        self.assertRegex(html, rf'<a href="{enlace}"[^>]*>Ir a Mi cuenta</a>')

        registro = SentEmail.objects.get()
        self.assertEqual(registro.tipo, SentEmail.Tipo.BIENVENIDA)
        self.assertEqual(registro.destinatario, 'nueva@empresa.com')
        self.assertTrue(registro.exito)

    def test_si_falla_el_envio_la_cuenta_se_crea_y_entra(self):
        from unittest.mock import patch
        from apps.notifications.models import SentEmail

        with patch('django.core.mail.backends.locmem.EmailBackend.send_messages',
                   side_effect=ConnectionError('SMTP caído')), \
                self.assertLogs('apps.notifications.services', level='ERROR'):
            response = self._registrar()

        self.assertRedirects(response, reverse('accounts:profile'))
        user = User.objects.get(email='nueva@empresa.com')
        self.assertEqual(self.client.session['_auth_user_id'], str(user.pk))
        registro = SentEmail.objects.get()
        self.assertEqual(registro.tipo, SentEmail.Tipo.BIENVENIDA)
        self.assertFalse(registro.exito)
        self.assertEqual(registro.error, 'SMTP caído')

    def test_un_formulario_invalido_no_envia_nada(self):
        self.assertEqual(self._registrar(accepted_consent='').status_code, 200)
        self._nada_enviado()

    def test_el_limite_por_ip_no_envia_nada(self):
        from unittest.mock import patch
        with patch('apps.accounts.views.limites.alcanzado', return_value=True):
            self.assertEqual(self._registrar().status_code, 200)
        self.assertFalse(User.objects.filter(email='nueva@empresa.com').exists())
        self._nada_enviado()


class RegistroConSesionTests(TestCase):
    """SPEC 10 · paso 1: el registro con la sesión iniciada lleva a Mi cuenta."""

    PAYLOAD = {
        'name': 'Otra Persona',
        'email': 'otra@empresa.com',
        'phone_prefix': '+57',
        'phone_number': '300 123 4567',
        'position': 'Analista',
        'company': '',
        'profession': '',
        'password1': 'Claridad2026!',
        'password2': 'Claridad2026!',
        'accepted_consent': True,
    }

    def setUp(self):
        self.user = User.objects.create_user(
            email='con-sesion@test.com',
            password='Secreta123!',
            name='Con Sesión',
            phone='3001112233',
            position='Jefa',
        )

    def test_get_con_sesion_redirige_a_mi_cuenta(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('accounts:register'))
        self.assertRedirects(response, reverse('accounts:profile'))

    def test_post_con_sesion_redirige_y_no_crea_nada(self):
        self.client.force_login(self.user)
        total = User.objects.count()
        response = self.client.post(reverse('accounts:register'), self.PAYLOAD)
        self.assertRedirects(response, reverse('accounts:profile'))
        self.assertEqual(User.objects.count(), total)
        self.assertFalse(User.objects.filter(email='otra@empresa.com').exists())

    def test_sin_sesion_el_registro_funciona(self):
        response = self.client.get(reverse('accounts:register'))
        self.assertEqual(response.status_code, 200)
        response = self.client.post(reverse('accounts:register'), self.PAYLOAD)
        self.assertRedirects(response, reverse('accounts:profile'), fetch_redirect_response=False)
        self.assertTrue(User.objects.filter(email='otra@empresa.com').exists())

    def test_recuperar_contrasena_con_sesion_responde_200(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('accounts:password_reset'))
        self.assertEqual(response.status_code, 200)


class LoginMaquetaTests(TestCase):
    """SPEC 06 · paso 4: ingreso con el marcado de la maqueta."""

    def setUp(self):
        User.objects.create_user(
            email='entrar@test.com',
            password='Secreta123!',
            name='Entrar',
            phone='3001112233',
            position='Jefa',
        )

    def test_contrasena_erronea_muestra_el_aviso(self):
        response = Client().post(reverse('accounts:login'), {
            'username': 'entrar@test.com',
            'password': 'incorrecta',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No pudimos iniciar sesión')
        self.assertContains(response, 'El email o la contraseña no son correctos.')

    def test_credenciales_correctas_entran(self):
        response = Client().post(reverse('accounts:login'), {
            'username': 'entrar@test.com',
            'password': 'Secreta123!',
        })
        self.assertRedirects(response, reverse('accounts:profile'), fetch_redirect_response=False)

    def test_respeta_next(self):
        response = Client().post(reverse('accounts:login') + '?next=/curso/', {
            'username': 'entrar@test.com',
            'password': 'Secreta123!',
            'next': '/curso/',
        })
        self.assertRedirects(response, '/curso/', fetch_redirect_response=False)

    def test_estructura_de_la_maqueta(self):
        response = Client().get(reverse('accounts:login'))
        self.assertNotContains(response, 'No pudimos iniciar sesión')
        for fragment in ['page-hero on-dark', 'site-header--dark', 'autocomplete="current-password"',
                         'data-toggle-password', 'Olvidé mi contraseña', 'auth__foot']:
            with self.subTest(fragment=fragment):
                self.assertContains(response, fragment)
        self.assertContains(response, 'aria-current="page">Entrar</a>')


class FuerzaBrutaLoginTests(TestCase):
    """SPEC 10 · paso 2: django-axes bloquea correo + IP tras 5 fallos."""

    PASSWORD = 'Secreta123!'

    def setUp(self):
        self.user = User.objects.create_user(
            email='bruta@test.com',
            password=self.PASSWORD,
            name='Bruta',
            phone='3001112233',
            position='Jefa',
        )

    def _login(self, client, email='bruta@test.com', password='incorrecta', ip='10.0.0.1', url=None):
        return client.post(url or reverse('accounts:login'), {
            'username': email,
            'password': password,
        }, REMOTE_ADDR=ip)

    def _fallar(self, veces, **kwargs):
        for _ in range(veces):
            self._login(Client(), **kwargs)

    @staticmethod
    def _con_sesion(client):
        return '_auth_user_id' in client.session

    def test_cinco_fallos_bloquean_incluso_con_la_contrasena_correcta(self):
        self._fallar(5)
        client = Client()
        response = self._login(client, password=self.PASSWORD)
        self.assertEqual(response.status_code, 429)
        self.assertFalse(self._con_sesion(client))

    def test_cuatro_fallos_aun_no_bloquean(self):
        self._fallar(4)
        client = Client()
        response = self._login(client, password=self.PASSWORD)
        self.assertRedirects(response, reverse('accounts:profile'), fetch_redirect_response=False)
        self.assertTrue(self._con_sesion(client))

    def test_el_mismo_correo_desde_otra_ip_entra(self):
        self._fallar(5, ip='10.0.0.1')
        client = Client()
        response = self._login(client, password=self.PASSWORD, ip='10.0.0.2')
        self.assertRedirects(response, reverse('accounts:profile'), fetch_redirect_response=False)
        self.assertTrue(self._con_sesion(client))

    def test_un_correo_inexistente_se_bloquea_igual(self):
        self._fallar(5, email='nadie@test.com')
        response = self._login(Client(), email='nadie@test.com')
        self.assertEqual(response.status_code, 429)

    def test_un_acceso_correcto_pone_el_contador_a_cero(self):
        from axes.models import AccessAttempt
        self._fallar(4)
        self._login(Client(), password=self.PASSWORD)
        self.assertFalse(AccessAttempt.objects.filter(username='bruta@test.com').exists())
        self._fallar(4)
        client = Client()
        response = self._login(client, password=self.PASSWORD)
        self.assertRedirects(response, reverse('accounts:profile'), fetch_redirect_response=False)

    def test_el_login_del_admin_se_bloquea_con_las_mismas_reglas(self):
        User.objects.create_superuser(
            email='jefe@test.com',
            password=self.PASSWORD,
            name='Jefe',
            phone='3000000001',
            position='Admin',
        )
        admin_login = reverse('admin:login')
        self._fallar(5, email='jefe@test.com', url=admin_login)
        client = Client()
        response = self._login(client, email='jefe@test.com', password=self.PASSWORD, url=admin_login)
        self.assertEqual(response.status_code, 429)
        self.assertFalse(self._con_sesion(client))

    def test_no_se_guarda_el_inicio_de_sesion_correcto(self):
        from axes.models import AccessLog
        client = Client()
        self._login(client, password=self.PASSWORD)
        self.assertTrue(self._con_sesion(client))
        self.assertFalse(AccessLog.objects.exists())


class PantallaBloqueoTests(TestCase):
    """SPEC 10 · paso 3: el bloqueado ve la pantalla 03 (o el login del admin) con el motivo."""

    TEXTO = ('Demasiados intentos fallidos. Vuelve a intentarlo en 30 minutos o '
             '<a href="{}">recupera tu contraseña</a>.')

    def _bloquear(self, email, url=None):
        url = url or reverse('accounts:login')
        response = None
        for _ in range(6):
            response = Client().post(url, {'username': email, 'password': 'incorrecta'},
                                     REMOTE_ADDR='10.0.0.1')
        return response

    def _texto(self):
        return self.TEXTO.format(reverse('accounts:password_reset'))

    def test_el_bloqueado_ve_la_pantalla_03_con_el_aviso(self):
        User.objects.create_user(email='bloq@test.com', password='Secreta123!', name='B',
                                 phone='3001112233', position='Jefa')
        response = self._bloquear('bloq@test.com')
        self.assertEqual(response.status_code, 429)
        self.assertTemplateUsed(response, 'accounts/login.html')
        self.assertContains(response, 'sysmsg sysmsg--error', status_code=429)
        self.assertContains(response, self._texto(), html=True, status_code=429)
        # Formulario vacío y sin el aviso de credenciales incorrectas.
        self.assertNotContains(response, 'value="bloq@test.com"', status_code=429)
        self.assertNotContains(response, 'No pudimos iniciar sesión', status_code=429)

    def test_el_mensaje_es_el_mismo_con_un_correo_inexistente(self):
        response = self._bloquear('nadie@test.com')
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, self._texto(), html=True, status_code=429)

    def test_el_login_del_admin_muestra_el_motivo(self):
        User.objects.create_superuser(email='jefe@test.com', password='Secreta123!', name='Jefe',
                                      phone='3000000001', position='Admin')
        response = self._bloquear('jefe@test.com', url=reverse('admin:login'))
        self.assertEqual(response.status_code, 429)
        self.assertTemplateUsed(response, 'admin/login.html')
        self.assertContains(response, 'errornote', status_code=429)
        self.assertContains(response, 'Demasiados intentos fallidos.', status_code=429)
        self.assertContains(response, 'href="{}"'.format(reverse('accounts:password_reset')),
                            status_code=429)

    def test_sin_bloqueo_no_hay_aviso(self):
        response = Client().get(reverse('accounts:login'))
        self.assertNotContains(response, 'Demasiados intentos fallidos')


class DesbloqueoTests(TestCase):
    """SPEC 10 · paso 4: desbloqueo al recuperar la contraseña, desde el admin y por tiempo."""

    def setUp(self):
        self.user = User.objects.create_user(email='desb@test.com', password='Secreta123!', name='D',
                                             phone='3001112233', position='Jefa')

    def _login(self, password, ip='10.0.0.1'):
        client = Client()
        response = client.post(reverse('accounts:login'), {'username': 'desb@test.com', 'password': password},
                               REMOTE_ADDR=ip)
        return client, response

    def _bloquear(self):
        for _ in range(5):
            self._login('incorrecta')
        _, response = self._login('Secreta123!')
        self.assertEqual(response.status_code, 429)

    def _entra(self, password='Secreta123!'):
        client, response = self._login(password)
        self.assertRedirects(response, reverse('accounts:profile'), fetch_redirect_response=False)
        self.assertIn('_auth_user_id', client.session)

    def test_recuperar_la_contrasena_desbloquea_el_correo(self):
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode
        self._bloquear()
        client = Client(REMOTE_ADDR='10.0.0.99')
        confirm_url = reverse('accounts:password_reset_confirm', kwargs={
            'uidb64': urlsafe_base64_encode(force_bytes(self.user.pk)),
            'token': default_token_generator.make_token(self.user),
        })
        response = client.get(confirm_url, follow=True)
        client.post(response.redirect_chain[-1][0], {
            'new_password1': 'NuevaClave2026!',
            'new_password2': 'NuevaClave2026!',
        })
        from axes.models import AccessAttempt
        self.assertFalse(AccessAttempt.objects.filter(username='desb@test.com').exists())
        self._entra('NuevaClave2026!')

    def test_borrar_el_intento_en_el_admin_desbloquea(self):
        from axes.models import AccessAttempt
        self._bloquear()
        admin_user = User.objects.create_superuser(email='admin@test.com', password='Secreta123!', name='A',
                                                   phone='3000000001', position='Admin')
        admin_client = Client()
        admin_client.force_login(admin_user)
        attempt = AccessAttempt.objects.get(username='desb@test.com')
        response = admin_client.post(
            reverse('admin:axes_accessattempt_delete', args=[attempt.pk]), {'post': 'yes'})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(AccessAttempt.objects.filter(pk=attempt.pk).exists())
        self._entra()

    def test_pasados_30_minutos_se_vuelve_a_entrar(self):
        from datetime import timedelta
        from axes.models import AccessAttempt
        self._bloquear()
        AccessAttempt.objects.update(attempt_time=timezone.now() - timedelta(minutes=31))
        self._entra()

    def test_a_los_29_minutos_sigue_bloqueado(self):
        from datetime import timedelta
        from axes.models import AccessAttempt
        self._bloquear()
        AccessAttempt.objects.update(attempt_time=timezone.now() - timedelta(minutes=29))
        _, response = self._login('Secreta123!')
        self.assertEqual(response.status_code, 429)


class LimpiarIntentosAccesoTests(TestCase):
    """SPEC 10 · paso 4: el comando borra los intentos de más de 30 días."""

    def _intento(self, username, dias):
        from datetime import timedelta
        from axes.models import AccessAttempt, AccessFailureLog
        datos = dict(username=username, ip_address='10.0.0.1', user_agent='', http_accept='',
                     path_info='/accounts/login/')
        attempt = AccessAttempt.objects.create(get_data='', post_data='', failures_since_start=1, **datos)
        log = AccessFailureLog.objects.create(**datos)
        cuando = timezone.now() - timedelta(days=dias)
        AccessAttempt.objects.filter(pk=attempt.pk).update(attempt_time=cuando)
        AccessFailureLog.objects.filter(pk=log.pk).update(attempt_time=cuando)

    def setUp(self):
        self._intento('viejo@test.com', 31)
        self._intento('reciente@test.com', 29)

    def _ejecutar(self, *args):
        from io import StringIO
        from django.core.management import call_command
        out = StringIO()
        call_command('limpiar_intentos_acceso', *args, stdout=out)
        return out.getvalue()

    def test_borra_los_de_mas_de_30_dias_y_conserva_los_recientes(self):
        from axes.models import AccessAttempt, AccessFailureLog
        salida = self._ejecutar()
        self.assertIn('Borrados 1 intento(s) y 1 registro(s) de fallos', salida)
        for modelo in (AccessAttempt, AccessFailureLog):
            with self.subTest(modelo=modelo.__name__):
                self.assertEqual(list(modelo.objects.values_list('username', flat=True)), ['reciente@test.com'])

    def test_dry_run_no_borra_nada(self):
        from axes.models import AccessAttempt, AccessFailureLog
        salida = self._ejecutar('--dry-run')
        self.assertIn('Simulación: se borrarían 1 intento(s) y 1 registro(s) de fallos', salida)
        self.assertEqual(AccessAttempt.objects.count(), 2)
        self.assertEqual(AccessFailureLog.objects.count(), 2)


class LimiteRecuperarContrasenaTests(TestCase):
    """SPEC 10 · paso 5: 3 correos por hora por dirección y 10 por hora por IP."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user(email='limite@test.com', password='Secreta123!', name='L',
                                             phone='3001112233', position='Jefa')

    def _pedir(self, email, ip='10.0.0.1'):
        return Client().post(reverse('accounts:password_reset'), {'email': email}, REMOTE_ADDR=ip)

    def _correos(self):
        from django.core import mail
        return len(mail.outbox)

    def test_el_cuarto_envio_al_mismo_correo_no_manda_correo(self):
        for _ in range(3):
            self._pedir('limite@test.com')
        self.assertEqual(self._correos(), 3)
        with self.assertLogs('apps.accounts.views', level='WARNING') as logs:
            response = self._pedir('limite@test.com')
        self.assertRedirects(response, reverse('accounts:password_reset_done'), fetch_redirect_response=False)
        self.assertEqual(self._correos(), 3)
        # El log no lleva el correo completo.
        self.assertNotIn('limite@test.com', '\n'.join(logs.output))
        self.assertIn('l***@test.com', '\n'.join(logs.output))

    def test_el_limite_por_correo_se_cuenta_por_ip_distinta(self):
        for i in range(3):
            self._pedir('limite@test.com', ip=f'10.0.1.{i}')
        self._pedir('limite@test.com', ip='10.0.1.99')
        self.assertEqual(self._correos(), 3)

    def test_el_undecimo_desde_la_misma_ip_tampoco(self):
        for i in range(11):
            User.objects.create_user(email=f'ip{i}@test.com', password='Secreta123!', name='I',
                                     phone='3001112233', position='Jefa')
        for i in range(10):
            self._pedir(f'ip{i}@test.com')
        self.assertEqual(self._correos(), 10)
        response = self._pedir('ip10@test.com')
        self.assertRedirects(response, reverse('accounts:password_reset_done'), fetch_redirect_response=False)
        self.assertEqual(self._correos(), 10)
        # Desde otra IP, ese correo sí recibe el suyo.
        self._pedir('ip10@test.com', ip='10.0.0.2')
        self.assertEqual(self._correos(), 11)

    def test_el_limite_por_correo_no_distingue_mayusculas(self):
        for email in ['limite@test.com', 'Limite@Test.com', 'LIMITE@TEST.COM']:
            self._pedir(email)
        self.assertEqual(self._correos(), 3)
        self._pedir('LiMiTe@test.com')
        self.assertEqual(self._correos(), 3)

    def test_la_respuesta_es_identica_con_un_correo_inexistente(self):
        for _ in range(3):
            self._pedir('limite@test.com')
        limitada = self._pedir('limite@test.com')
        inexistente = self._pedir('nadie@test.com', ip='10.0.0.7')
        self.assertEqual(limitada.status_code, inexistente.status_code)
        self.assertEqual(limitada['Location'], inexistente['Location'])

    def test_pasada_la_hora_se_vuelve_a_enviar(self):
        from django.core.cache import cache
        for _ in range(4):
            self._pedir('limite@test.com')
        self.assertEqual(self._correos(), 3)
        cache.clear()
        self._pedir('limite@test.com')
        self.assertEqual(self._correos(), 4)

    def test_los_contadores_viven_en_la_caché_de_postgresql(self):
        from django.conf import settings
        from django.db import connection
        self.assertEqual(settings.CACHES['default']['BACKEND'],
                         'django.core.cache.backends.db.DatabaseCache')
        self._pedir('limite@test.com')
        with connection.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) FROM cache_django')
            self.assertGreater(cursor.fetchone()[0], 0)


class LimitesUnitTests(TestCase):
    """SPEC 10 · paso 5: el contador de `limites.superado` respeta el máximo y la ventana."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.addCleanup(cache.clear)

    def test_supera_al_pasar_del_maximo(self):
        from apps.accounts import limites
        resultados = [limites.superado('limites:test', 3, 3600) for _ in range(4)]
        self.assertEqual(resultados, [False, False, False, True])

    def test_la_ventana_caduca(self):
        from unittest.mock import patch
        from apps.accounts import limites
        with patch('apps.accounts.limites.time.time', return_value=1000.0):
            for _ in range(3):
                limites.superado('limites:ventana', 3, 3600)
        with patch('apps.accounts.limites.time.time', return_value=1000.0 + 3601):
            self.assertFalse(limites.superado('limites:ventana', 3, 3600))


class LimiteRegistroTests(TestCase):
    """SPEC 10 · paso 6: 5 cuentas creadas por hora por IP."""

    ERROR = 'Demasiados registros desde tu conexión. Inténtalo más tarde.'

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.addCleanup(cache.clear)

    def _registrar(self, n, ip='10.0.0.1', **overrides):
        data = {
            'name': 'Persona Registro',
            'email': f'reg{n}@empresa.com',
            'phone_prefix': '+57',
            'phone_number': '300 123 4567',
            'position': 'Analista',
            'company': '',
            'profession': '',
            'password1': 'Claridad2026!',
            'password2': 'Claridad2026!',
            'accepted_consent': True,
        }
        data.update(overrides)
        return Client().post(reverse('accounts:register'), data, REMOTE_ADDR=ip)

    def test_la_sexta_cuenta_desde_la_misma_ip_no_se_crea(self):
        for n in range(5):
            self.assertEqual(self._registrar(n).status_code, 302)
        response = self._registrar(5)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.ERROR)
        self.assertFalse(User.objects.filter(email='reg5@empresa.com').exists())

    def test_desde_otra_ip_si_se_crea(self):
        for n in range(5):
            self._registrar(n)
        response = self._registrar(5, ip='10.0.0.2')
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(email='reg5@empresa.com').exists())

    def test_un_registro_con_errores_no_suma(self):
        for n in range(10):
            response = self._registrar(f'mal{n}', accepted_consent='')
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, self.ERROR)
        for n in range(5):
            self.assertEqual(self._registrar(n).status_code, 302)
        self.assertContains(self._registrar(5), self.ERROR)


class HistorialConsentimientosTests(TestCase):
    """SPEC 10 · paso 7: cada aceptación queda en `ConsentimientoAceptado`."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.addCleanup(cache.clear)

    def _publicar(self, ambito, vigente_desde):
        legal = LegalDocument.objects.get(documento='consentimiento', ambito=ambito)
        LegalSection.objects.create(documento=legal, orden=1, titulo_es='Datos', cuerpo_es='Texto.')
        legal.publicado = True
        legal.vigente_desde = vigente_desde
        legal.save()

    def _registrar(self):
        self.client.cookies['ambito_legal'] = 'espana'
        response = self.client.post(reverse('accounts:register'), {
            'name': 'Ana María Torres',
            'email': 'ana@empresa.com',
            'phone_prefix': '+34',
            'phone_number': '600 123 456',
            'position': 'Jefa de operaciones',
            'company': '',
            'profession': '',
            'password1': 'Claridad2026!',
            'password2': 'Claridad2026!',
            'accepted_consent': True,
        })
        self.assertEqual(response.status_code, 302)
        return User.objects.get(email='ana@empresa.com')

    def test_el_registro_crea_su_historial_con_ambito_y_version(self):
        from apps.accounts.models import ConsentimientoAceptado
        self._publicar('espana', date(2026, 6, 1))
        user = self._registrar()
        registro = ConsentimientoAceptado.objects.get(user=user)
        self.assertEqual(registro.origen, ConsentimientoAceptado.Origen.REGISTRO)
        self.assertEqual(registro.ambito, 'espana')
        self.assertEqual(registro.version, date(2026, 6, 1))
        self.assertEqual(registro.aceptado_en, user.consent_date)

    def test_con_el_texto_sin_publicar_la_version_queda_nula(self):
        from apps.accounts.models import ConsentimientoAceptado
        user = self._registrar()
        registro = ConsentimientoAceptado.objects.get(user=user)
        self.assertEqual(registro.ambito, 'espana')
        self.assertIsNone(registro.version)

    def test_la_migracion_de_datos_crea_uno_por_usuario_con_consentimiento(self):
        import importlib
        from django.apps import apps as django_apps
        from apps.accounts.models import ConsentimientoAceptado
        migracion = importlib.import_module(
            'apps.accounts.migrations.0007_historial_consentimientos_existentes')
        con = User.objects.create_user(email='con@test.com', password='x', name='C', phone='1', position='p')
        con.accepted_consent = True
        con.consent_date = timezone.now()
        con.consent_scope = 'latam'
        con.consent_version = date(2026, 1, 15)
        con.save()
        eliminado = User.objects.create_user(email='elim@test.com', password='x', name='E', phone='1',
                                             position='p')
        eliminado.accepted_consent = True
        eliminado.consent_date = timezone.now()
        eliminado.save()
        eliminado.delete()
        User.objects.create_user(email='sin@test.com', password='x', name='S', phone='1', position='p')
        sin_fecha = User.objects.create_user(email='sinfecha@test.com', password='x', name='F', phone='1',
                                             position='p')
        sin_fecha.accepted_consent = True
        sin_fecha.save()

        migracion.crear_historial(django_apps, None)

        registros = ConsentimientoAceptado.objects.all()
        self.assertEqual(sorted(r.user.email for r in registros), ['con@test.com', 'elim@test.com'])
        registro = registros.get(user=con)
        self.assertEqual(registro.origen, ConsentimientoAceptado.Origen.MIGRACION)
        self.assertEqual(registro.get_origen_display(), 'Anterior a la SPEC 10')
        self.assertEqual((registro.ambito, registro.version, registro.aceptado_en),
                         ('latam', date(2026, 1, 15), con.consent_date))

    def test_el_admin_no_permite_anadir_cambiar_ni_eliminar(self):
        from apps.accounts.models import ConsentimientoAceptado
        user = self._registrar()
        registro = ConsentimientoAceptado.objects.get(user=user)
        admin_user = User.objects.create_superuser(email='admin@test.com', password='x', name='A',
                                                   phone='1', position='Admin')
        client = Client()
        client.force_login(admin_user)

        listado = client.get(reverse('admin:accounts_consentimientoaceptado_changelist'))
        self.assertContains(listado, 'ana@empresa.com')
        ficha = reverse('admin:accounts_consentimientoaceptado_change', args=[registro.pk])
        self.assertEqual(client.get(ficha).status_code, 200)

        self.assertEqual(client.get(reverse('admin:accounts_consentimientoaceptado_add')).status_code, 403)
        client.post(ficha, {'ambito': 'latam', 'origen': 'migracion'})
        registro.refresh_from_db()
        self.assertEqual((registro.ambito, registro.origen), ('espana', 'registro'))
        borrar = reverse('admin:accounts_consentimientoaceptado_delete', args=[registro.pk])
        self.assertEqual(client.post(borrar, {'post': 'yes'}).status_code, 403)
        self.assertTrue(ConsentimientoAceptado.objects.filter(pk=registro.pk).exists())

    def test_la_ficha_del_usuario_muestra_el_historial(self):
        user = self._registrar()
        admin_user = User.objects.create_superuser(email='admin@test.com', password='x', name='A',
                                                   phone='1', position='Admin')
        client = Client()
        client.force_login(admin_user)
        response = client.get(reverse('admin:accounts_user_change', args=[user.pk]))
        self.assertContains(response, 'Historial de consentimientos')
        self.assertContains(response, 'Registro')


class PasswordResetMaquetaTests(TestCase):
    """SPEC 06 · paso 5: recuperar contraseña en 4 pasos."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='reset@test.com',
            password='Antigua123!',
            name='Reset',
            phone='3001112233',
            position='Jefa',
        )

    def _confirm_url(self, token=None):
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode
        return reverse('accounts:password_reset_confirm', kwargs={
            'uidb64': urlsafe_base64_encode(force_bytes(self.user.pk)),
            'token': token or default_token_generator.make_token(self.user),
        })

    def test_flujo_completo_muestra_los_cuatro_pasos(self):
        from django.core import mail
        client = Client()

        response = client.get(reverse('accounts:password_reset'))
        self.assertContains(response, 'Paso 1 de 4')

        response = client.post(reverse('accounts:password_reset'), {'email': 'reset@test.com'}, follow=True)
        self.assertContains(response, 'Paso 2 de 4')
        self.assertEqual(len(mail.outbox), 1)

        response = client.get(self._confirm_url(), follow=True)
        self.assertContains(response, 'Paso 3 de 4')
        self.assertContains(response, 'Guardar contraseña')

        set_password_url = response.redirect_chain[-1][0]
        response = client.post(set_password_url, {
            'new_password1': 'NuevaClave2026!',
            'new_password2': 'NuevaClave2026!',
        }, follow=True)
        self.assertContains(response, 'Paso 4 de 4')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NuevaClave2026!'))

    def _pedir_correo(self):
        from django.core import mail
        response = Client().post(
            reverse('accounts:password_reset'), {'email': 'reset@test.com'}, follow=True)
        self.assertContains(response, 'Paso 2 de 4')
        return mail.outbox[-1] if mail.outbox else None

    def test_correo_con_asunto_html_y_boton(self):
        """SPEC 13: correo con la marca, en texto y HTML, y registrado en SentEmail."""
        import re
        from apps.notifications.models import SentEmail

        correo = self._pedir_correo()

        self.assertEqual(correo.subject, 'Restablece tu contraseña — Suma Claridad')
        self.assertEqual(correo.to, ['reset@test.com'])
        html, tipo_mime = correo.alternatives[0]
        self.assertEqual(tipo_mime, 'text/html')
        boton = re.search(r'<a href="([^"]+)"[^>]*>Crear contraseña nueva</a>', html)
        self.assertIsNotNone(boton)
        self.assertIn(boton.group(1), correo.body)
        self.assertContains(Client().get(boton.group(1), follow=True), 'Paso 3 de 4')

        registro = SentEmail.objects.get()
        self.assertEqual(registro.tipo, SentEmail.Tipo.RESET)
        self.assertEqual(registro.destinatario, 'reset@test.com')
        self.assertEqual(registro.cuerpo, correo.body)
        self.assertTrue(registro.exito)

    def test_el_enlace_del_texto_plano_permite_crear_una_contrasena(self):
        import re
        enlace = re.search(r'^http://testserver/\S+$', self._pedir_correo().body, re.M).group()

        client = Client()
        response = client.get(enlace, follow=True)
        response = client.post(response.redirect_chain[-1][0], {
            'new_password1': 'NuevaClave2026!',
            'new_password2': 'NuevaClave2026!',
        }, follow=True)

        self.assertContains(response, 'Paso 4 de 4')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NuevaClave2026!'))

    def test_si_falla_el_envio_muestra_el_paso_2_y_registra_el_fallo(self):
        """SPEC 13: un error visible revelaría qué correos tienen cuenta."""
        from unittest.mock import patch
        from apps.notifications.models import SentEmail

        with patch('django.core.mail.backends.locmem.EmailBackend.send_messages',
                   side_effect=ConnectionError('SMTP caído')):
            with self.assertLogs('apps.accounts.forms', level='ERROR') as logs:
                self.assertIsNone(self._pedir_correo())

        self.assertNotIn('reset@test.com', logs.output[0])
        registro = SentEmail.objects.get()
        self.assertEqual(registro.tipo, SentEmail.Tipo.RESET)
        self.assertFalse(registro.exito)
        self.assertEqual(registro.error, 'SMTP caído')

    def test_email_inexistente_tambien_muestra_el_paso_2(self):
        response = Client().post(reverse('accounts:password_reset'), {'email': 'nadie@test.com'}, follow=True)
        self.assertContains(response, 'Si hay una cuenta asociada a ese email')

    def test_token_invalido_muestra_aviso_y_pedir_otro_enlace(self):
        response = Client().get(self._confirm_url(token='token-invalido'), follow=True)
        self.assertContains(response, 'Este enlace ya no sirve')
        self.assertContains(response, f'href="{reverse("accounts:password_reset")}"')
        self.assertNotContains(response, 'Guardar contraseña')


class ProfileMaquetaTests(TestCase):
    """SPEC 06 · paso 7: perfil con el marcado de la maqueta."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='perfil@test.com',
            password='Secreta123!',
            name='Ana María Torres',
            phone='+57 300 123 4567',
            position='Jefa de operaciones',
        )
        self.course = Course.objects.create(slug='curso-perfil', titulo_es='Suma Claridad')
        self.client = Client()
        self.client.force_login(User.objects.get(email='perfil@test.com'))

    def _get(self):
        return self.client.get(reverse('accounts:profile'))

    def test_sin_matricula_muestra_sin_acceso_y_estado_vacio(self):
        response = self._get()
        self.assertContains(response, 'Aún no tienes matrícula activa')
        self.assertContains(response, 'Aún no tienes matrículas.')
        self.assertNotContains(response, 'Entrar al curso')

    def test_pendiente_de_activacion(self):
        Enrollment.objects.create(user=self.user, course=self.course)
        response = self._get()
        self.assertContains(response, '<span class="badge badge--sin-acceso">Pendiente de activación</span>', html=True)
        self.assertContains(response, 'Aún no tienes matrícula activa')
        self.assertNotContains(response, 'Entrar al curso')

    def test_vigente_muestra_fecha_y_entrar_al_curso(self):
        enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        enrollment.activate()
        response = self._get()
        self.assertContains(response, 'badge--vigente')
        self.assertContains(response, 'Acceso hasta el')
        self.assertContains(response, reverse('curso:module_list', kwargs={'course_slug': self.course.slug}))
        self.assertContains(response, 'Entrar al curso')

    def test_caducada_muestra_fecha_de_fin(self):
        from datetime import datetime
        from django.utils import timezone
        enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        Enrollment.objects.filter(pk=enrollment.pk).update(
            active_access=True,
            expiration_date=timezone.make_aware(datetime(2026, 9, 10, 12, 0)),
        )
        response = self._get()
        self.assertContains(response, 'Tu acceso terminó el 10 sep 2026')
        self.assertContains(response, 'Sin acceso al curso')
        self.assertNotContains(response, 'Entrar al curso')

    def test_datos_de_la_cuenta(self):
        response = self._get()
        self.assertContains(response, 'Hola, Ana María Torres')
        self.assertContains(response, '+57 300 123 4567')
        self.assertContains(response, 'No indicada')
        self.assertContains(response, f'href="{reverse("accounts:password_reset")}"')

    def test_no_aparece_el_idioma(self):
        response = self._get()
        self.assertNotContains(response, 'Idioma preferido')


class ConsentimientoLegalTests(TestCase):
    """SPEC 05b · paso 6: el registro guarda qué consentimiento se aceptó y la cuenta lo enlaza."""

    PAYLOAD = {
        'name': 'Ana María Torres',
        'email': 'ana@empresa.com',
        'phone_prefix': '+34',
        'phone_number': '600 123 456',
        'position': 'Jefa de operaciones',
        'company': '',
        'profession': '',
        'password1': 'Claridad2026!',
        'password2': 'Claridad2026!',
        'accepted_consent': True,
    }

    def publicar(self, ambito, vigente_desde):
        legal = LegalDocument.objects.get(documento='consentimiento', ambito=ambito)
        LegalSection.objects.create(documento=legal, orden=1, titulo_es='Datos', cuerpo_es='Texto.')
        legal.publicado = True
        legal.vigente_desde = vigente_desde
        legal.save()

    def registrar(self, cookie=None, **cabeceras):
        if cookie:
            self.client.cookies['ambito_legal'] = cookie
        response = self.client.post(reverse('accounts:register'), self.PAYLOAD, **cabeceras)
        self.assertEqual(response.status_code, 302)
        return User.objects.get(email='ana@empresa.com')

    def test_con_cookie_espana_y_consentimiento_publicado(self):
        self.publicar('espana', date(2026, 12, 1))
        self.publicar('latam', date(2026, 11, 1))
        user = self.registrar(cookie='espana', HTTP_ACCEPT_LANGUAGE='es-MX')
        self.assertEqual(user.consent_scope, 'espana')
        self.assertEqual(user.consent_version, date(2026, 12, 1))

    def test_sin_cookie_usa_accept_language(self):
        self.publicar('espana', date(2026, 12, 1))
        user = self.registrar(HTTP_ACCEPT_LANGUAGE='es-ES')
        self.assertEqual(user.consent_scope, 'espana')
        self.assertEqual(user.consent_version, date(2026, 12, 1))

    def test_con_consentimiento_sin_publicar_la_cuenta_se_crea_sin_version(self):
        legal = LegalDocument.objects.get(documento='consentimiento', ambito='latam')
        legal.vigente_desde = date(2026, 12, 1)  # con fecha pero sin publicar: no cuenta
        legal.save()
        user = self.registrar(cookie='latam')
        self.assertTrue(user.accepted_consent)
        self.assertEqual(user.consent_scope, 'latam')
        self.assertIsNone(user.consent_version)

    def test_el_enlace_del_registro_cambia_con_la_cookie(self):
        for ambito in ('latam', 'espana'):
            with self.subTest(ambito=ambito):
                self.client.cookies['ambito_legal'] = ambito
                response = self.client.get(reverse('accounts:register'))
                self.assertContains(
                    response,
                    f'según el <a href="/legal/consentimiento/{ambito}/" target="_blank" rel="noopener">'
                    'texto de consentimiento</a>.',
                )

    def test_la_cuenta_enlaza_al_ambito_aceptado(self):
        user = self.registrar(cookie='espana')
        self.client.cookies['ambito_legal'] = 'latam'
        response = self.client.get(reverse('accounts:profile'))
        fecha = date_filter(timezone.localtime(user.consent_date), 'j M Y').lower()
        self.assertContains(
            response, f'Aceptado el {fecha} · <a href="/legal/consentimiento/espana/">Ver texto</a>',
        )

    def test_un_usuario_anterior_enlaza_al_ambito_del_visitante(self):
        user = User.objects.create_user(
            email='antiguo@test.com', password='Secreta123!', name='Antiguo',
            phone='3000002222', position='Jefe',
        )
        user.accept_consent()
        self.client.force_login(user)
        for ambito in ('latam', 'espana'):
            with self.subTest(ambito=ambito):
                self.client.cookies['ambito_legal'] = ambito
                response = self.client.get(reverse('accounts:profile'))
                self.assertContains(response, f' · <a href="/legal/consentimiento/{ambito}/">Ver texto</a>')

    def test_ni_el_registro_ni_la_cuenta_dicen_texto_legal_pendiente(self):
        self.assertNotContains(self.client.get(reverse('accounts:register')), 'Texto legal pendiente')
        self.registrar()
        self.assertNotContains(self.client.get(reverse('accounts:profile')), 'Texto legal pendiente')


class MisCertificadosTests(TestCase):
    """SPEC 09 · paso 7: sección «Mis certificados» en la pantalla 06."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='certs@test.com',
            password='Secreta123!',
            name='Ana Certificados',
            phone='3001234567',
            position='Jefe',
        )
        self.course = Course.objects.create(slug='curso-certs', titulo_es='Curso Certificados')
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.client.force_login(User.objects.get(email='certs@test.com'))

    def _certificado(self, **kwargs):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from apps.enrollment.models import Certificate
        datos = {
            'enrollment': self.enrollment,
            'idioma': 'es',
            'codigo': 'cert-abc',
            'generado_en': datetime(2026, 12, 10, 15, 0, tzinfo=ZoneInfo('UTC')),
            's3_key': 'certificates/1/cert-abc.pdf',
        }
        datos.update(kwargs)
        return Certificate.objects.create(**datos)

    def _get(self):
        return self.client.get(reverse('accounts:profile'))

    def test_sin_certificados_no_aparece_la_seccion(self):
        response = self._get()
        self.assertNotContains(response, 'Mis certificados')
        self.assertEqual(response.context['certificados'], [])

    def test_con_un_certificado_aparece_con_su_descarga(self):
        certificate = self._certificado()
        response = self._get()
        self.assertContains(response, 'Mis certificados')
        self.assertContains(response, 'Curso Certificados')
        self.assertContains(response, 'Emitido el 10 dic 2026')
        self.assertContains(
            response,
            f'<a class="btn btn--primary btn--sm" href="{reverse("accounts:certificate_download", kwargs={"codigo": certificate.codigo})}">Descargar</a>',
            html=True,
        )
        self.assertNotContains(response, 'Podrás volver a descargarlo')

    def test_sale_el_certificado_de_un_curso_eliminado(self):
        self._certificado()
        self.course.delete()
        response = self._get()
        self.assertContains(response, 'Mis certificados')
        self.assertContains(response, 'Curso Certificados')

    def test_con_el_limite_activo_muestra_la_fecha_en_vez_del_boton(self):
        from datetime import datetime
        from unittest.mock import patch
        from zoneinfo import ZoneInfo
        certificate = self._certificado(
            ultima_descarga=datetime(2026, 12, 19, 20, 30, tzinfo=ZoneInfo('UTC')),
        )
        with patch('django.utils.timezone.now', return_value=datetime(2026, 12, 20, 1, 0, tzinfo=ZoneInfo('UTC'))):
            response = self._get()
        self.assertContains(
            response,
            'Podrás volver a descargarlo a partir del 20 de diciembre de 2026 a las 15:30.',
        )
        self.assertNotContains(
            response, reverse('accounts:certificate_download', kwargs={'codigo': certificate.codigo}),
        )

    def test_pasado_el_limite_vuelve_el_boton(self):
        from datetime import timedelta
        certificate = self._certificado(ultima_descarga=timezone.now() - timedelta(hours=25))
        response = self._get()
        self.assertContains(
            response, reverse('accounts:certificate_download', kwargs={'codigo': certificate.codigo}),
        )
        self.assertNotContains(response, 'Podrás volver a descargarlo')

    def test_orden_del_mas_reciente_al_mas_antiguo(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        otro_curso = Course.objects.create(slug='otro-curso', titulo_es='Otro Curso')
        otra = Enrollment.objects.create(user=self.user, course=otro_curso)
        self._certificado()
        self._certificado(
            enrollment=otra, codigo='cert-nuevo',
            generado_en=datetime(2026, 12, 15, 15, 0, tzinfo=ZoneInfo('UTC')),
        )
        titulos = [c['curso_titulo'] for c in self._get().context['certificados']]
        self.assertEqual(titulos, ['Otro Curso', 'Curso Certificados'])

    def test_no_muestra_certificados_de_otros_usuarios(self):
        otro = User.objects.create_user(
            email='ajeno@test.com', password='Secreta123!', name='Ajeno',
            phone='3007654321', position='Jefe',
        )
        ajena = Enrollment.objects.create(user=otro, course=self.course)
        self._certificado(enrollment=ajena)
        self.assertNotContains(self._get(), 'Mis certificados')


class ConsentimientoVigenteBase(TestCase):
    """Utilidades comunes de los pasos 9 y 10 de la SPEC 10."""

    VIGENTE = date(2026, 6, 1)

    def publicar(self, ambito='espana', vigente_desde=None, correo=''):
        legal = LegalDocument.objects.get(documento='consentimiento', ambito=ambito)
        if not legal.secciones.exists():
            LegalSection.objects.create(documento=legal, orden=1, titulo_es='Datos', cuerpo_es='Texto.')
        legal.publicado = True
        legal.vigente_desde = vigente_desde or self.VIGENTE
        legal.correo_contacto = correo
        legal.save()
        return legal

    def alumno(self, version=date(2026, 1, 1), ambito='espana', email='vigente@test.com', **extra):
        user = User.objects.create_user(email=email, password='Secreta123!', name='Vigente Alumna',
                                        phone='3001112233', position='Jefa', **extra)
        user.accepted_consent = True
        user.consent_date = timezone.now()
        user.consent_scope = ambito
        user.consent_version = version
        user.save()
        return user


class ConsentimientoPendienteTests(ConsentimientoVigenteBase):
    """SPEC 10 · paso 9: `consentimiento_pendiente()`."""

    def _pendiente(self, user, cookie=None):
        from django.test import RequestFactory
        from apps.accounts.services import consentimiento_pendiente
        request = RequestFactory().get('/')
        if cookie:
            request.COOKIES['ambito_legal'] = cookie
        return consentimiento_pendiente(user, request)

    def test_pendiente_con_la_version_anterior(self):
        legal = self.publicar()
        self.assertEqual(self._pendiente(self.alumno(version=date(2026, 5, 31))), legal)

    def test_pendiente_sin_version(self):
        legal = self.publicar()
        self.assertEqual(self._pendiente(self.alumno(version=None)), legal)

    def test_sin_ambito_usa_el_del_visitante(self):
        self.publicar('espana')
        user = self.alumno(ambito='', version=None)
        self.assertIsNone(self._pendiente(user, cookie='latam'))  # LATAM sin publicar
        self.assertEqual(self._pendiente(user, cookie='espana').ambito, 'espana')

    def test_no_pendiente_con_la_version_vigente(self):
        self.publicar()
        self.assertIsNone(self._pendiente(self.alumno(version=self.VIGENTE)))

    def test_no_pendiente_con_el_texto_sin_publicar(self):
        self.assertIsNone(self._pendiente(self.alumno(version=None)))

    def test_no_pendiente_para_el_staff(self):
        self.publicar()
        self.assertIsNone(self._pendiente(self.alumno(version=None, is_staff=True)))
        superuser = self.alumno(version=None, email='super@test.com')
        superuser.is_superuser = True
        superuser.save()
        self.assertIsNone(self._pendiente(superuser))


class PantallaConsentimientoTests(ConsentimientoVigenteBase):
    """SPEC 10 · paso 9: la pantalla /accounts/consentimiento/."""

    def setUp(self):
        self.url = reverse('accounts:consentimiento')

    def test_muestra_la_tarjeta(self):
        self.publicar()
        self.client.force_login(self.alumno())
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        for texto in ['Acepta el consentimiento vigente',
                      'Actualizamos el texto de consentimiento el 1 de junio de 2026. '
                      'Para seguir usando la plataforma, léelo y acéptalo.',
                      'Leer el texto de consentimiento',
                      'Acepto el tratamiento de mis datos según el texto de consentimiento.',
                      '>Aceptar</button>', 'Cerrar sesión']:
            with self.subTest(texto=texto):
                self.assertContains(response, texto)
        self.assertContains(response, 'href="{}" target="_blank"'.format(
            reverse('legal', args=['consentimiento', 'espana'])))

    def test_aceptar_actualiza_el_usuario_crea_el_historial_y_vuelve_a_next(self):
        from apps.accounts.models import ConsentimientoAceptado
        self.publicar()
        user = self.alumno()
        self.client.force_login(user)
        response = self.client.post(self.url, {'accepted_consent': 'on', 'next': '/curso/'})
        self.assertRedirects(response, '/curso/', fetch_redirect_response=False)
        user.refresh_from_db()
        self.assertEqual((user.consent_scope, user.consent_version), ('espana', self.VIGENTE))
        registro = ConsentimientoAceptado.objects.get(user=user)
        self.assertEqual(registro.origen, ConsentimientoAceptado.Origen.REACEPTACION)
        self.assertEqual((registro.ambito, registro.version, registro.aceptado_en),
                         ('espana', self.VIGENTE, user.consent_date))

    def test_sin_ambito_guarda_el_del_visitante_al_aceptar(self):
        self.publicar('latam')
        user = self.alumno(ambito='', version=None)
        self.client.force_login(user)
        self.client.cookies['ambito_legal'] = 'latam'
        self.client.post(self.url, {'accepted_consent': 'on'})
        user.refresh_from_db()
        self.assertEqual((user.consent_scope, user.consent_version), ('latam', self.VIGENTE))

    def test_no_aceptar_la_casilla_muestra_el_error(self):
        from apps.accounts.models import ConsentimientoAceptado
        self.publicar()
        user = self.alumno()
        self.client.force_login(user)
        response = self.client.post(self.url, {})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Marca la casilla de consentimiento para crear la cuenta.')
        self.assertContains(response, 'field--error')
        user.refresh_from_db()
        self.assertEqual(user.consent_version, date(2026, 1, 1))
        self.assertFalse(ConsentimientoAceptado.objects.exists())

    def test_un_next_externo_se_ignora(self):
        self.publicar()
        self.client.force_login(self.alumno())
        response = self.client.post(self.url, {'accepted_consent': 'on', 'next': 'https://evil.example.com/'})
        self.assertRedirects(response, reverse('accounts:profile'), fetch_redirect_response=False)

    def test_la_frase_del_correo_solo_con_correo_contacto(self):
        self.client.force_login(self.alumno())
        frase = 'Si no estás de acuerdo, escríbenos a'
        self.publicar()
        self.assertNotContains(self.client.get(self.url), frase)
        self.publicar(correo='privacidad@sumaclaridad.com')
        response = self.client.get(self.url)
        self.assertContains(response, frase)
        self.assertContains(response, 'privacidad@sumaclaridad.com</a> para darte de baja.')

    def test_sin_nada_pendiente_redirige_a_mi_cuenta(self):
        self.publicar()
        self.client.force_login(self.alumno(version=self.VIGENTE))
        response = self.client.get(self.url)
        self.assertRedirects(response, reverse('accounts:profile'), fetch_redirect_response=False)

    def test_sin_nada_pendiente_redirige_a_next_seguro(self):
        self.client.force_login(self.alumno())
        response = self.client.get(self.url + '?next=/curso/')
        self.assertRedirects(response, '/curso/', fetch_redirect_response=False)

    def test_sin_sesion_pide_iniciar_sesion(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response['Location'].startswith(reverse('accounts:login')))


class ConsentimientoMiddlewareTests(ConsentimientoVigenteBase):
    """SPEC 10 · paso 10: con el consentimiento pendiente, lo privado lleva a la pantalla."""

    def setUp(self):
        self.publicar()
        self.user = self.alumno()
        course = Course.objects.create(slug='suma-claridad', titulo_es='Suma Claridad')
        Enrollment.objects.create(user=self.user, course=course).activate()

    def _esperada(self, ruta):
        from urllib.parse import urlencode
        return '{}?{}'.format(reverse('accounts:consentimiento'), urlencode({'next': ruta}))

    def test_las_paginas_privadas_redirigen_con_next(self):
        self.client.force_login(self.user)
        rutas = [
            reverse('curso:home'),
            reverse('curso:module_list', args=['suma-claridad']),
            reverse('accounts:profile'),
            reverse('reviews:opinion'),
            reverse('accounts:certificate_download', args=['ABC123']),
            reverse('accounts:profile') + '?seccion=certificados',
        ]
        for ruta in rutas:
            with self.subTest(ruta=ruta):
                response = self.client.get(ruta)
                self.assertRedirects(response, self._esperada(ruta), fetch_redirect_response=False)

    def test_las_rutas_publicas_no_redirigen(self):
        self.client.force_login(self.user)
        # /legal/ redirige por su cuenta al texto de privacidad, no a la pantalla.
        response = self.client.get(reverse('legal_index'))
        self.assertRedirects(response, reverse('legal', args=['privacidad', 'latam']),
                             fetch_redirect_response=False)
        rutas = [
            '/',
            reverse('legal', args=['privacidad', 'latam']),
            reverse('legal', args=['consentimiento', 'espana']),
            reverse('accounts:password_reset'),
            reverse('accounts:password_reset_done'),
            reverse('accounts:consentimiento'),
            reverse('preguntas_frecuentes'),
            reverse('contacto'),
            reverse('contacto_enviado'),
        ]
        for ruta in rutas:
            with self.subTest(ruta=ruta):
                response = self.client.get(ruta)
                self.assertEqual(response.status_code, 200)

    def test_cerrar_sesion_no_redirige_a_la_pantalla(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('accounts:logout'))
        self.assertRedirects(response, reverse('accounts:login'), fetch_redirect_response=False)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_el_staff_pasa(self):
        staff = self.alumno(version=None, email='staff@test.com', is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(reverse('accounts:profile')).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 200)

    def test_sin_sesion_no_se_ve_afectado(self):
        response = self.client.get(reverse('accounts:profile'))
        self.assertTrue(response['Location'].startswith(reverse('accounts:login')))
        self.assertEqual(self.client.get(reverse('accounts:login')).status_code, 200)

    def test_sin_texto_publicado_no_se_pide_nada(self):
        LegalDocument.objects.filter(documento='consentimiento').update(publicado=False)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('accounts:profile')).status_code, 200)

    def test_tras_aceptar_se_entra_al_curso(self):
        self.client.force_login(self.user)
        ruta = reverse('curso:module_list', args=['suma-claridad'])
        response = self.client.get(ruta, follow=True)
        self.assertEqual(response.resolver_match.url_name, 'consentimiento')
        response = self.client.post(response.request['PATH_INFO'],
                                    {'accepted_consent': 'on', 'next': ruta}, follow=True)
        self.assertEqual(response.redirect_chain[0][0], ruta)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.resolver_match.url_name, 'module_list')
        self.assertEqual(self.client.get(reverse('accounts:profile')).status_code, 200)
