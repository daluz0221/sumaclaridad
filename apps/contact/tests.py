from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import DatosContacto, MensajeContacto

User = get_user_model()


def crear_admin():
    return User.objects.create_superuser(
        email='admin@test.com',
        password='Secreta123!',
        name='Admin',
        phone='3000000000',
        position='Admin',
    )


def crear_mensaje(**kwargs):
    datos = {
        'nombre': 'Ana Pérez',
        'correo': 'ana@test.com',
        'mensaje': 'Hola, quiero información.',
        'consentimiento_ambito': 'espana',
        'recaptcha': MensajeContacto.Recaptcha.OMITIDO,
    }
    datos.update(kwargs)
    return MensajeContacto.objects.create(**datos)


class DatosContactoTests(TestCase):
    """SPEC 11 · paso 3: registro único de datos de contacto."""

    def test_load_crea_un_unico_registro_vacio(self):
        self.assertFalse(DatosContacto.objects.exists())
        datos = DatosContacto.load()
        self.assertEqual((datos.pk, datos.whatsapp_numero, datos.whatsapp_texto, datos.correo_destino),
                         (1, '', '', ''))
        datos.whatsapp_numero = '34600123456'
        datos.save()
        self.assertEqual(DatosContacto.load().whatsapp_numero, '34600123456')
        self.assertEqual(DatosContacto.objects.count(), 1)

    def test_el_validador_del_numero(self):
        datos = DatosContacto.load()
        for numero in ('+34 600123456', '+34600123456', '34 600 123 456', '34-600123456', '1234567', '1' * 16):
            with self.subTest(numero=numero):
                datos.whatsapp_numero = numero
                with self.assertRaises(ValidationError) as error:
                    datos.full_clean()
                self.assertIn('whatsapp_numero', error.exception.message_dict)
        for numero in ('34600123456', '12345678', '1' * 15, ''):
            with self.subTest(numero=numero):
                datos.whatsapp_numero = numero
                datos.full_clean()


class DatosContactoAdminTests(TestCase):
    """SPEC 11 · paso 3: el admin no permite un segundo registro ni eliminarlo."""

    def setUp(self):
        self.client.force_login(crear_admin())
        self.add_url = reverse('admin:contact_datoscontacto_add')

    def test_no_se_puede_crear_un_segundo_registro_ni_borrar_el_existente(self):
        datos = DatosContacto.load()
        self.assertEqual(self.client.get(self.add_url).status_code, 403)
        borrar = reverse('admin:contact_datoscontacto_delete', args=[datos.pk])
        self.assertEqual(self.client.post(borrar, {'post': 'yes'}).status_code, 403)
        self.assertEqual(DatosContacto.objects.count(), 1)

    def test_crearlo_desde_el_admin_guarda_el_registro_que_lee_load(self):
        # Avanza la secuencia: sin fijar pk=1, el alta crearía otro registro.
        DatosContacto.objects.create().delete()
        self.client.post(self.add_url, {
            'whatsapp_numero': '34600123456',
            'whatsapp_texto': 'Hola',
            'correo_destino': 'hola@sumaclaridad.com',
        })
        self.assertEqual(DatosContacto.load().correo_destino, 'hola@sumaclaridad.com')
        self.assertEqual(DatosContacto.objects.count(), 1)

    def test_editar_los_datos_y_rechazar_un_numero_con_mas(self):
        datos = DatosContacto.load()
        url = reverse('admin:contact_datoscontacto_change', args=[datos.pk])
        response = self.client.post(url, {'whatsapp_numero': '+34 600123456', 'whatsapp_texto': '', 'correo_destino': ''})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Escribe solo dígitos')
        self.client.post(url, {'whatsapp_numero': '34600123456', 'whatsapp_texto': 'Hola', 'correo_destino': ''})
        self.assertEqual(DatosContacto.load().whatsapp_numero, '34600123456')


class MensajeContactoAdminTests(TestCase):
    """SPEC 11 · paso 3: el admin no permite añadir mensajes y solo deja editar "atendido"."""

    def setUp(self):
        self.client.force_login(crear_admin())
        self.lista_url = reverse('admin:contact_mensajecontacto_changelist')

    def test_no_se_pueden_anadir_mensajes(self):
        self.assertEqual(self.client.get(reverse('admin:contact_mensajecontacto_add')).status_code, 403)

    def test_solo_se_edita_atendido(self):
        mensaje = crear_mensaje()
        url = reverse('admin:contact_mensajecontacto_change', args=[mensaje.pk])
        response = self.client.get(url)
        self.assertEqual(list(response.context['adminform'].form.fields), ['atendido'])
        self.client.post(url, {
            'atendido': 'on',
            'nombre': 'Otro',
            'correo': 'otro@test.com',
            'mensaje': 'Cambiado',
            'recaptcha': MensajeContacto.Recaptcha.VERIFICADO,
            'copia_enviada': 'on',
        })
        mensaje.refresh_from_db()
        self.assertTrue(mensaje.atendido)
        self.assertEqual(
            (mensaje.nombre, mensaje.correo, mensaje.mensaje, mensaje.recaptcha, mensaje.copia_enviada),
            ('Ana Pérez', 'ana@test.com', 'Hola, quiero información.', 'omitido', False),
        )

    def test_la_lista_filtra_por_atendido_y_recaptcha(self):
        crear_mensaje(nombre='Pendiente verificado', recaptcha=MensajeContacto.Recaptcha.VERIFICADO)
        crear_mensaje(nombre='Atendido sin verificar', atendido=True,
                      recaptcha=MensajeContacto.Recaptcha.SIN_VERIFICAR)
        response = self.client.get(self.lista_url, {'atendido__exact': '1'})
        self.assertContains(response, 'Atendido sin verificar')
        self.assertNotContains(response, 'Pendiente verificado')
        response = self.client.get(self.lista_url, {'recaptcha__exact': 'verificado'})
        self.assertContains(response, 'Pendiente verificado')
        self.assertNotContains(response, 'Atendido sin verificar')

    def test_se_puede_eliminar_un_mensaje(self):
        mensaje = crear_mensaje()
        borrar = reverse('admin:contact_mensajecontacto_delete', args=[mensaje.pk])
        self.client.post(borrar, {'post': 'yes'})
        self.assertFalse(MensajeContacto.objects.exists())


@override_settings(DEBUG=True, RECAPTCHA_SITE_KEY='', RECAPTCHA_SECRET_KEY='')
class ContactoPageTests(TestCase):
    """SPEC 11 · paso 4: página de contacto, copia por correo y página de gracias."""

    url = '/contacto/'
    enviado_url = '/contacto/enviado/'

    def datos_validos(self, **kwargs):
        datos = {
            'nombre': 'Ana Pérez',
            'correo': 'ana@test.com',
            'mensaje': 'Quiero saber cuándo empieza el curso.',
            'acepta_consentimiento': 'on',
        }
        datos.update(kwargs)
        return datos

    def publicar_consentimiento(self, ambito, vigente_desde):
        from apps.pages.models import LegalDocument
        LegalDocument.objects.filter(documento='consentimiento', ambito=ambito).update(
            publicado=True, vigente_desde=vigente_desde,
        )

    def test_la_pagina_responde_con_el_formulario(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<h1 class="display display--m">Escríbenos</h1>')
        for nombre in ('nombre', 'correo', 'mensaje', 'acepta_consentimiento', 'recaptcha_token'):
            self.assertContains(response, f'name="{nombre}"')
        self.assertContains(response, 'href="/legal/consentimiento/')
        self.assertEqual(response.context['nav_current'], 'contacto')

    def test_enviar_guarda_el_mensaje_con_el_consentimiento_y_redirige(self):
        from datetime import date
        self.publicar_consentimiento('espana', date(2026, 6, 1))
        self.client.cookies['ambito_legal'] = 'espana'
        response = self.client.post(self.url, self.datos_validos())
        self.assertRedirects(response, self.enviado_url)
        mensaje = MensajeContacto.objects.get()
        self.assertEqual(
            (mensaje.nombre, mensaje.correo, mensaje.mensaje, mensaje.usuario),
            ('Ana Pérez', 'ana@test.com', 'Quiero saber cuándo empieza el curso.', None),
        )
        self.assertEqual((mensaje.consentimiento_ambito, mensaje.consentimiento_version),
                         ('espana', date(2026, 6, 1)))
        self.assertFalse(mensaje.atendido)

    def test_sin_texto_publicado_la_version_queda_vacia(self):
        self.client.cookies['ambito_legal'] = 'latam'
        self.client.post(self.url, self.datos_validos())
        mensaje = MensajeContacto.objects.get()
        self.assertEqual((mensaje.consentimiento_ambito, mensaje.consentimiento_version), ('latam', None))

    def test_sin_la_casilla_o_con_un_campo_vacio_no_guarda(self):
        casos = [
            ({'acepta_consentimiento': ''}, 'Marca la casilla de consentimiento para enviar el mensaje.'),
            ({'nombre': ''}, 'Escribe tu nombre.'),
            ({'correo': ''}, 'Escribe tu correo.'),
            ({'mensaje': ''}, 'Escribe tu mensaje.'),
        ]
        for cambios, error in casos:
            with self.subTest(error=error):
                datos = {k: v for k, v in self.datos_validos(**cambios).items() if v}
                response = self.client.post(self.url, datos)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, error)
                self.assertContains(response, 'field--error')
        self.assertFalse(MensajeContacto.objects.exists())

    def test_un_mensaje_demasiado_largo_no_se_guarda(self):
        response = self.client.post(self.url, self.datos_validos(mensaje='a' * 3001))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(MensajeContacto.objects.exists())

    def test_con_sesion_vienen_rellenos_y_se_guarda_el_usuario(self):
        user = User.objects.create_user(email='alumna@test.com', password='Secreta123!', name='Laura Gómez',
                                        phone='3001112233', position='Jefa')
        self.client.force_login(user)
        response = self.client.get(self.url)
        self.assertEqual(response.context['form'].initial, {'nombre': 'Laura Gómez', 'correo': 'alumna@test.com'})
        self.assertContains(response, 'value="Laura Gómez"')
        self.assertContains(response, 'value="alumna@test.com"')
        # Se pueden cambiar.
        self.client.post(self.url, self.datos_validos(nombre='Laura G.', correo='otra@test.com'))
        mensaje = MensajeContacto.objects.get()
        self.assertEqual((mensaje.nombre, mensaje.correo, mensaje.usuario), ('Laura G.', 'otra@test.com', user))

    def test_con_correo_destino_se_envia_la_copia_con_reply_to(self):
        from django.core import mail
        DatosContacto.objects.create(pk=1, correo_destino='hola@sumaclaridad.com')
        self.client.post(self.url, self.datos_validos())
        mensaje = MensajeContacto.objects.get()
        self.assertTrue(mensaje.copia_enviada)
        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(correo.to, ['hola@sumaclaridad.com'])
        self.assertEqual(correo.reply_to, ['ana@test.com'])
        self.assertEqual(correo.subject, 'Nuevo mensaje de contacto: Ana Pérez')
        self.assertIn('Quiero saber cuándo empieza el curso.', correo.body)
        self.assertIn(f'/admin/contact/mensajecontacto/{mensaje.pk}/change/', correo.body)

    @override_settings(SITE_URL='https://cursos.ejemplo.com')
    def test_la_copia_lleva_html_con_el_mensaje_y_el_enlace_al_admin(self):
        """SPEC 13: la copia usa la base común y no se registra en SentEmail."""
        from django.core import mail
        from apps.notifications.models import SentEmail
        DatosContacto.objects.create(pk=1, correo_destino='hola@sumaclaridad.com')

        self.client.post(self.url, self.datos_validos(
            nombre='Ana & Luis', mensaje='Primera línea\n<b>Segunda</b> línea'))

        correo = mail.outbox[0]
        html, tipo_mime = correo.alternatives[0]
        self.assertEqual(tipo_mime, 'text/html')
        admin_url = ('https://cursos.ejemplo.com/admin/contact/mensajecontacto/'
                     f'{MensajeContacto.objects.get().pk}/change/')
        self.assertRegex(html, rf'<a href="{admin_url}"[^>]*>Abrir en el admin</a>')
        self.assertIn('Copia del formulario de contacto de https://cursos.ejemplo.com.', html)
        # Lo que escribe el visitante va escapado en el HTML y tal cual en el asunto y el texto.
        self.assertRegex(html, r'Primera línea<br>\s*&lt;b&gt;Segunda&lt;/b&gt; línea')
        self.assertIn('Ana &amp; Luis', html)
        self.assertEqual(correo.subject, 'Nuevo mensaje de contacto: Ana & Luis')
        self.assertIn('<b>Segunda</b> línea', correo.body)
        self.assertFalse(SentEmail.objects.exists())

    def test_sin_correo_destino_no_se_envia_nada(self):
        from django.core import mail
        response = self.client.post(self.url, self.datos_validos())
        self.assertRedirects(response, self.enviado_url)
        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(MensajeContacto.objects.get().copia_enviada)

    def test_si_el_envio_falla_se_guarda_sin_copia_y_se_ve_la_gracias(self):
        from unittest import mock
        DatosContacto.objects.create(pk=1, correo_destino='hola@sumaclaridad.com')
        with mock.patch('django.core.mail.backends.locmem.EmailBackend.send_messages', side_effect=OSError('SMTP caído')), \
                self.assertLogs('apps.contact.views', level='ERROR'):
            response = self.client.post(self.url, self.datos_validos(), follow=True)
        self.assertRedirects(response, self.enviado_url)
        self.assertContains(response, 'Mensaje enviado')
        self.assertFalse(MensajeContacto.objects.get().copia_enviada)

    def test_whatsapp_solo_con_numero_y_con_el_texto_codificado(self):
        self.assertNotContains(self.client.get(self.url), 'wa.me')
        DatosContacto.objects.update_or_create(pk=1, defaults={'whatsapp_numero': '34600123456', 'whatsapp_texto': 'Hola, ¿qué tal? & más'})
        response = self.client.get(self.url)
        self.assertContains(response, '¿Prefieres WhatsApp?')
        self.assertContains(
            response,
            'href="https://wa.me/34600123456?text=Hola%2C%20%C2%BFqu%C3%A9%20tal%3F%20%26%20m%C3%A1s" '
            'target="_blank" rel="noopener"',
        )
        DatosContacto.objects.filter(pk=1).update(whatsapp_texto='')
        self.assertContains(self.client.get(self.url), 'href="https://wa.me/34600123456" target="_blank"')

    def test_la_pagina_de_gracias_se_abre_directamente(self):
        response = self.client.get(self.enviado_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Mensaje enviado')
        self.assertContains(response, 'Te responderemos en tu correo lo antes posible.')
        self.assertContains(response, '<a class="btn btn--primary btn--block" href="/">Volver al inicio</a>')

    def test_el_pie_y_el_menu_enlazan_a_contacto(self):
        for url in ('/', '/preguntas-frecuentes/', self.url):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, '>Contacto</a></li>')
                self.assertContains(response, ' · <a href="/contacto/"')
        response = self.client.get(self.url)
        self.assertContains(response, '<li><a href="/contacto/" aria-current="page">Contacto</a></li>')
        self.assertContains(
            self.client.get('/preguntas-frecuentes/'), '<a class="btn btn--primary" href="/contacto/">Escríbenos</a>',
        )


@override_settings(DEBUG=True, RECAPTCHA_SITE_KEY='', RECAPTCHA_SECRET_KEY='')
class ContactoLimiteTests(TestCase):
    """SPEC 11 · paso 5: 5 mensajes por hora por IP. Solo suman los guardados."""

    url = '/contacto/'
    error = 'Has enviado varios mensajes seguidos. Inténtalo dentro de una hora o escríbenos por WhatsApp.'

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.addCleanup(cache.clear)

    def enviar(self, ip, **cambios):
        datos = {
            'nombre': 'Ana Pérez',
            'correo': 'ana@test.com',
            'mensaje': 'Hola.',
            'acepta_consentimiento': 'on',
        }
        datos.update(cambios)
        return self.client.post(self.url, {k: v for k, v in datos.items() if v}, REMOTE_ADDR=ip)

    def test_el_sexto_mensaje_desde_la_misma_ip_no_se_guarda(self):
        for _ in range(5):
            self.assertRedirects(self.enviar('10.0.0.1'), '/contacto/enviado/')
        response = self.enviar('10.0.0.1')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.error)
        self.assertEqual(MensajeContacto.objects.count(), 5)
        # Desde otra IP, sí.
        self.assertRedirects(self.enviar('10.0.0.2'), '/contacto/enviado/')
        self.assertEqual(MensajeContacto.objects.count(), 6)

    def test_un_envio_con_errores_no_suma(self):
        for _ in range(5):
            self.assertEqual(self.enviar('10.0.0.1', acepta_consentimiento='').status_code, 200)
        for _ in range(5):
            self.assertRedirects(self.enviar('10.0.0.1'), '/contacto/enviado/')
        self.assertContains(self.enviar('10.0.0.1'), self.error)
        self.assertEqual(MensajeContacto.objects.count(), 5)

    def test_la_ip_no_aparece_en_claro_en_la_clave(self):
        from django.core.cache import cache
        from django.test import RequestFactory
        from apps.contact.views import clave_limite
        clave = clave_limite(RequestFactory().get('/', REMOTE_ADDR='10.0.0.77'))
        self.assertNotIn('10.0.0.77', clave)
        self.enviar('10.0.0.77')
        self.assertEqual(cache.get(clave)['n'], 1)


CLAVES = {'RECAPTCHA_SITE_KEY': 'clave-publica', 'RECAPTCHA_SECRET_KEY': 'clave-secreta', 'RECAPTCHA_UMBRAL': 0.5}


def respuesta_google(**datos):
    """Respuesta simulada de urlopen() como gestor de contexto."""
    import json
    from unittest import mock
    respuesta = mock.MagicMock()
    respuesta.read.return_value = json.dumps(datos).encode('utf-8')
    gestor = mock.MagicMock()
    gestor.__enter__.return_value = respuesta
    return gestor


class RecaptchaTests(TestCase):
    """SPEC 11 · paso 6: una prueba por cada fila de la tabla de 3.4, con urlopen simulado."""

    url = '/contacto/'

    def setUp(self):
        from unittest import mock
        from django.core.cache import cache
        cache.clear()
        self.addCleanup(cache.clear)
        patcher = mock.patch('apps.contact.recaptcha.urlopen')
        self.urlopen = patcher.start()
        self.addCleanup(patcher.stop)

    def enviar(self, token='token-de-google'):
        datos = {
            'nombre': 'Ana Pérez',
            'correo': 'ana@test.com',
            'mensaje': 'Hola.',
            'acepta_consentimiento': 'on',
            'recaptcha_token': token,
        }
        return self.client.post(self.url, datos, REMOTE_ADDR='10.0.0.5')

    def assertGuardado(self, response, estado, puntuacion=None):
        self.assertRedirects(response, '/contacto/enviado/')
        mensaje = MensajeContacto.objects.get()
        self.assertEqual((mensaje.recaptcha, mensaje.recaptcha_puntuacion), (estado, puntuacion))

    def assertRechazado(self, response, error):
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, error)
        self.assertFalse(MensajeContacto.objects.exists())

    @override_settings(DEBUG=True, RECAPTCHA_SITE_KEY='', RECAPTCHA_SECRET_KEY='')
    def test_sin_claves_y_debug_se_guarda_como_omitido(self):
        self.assertGuardado(self.enviar(token=''), 'omitido')
        self.urlopen.assert_not_called()

    @override_settings(DEBUG=False, RECAPTCHA_SITE_KEY='', RECAPTCHA_SECRET_KEY='')
    def test_sin_claves_en_produccion_se_guarda_sin_verificar_con_aviso(self):
        with self.assertLogs('apps.contact.recaptcha', level='WARNING') as logs:
            response = self.enviar(token='')
        self.assertGuardado(response, 'sin_verificar')
        self.assertIn('faltan las claves', logs.output[0])
        self.urlopen.assert_not_called()

    @override_settings(**CLAVES)
    def test_con_claves_y_sin_token_se_rechaza(self):
        self.assertRechazado(
            self.enviar(token=''),
            'No pudimos comprobar el envío. Activa JavaScript o escríbenos por WhatsApp.',
        )
        self.urlopen.assert_not_called()

    @override_settings(**CLAVES)
    def test_si_google_no_responde_se_guarda_sin_verificar(self):
        from urllib.error import URLError
        for error in (TimeoutError('timed out'), URLError('sin red')):
            with self.subTest(error=error):
                MensajeContacto.objects.all().delete()
                self.urlopen.side_effect = error
                with self.assertLogs('apps.contact.recaptcha', level='WARNING'):
                    response = self.enviar()
                self.assertGuardado(response, 'sin_verificar')
        self.assertEqual(self.urlopen.call_args.kwargs['timeout'], 5)

    @override_settings(**CLAVES)
    def test_puntuacion_baja_se_rechaza(self):
        self.urlopen.return_value = respuesta_google(success=True, action='contacto', score=0.3)
        self.assertRechazado(
            self.enviar(), 'No pudimos comprobar el envío. Inténtalo de nuevo o escríbenos por WhatsApp.',
        )

    @override_settings(**CLAVES)
    def test_success_falso_se_rechaza(self):
        self.urlopen.return_value = respuesta_google(success=False, **{'error-codes': ['timeout-or-duplicate']})
        self.assertRechazado(
            self.enviar(), 'No pudimos comprobar el envío. Inténtalo de nuevo o escríbenos por WhatsApp.',
        )

    @override_settings(**CLAVES)
    def test_otra_accion_se_rechaza(self):
        self.urlopen.return_value = respuesta_google(success=True, action='login', score=0.9)
        self.assertRechazado(
            self.enviar(), 'No pudimos comprobar el envío. Inténtalo de nuevo o escríbenos por WhatsApp.',
        )

    @override_settings(**CLAVES)
    def test_puntuacion_suficiente_se_guarda_como_verificado(self):
        from urllib.parse import parse_qs
        self.urlopen.return_value = respuesta_google(success=True, action='contacto', score=0.5)
        self.assertGuardado(self.enviar(), 'verificado', 0.5)
        peticion = self.urlopen.call_args.args[0]
        self.assertEqual(peticion.full_url, 'https://www.google.com/recaptcha/api/siteverify')
        self.assertEqual(
            parse_qs(peticion.data.decode()),
            {'secret': ['clave-secreta'], 'response': ['token-de-google'], 'remoteip': ['10.0.0.5']},
        )

    @override_settings(**CLAVES)
    def test_un_envio_rechazado_no_suma_al_limite(self):
        self.urlopen.return_value = respuesta_google(success=True, action='contacto', score=0.1)
        for _ in range(6):
            self.enviar()
        self.urlopen.return_value = respuesta_google(success=True, action='contacto', score=0.9)
        self.assertGuardado(self.enviar(), 'verificado', 0.9)

    @override_settings(RECAPTCHA_SITE_KEY='', RECAPTCHA_SECRET_KEY='')
    def test_sin_clave_publica_no_se_carga_el_script_de_google(self):
        response = self.client.get(self.url)
        self.assertNotContains(response, 'google.com/recaptcha')
        self.assertNotContains(response, 'contacto.js')
        self.assertNotContains(response, 'protegido por reCAPTCHA')
        self.assertNotContains(response, 'data-recaptcha')

    @override_settings(**CLAVES)
    def test_con_clave_publica_se_carga_el_script_y_el_texto_legal(self):
        response = self.client.get(self.url)
        self.assertContains(
            response, '<script src="https://www.google.com/recaptcha/api.js?render=clave-publica" defer></script>',
        )
        self.assertContains(response, '<script src="/static/js/contacto.js" defer></script>')
        self.assertContains(response, 'data-recaptcha="clave-publica"')
        self.assertContains(response, 'Este sitio está protegido por reCAPTCHA.')
        self.assertContains(response, 'href="https://policies.google.com/privacy"')
        self.assertContains(response, 'href="https://policies.google.com/terms"')
        self.assertNotContains(response, 'clave-secreta')
