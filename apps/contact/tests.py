from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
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
