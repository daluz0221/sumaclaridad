from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.utils import timezone
from django.test import TestCase, override_settings
from django.urls import reverse
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from apps.catalog.models import Course, Module, Resource
from apps.documents.services import watermark_pdf
from apps.enrollment.models import Enrollment, ModuleCompletion, Certificate

User = get_user_model()


def _minimal_pdf_bytes():
    buf = BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 720, 'Pagina base')
    c.showPage()
    c.drawString(72, 720, 'Segunda pagina')
    c.save()
    return buf.getvalue()


class WatermarkTests(TestCase):
    def test_marca_nombre_email_fecha_en_todas_las_paginas(self):
        marked = watermark_pdf(_minimal_pdf_bytes(), 'Ana Perez', 'ana@test.com')
        reader = PdfReader(BytesIO(marked))
        self.assertEqual(len(reader.pages), 2)
        for page in reader.pages:
            text = page.extract_text() or ''
            self.assertIn('Ana Perez', text)
            self.assertIn('ana@test.com', text)


class PdfDownloadGuardTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='alum@test.com',
            password='Secreta123!',
            name='Alumno',
            phone='3001234567',
            position='Jefe',
        )
        self.course = Course.objects.create(slug='jefes-a-punto', titulo_es='Jefes a Punto')
        self.module = Module.objects.create(
            course=self.course, slug='bienvenida', order=1, titulo_es='Bienvenida',
        )
        self.resource = Resource.objects.create(
            module=self.module,
            tipo=Resource.Tipo.PDF,
            order=1,
            titulo_es='Guia',
            pdf_ref='pdfs/jefes-a-punto/bienvenida/guia-1.pdf',
        )
        self.url = reverse(
            'curso:pdf_download',
            kwargs={
                'course_slug': self.course.slug,
                'module_slug': self.module.slug,
                'resource_id': self.resource.pk,
            },
        )

    def test_anonimo_va_a_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)

    def test_sin_matricula_403(self):
        self.client.force_login(User.objects.get(email='alum@test.com'))
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)

    @override_settings(AWS_S3_BUCKET='test-bucket')
    @patch('apps.documents.views.marcar_pdf', return_value=b'%PDF-marcado')
    @patch('apps.documents.views.issue_watermarked_download', return_value='https://signed.example/file.pdf')
    def test_matricula_vigente_redirige_a_url_firmada(self, _mock, _mock_marcar):
        enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        enrollment.activate()
        self.client.force_login(User.objects.get(email='alum@test.com'))
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, 'https://signed.example/file.pdf')

    def test_pending_es_404(self):
        self.resource.pdf_ref = 'pending://bienvenida-pdf-1'
        self.resource.save(update_fields=['pdf_ref'])
        enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        enrollment.activate()
        self.client.force_login(User.objects.get(email='alum@test.com'))
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)

class CertificatePdfTests(TestCase):
    def test_pdf_en_espanol_muestra_codigo(self):
        from apps.documents.services import render_certificate_pdf
        raw = render_certificate_pdf('Ana Perez', 'Jefes a Punto', 'abc123', 'es')
        text = '\n'.join((page.extract_text() or '') for page in PdfReader(BytesIO(raw)).pages)
        self.assertIn('Certificado', text)
        self.assertIn('Ana Perez', text)
        self.assertIn('Jefes a Punto', text)
        self.assertIn('abc123', text)

    def test_pdf_en_ingles(self):
        from apps.documents.services import render_certificate_pdf
        raw = render_certificate_pdf('Ana Perez', 'Leaders Ready', 'abc123', 'en')
        text = '\n'.join((page.extract_text() or '') for page in PdfReader(BytesIO(raw)).pages)
        self.assertIn('Certificate', text)
        self.assertIn('Leaders Ready', text)
        self.assertIn('abc123', text)


class CertificateDownloadTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='cert-dl@test.com',
            password='Secreta123!',
            name='Ana Perez',
            phone='3001234567',
            position='Jefe',
        )
        self.course = Course.objects.create(
            slug='jefes-a-punto',
            titulo_es='Jefes a Punto',
            titulo_en='Leaders Ready',
        )
        self.module = Module.objects.create(
            course=self.course, slug='bienvenida', order=1, titulo_es='Bienvenida',
        )
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.enrollment.activate()
        self.url = reverse('curso:certificate_download', kwargs={'course_slug': self.course.slug})

    def test_pendiente_redirige_al_listado(self):
        # SPEC 06b: el certificado no disponible redirige a la pantalla 08 (antes, 403).
        self.client.force_login(User.objects.get(email='cert-dl@test.com'))
        response = self.client.get(self.url)
        self.assertRedirects(
            response,
            reverse('curso:module_list', kwargs={'course_slug': self.course.slug}),
            fetch_redirect_response=False,
        )

    @override_settings(AWS_S3_BUCKET='test-bucket')
    @patch('apps.documents.services.presigned_download_url', return_value='https://signed.example/cert.pdf')
    def test_todos_aprobados_redirige_a_url_firmada(self, _mock):
        ModuleCompletion.objects.filter(enrollment=self.enrollment).update(
            estado=ModuleCompletion.Estado.APROBADO,
        )
        Certificate.objects.create(
            enrollment=self.enrollment,
            idioma='es',
            codigo='abc123',
            generado_en=timezone.now(),
            s3_key='certificates/1/abc123.pdf',
        )
        self.client.force_login(User.objects.get(email='cert-dl@test.com'))
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, 'https://signed.example/cert.pdf')

    def test_rechazado_no_descarga_aunque_exista_el_pdf(self):
        ModuleCompletion.objects.filter(enrollment=self.enrollment).update(
            estado=ModuleCompletion.Estado.RECHAZADO,
        )
        Certificate.objects.create(
            enrollment=self.enrollment,
            idioma='es',
            codigo='abc123',
            generado_en=timezone.now(),
            s3_key='certificates/1/abc123.pdf',
        )
        self.client.force_login(User.objects.get(email='cert-dl@test.com'))
        response = self.client.get(self.url)
        # SPEC 06b: redirige a la pantalla 08 en vez de 403; no se entrega el PDF.
        self.assertRedirects(
            response,
            reverse('curso:module_list', kwargs={'course_slug': self.course.slug}),
            fetch_redirect_response=False,
        )

class PrivateStorageTests(TestCase):
    """SPEC 02 · D3a: almacenamiento privado con respaldo local."""

    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.override = override_settings(AWS_S3_BUCKET='', PRIVATE_STORAGE_ROOT=self._tmp.name)
        self.override.enable()
        self.addCleanup(self.override.disable)

    def test_sin_bucket_usa_almacenamiento_local(self):
        from apps.documents.storage import use_local_storage
        self.assertTrue(use_local_storage())
        with override_settings(AWS_S3_BUCKET='test-bucket'):
            self.assertFalse(use_local_storage())

    def test_save_y_read_private_en_local(self):
        from pathlib import Path
        from apps.documents.storage import read_private, save_private
        key = save_private('certificates/1/abc.pdf', b'%PDF-prueba')
        self.assertEqual(key, 'certificates/1/abc.pdf')
        self.assertTrue((Path(self._tmp.name) / 'certificates/1/abc.pdf').is_file())
        self.assertEqual(read_private(key), b'%PDF-prueba')

    def test_store_certificate_pdf_guarda_en_local(self):
        from pathlib import Path
        from apps.documents.services import store_certificate_pdf
        key = store_certificate_pdf(b'%PDF-cert', 7, 'xyz')
        self.assertEqual(key, 'certificates/7/xyz.pdf')
        self.assertEqual((Path(self._tmp.name) / key).read_bytes(), b'%PDF-cert')

    def test_fetch_base_pdf_lee_de_local(self):
        from apps.documents.services import fetch_base_pdf
        from apps.documents.storage import save_private
        save_private('pdfs/curso/modulo/guia.pdf', b'%PDF-base')
        self.assertEqual(fetch_base_pdf('pdfs/curso/modulo/guia.pdf'), b'%PDF-base')

    def test_key_fuera_de_la_raiz_se_rechaza(self):
        from django.core.exceptions import SuspiciousFileOperation
        from apps.documents.storage import read_private, save_private
        with self.assertRaises(SuspiciousFileOperation):
            read_private('../../etc/passwd')
        with self.assertRaises(SuspiciousFileOperation):
            save_private('../fuera.pdf', b'x')


class LocalDownloadTests(TestCase):
    """SPEC 02 · D3b: descargas sin S3 (modo local de desarrollo)."""

    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.override = override_settings(AWS_S3_BUCKET='', PRIVATE_STORAGE_ROOT=self._tmp.name)
        self.override.enable()
        self.addCleanup(self.override.disable)

        self.user = User.objects.create_user(
            email='local@test.com',
            password='Secreta123!',
            name='Ana Local',
            phone='3001234567',
            position='Jefe',
        )
        self.admin = User.objects.create_superuser(
            email='admin-local@test.com',
            password='Secreta123!',
            name='Admin',
            phone='3000000000',
            position='Admin',
        )
        self.course = Course.objects.create(slug='curso-local', titulo_es='Curso Local')
        self.module = Module.objects.create(course=self.course, slug='unico', titulo_es='Único')
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.enrollment.activate()

    def _aprobar_desde_admin(self):
        self.client.force_login(User.objects.get(email='admin-local@test.com'))
        row = ModuleCompletion.objects.get(enrollment=self.enrollment, module=self.module)
        response = self.client.post(
            reverse('admin:enrollment_modulecompletion_changelist'),
            {'action': 'aprobar', '_selected_action': [row.pk]},
        )
        self.client.logout()
        return response

    def test_aprobar_ultimo_modulo_desde_admin_crea_certificado_local(self):
        from pathlib import Path
        response = self._aprobar_desde_admin()
        self.assertEqual(response.status_code, 302)
        certificate = Certificate.objects.get(enrollment=self.enrollment)
        self.assertTrue((Path(self._tmp.name) / certificate.s3_key).is_file())

    def test_descargar_certificado_local_devuelve_pdf(self):
        self._aprobar_desde_admin()
        self.client.force_login(User.objects.get(email='local@test.com'))
        response = self.client.get(
            reverse('curso:certificate_download', kwargs={'course_slug': self.course.slug})
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn('attachment', response['Content-Disposition'])
        text = PdfReader(BytesIO(b''.join(response.streaming_content))).pages[0].extract_text()
        self.assertIn('Ana Local', text)

    def _pdf_resource(self, pdf_ref):
        resource = Resource.objects.create(
            module=self.module,
            tipo=Resource.Tipo.PDF,
            titulo_es='Guía',
            pdf_ref=pdf_ref,
        )
        return reverse(
            'curso:pdf_download',
            kwargs={
                'course_slug': self.course.slug,
                'module_slug': self.module.slug,
                'resource_id': resource.pk,
            },
        )

    def test_descargar_pdf_local_lleva_marca_de_agua(self):
        from apps.documents.storage import save_private
        save_private('pdfs/curso-local/unico/guia.pdf', _minimal_pdf_bytes())
        url = self._pdf_resource('pdfs/curso-local/unico/guia.pdf')

        self.client.force_login(User.objects.get(email='local@test.com'))
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        reader = PdfReader(BytesIO(b''.join(response.streaming_content)))
        for page in reader.pages:
            text = page.extract_text() or ''
            self.assertIn('Ana Local', text)
            self.assertIn('local@test.com', text)
            self.assertIn(timezone.localtime().strftime('%Y-%m-%d'), text)

    def test_pdf_local_no_guarda_copia_marcada(self):
        from pathlib import Path
        from apps.documents.storage import save_private
        save_private('pdfs/curso-local/unico/guia.pdf', _minimal_pdf_bytes())
        url = self._pdf_resource('pdfs/curso-local/unico/guia.pdf')
        self.client.force_login(User.objects.get(email='local@test.com'))
        self.client.get(url)
        self.assertFalse((Path(self._tmp.name) / 'tmp').exists())

    def test_pdf_ref_fuera_del_almacenamiento_responde_404(self):
        url = self._pdf_resource('../../core/settings.py')
        self.client.force_login(User.objects.get(email='local@test.com'))
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)


class CertificateDownloadLimitTests(TestCase):
    """SPEC 09 · paso 6: límite de 24 horas y descarga desde Mi cuenta."""

    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.override = override_settings(AWS_S3_BUCKET='', PRIVATE_STORAGE_ROOT=self._tmp.name)
        self.override.enable()
        self.addCleanup(self.override.disable)

        self.user = User.objects.create_user(
            email='limite@test.com',
            password='Secreta123!',
            name='Ana Limite',
            phone='3001234567',
            position='Jefe',
        )
        self.otro = User.objects.create_user(
            email='otro@test.com',
            password='Secreta123!',
            name='Otro Alumno',
            phone='3007654321',
            position='Jefe',
        )
        self.course = Course.objects.create(
            slug='curso-limite', titulo_es='Curso Límite', is_published=True,
        )
        self.module = Module.objects.create(
            course=self.course, slug='unico', order=1, titulo_es='Único', is_published=True,
        )
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.enrollment.activate()
        completion = ModuleCompletion.objects.get(enrollment=self.enrollment, module=self.module)
        completion.estado = ModuleCompletion.Estado.APROBADO
        completion.save()
        self.certificate = Certificate.objects.get(enrollment=self.enrollment)

        self.url_08 = reverse('curso:certificate_download', kwargs={'course_slug': self.course.slug})
        self.url_08_pantalla = reverse('curso:module_list', kwargs={'course_slug': self.course.slug})
        self.url_cuenta = reverse(
            'accounts:certificate_download', kwargs={'codigo': self.certificate.codigo},
        )
        self.url_perfil = reverse('accounts:profile')

    def _login(self, email='limite@test.com'):
        self.client.force_login(User.objects.get(email=email))

    def _mensajes(self, response):
        return [str(m) for m in response.wsgi_request._messages]

    def _es_pdf(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn('curso-limite.pdf', response['Content-Disposition'])

    # Modelo

    def test_puede_descargar_y_proxima_descarga(self):
        from datetime import timedelta
        self.assertTrue(self.certificate.puede_descargar())
        self.assertIsNone(self.certificate.proxima_descarga())
        ahora = timezone.now()
        self.certificate.ultima_descarga = ahora
        self.assertEqual(self.certificate.proxima_descarga(), ahora + timedelta(hours=24))
        self.assertFalse(self.certificate.puede_descargar(ahora + timedelta(hours=23, minutes=59)))
        self.assertTrue(self.certificate.puede_descargar(ahora + timedelta(hours=24)))

    # Pantalla 08

    def test_primera_descarga_desde_la_08_entrega_pdf_y_fija_ultima_descarga(self):
        self._login()
        antes = timezone.now()
        response = self.client.get(self.url_08)
        self._es_pdf(response)
        self.certificate.refresh_from_db()
        self.assertIsNotNone(self.certificate.ultima_descarga)
        self.assertGreaterEqual(self.certificate.ultima_descarga, antes)

    def test_segunda_descarga_antes_de_24_horas_redirige_a_la_08_con_aviso(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        # 2026-12-19 20:30 UTC = 15:30 en Bogotá; se puede volver el 20 a las 15:30.
        Certificate.objects.filter(pk=self.certificate.pk).update(
            ultima_descarga=datetime(2026, 12, 19, 20, 30, tzinfo=ZoneInfo('UTC')),
        )
        self._login()
        with patch('django.utils.timezone.now', return_value=datetime(2026, 12, 20, 1, 0, tzinfo=ZoneInfo('UTC'))):
            response = self.client.get(self.url_08)
        self.assertRedirects(response, self.url_08_pantalla, fetch_redirect_response=False)
        self.assertIn(
            'Ya descargaste este certificado. Podrás volver a descargarlo a partir del '
            '20 de diciembre de 2026 a las 15:30.',
            self._mensajes(response),
        )

    def test_pasadas_24_horas_se_vuelve_a_descargar(self):
        from datetime import timedelta
        hace = timezone.now() - timedelta(hours=25)
        Certificate.objects.filter(pk=self.certificate.pk).update(ultima_descarga=hace)
        self._login()
        self._es_pdf(self.client.get(self.url_08))
        self.certificate.refresh_from_db()
        self.assertGreater(self.certificate.ultima_descarga, hace)

    # Mi cuenta

    def test_mi_cuenta_descarga_con_la_matricula_caducada(self):
        from datetime import timedelta
        Enrollment.objects.filter(pk=self.enrollment.pk).update(
            expiration_date=timezone.now() - timedelta(days=1),
        )
        self._login()
        self._es_pdf(self.client.get(self.url_cuenta))

    def test_mi_cuenta_descarga_con_el_curso_eliminado(self):
        Enrollment.objects.filter(pk=self.enrollment.pk).update(active_access=False)
        self.course.delete()
        self.assertTrue(Course.all_objects.get(pk=self.course.pk).is_deleted)
        self._login()
        self._es_pdf(self.client.get(self.url_cuenta))

    def test_mi_cuenta_codigo_ajeno_da_404(self):
        self._login('otro@test.com')
        self.assertEqual(self.client.get(self.url_cuenta).status_code, 404)

    def test_mi_cuenta_certificado_eliminado_da_404(self):
        self.certificate.delete()
        self._login()
        self.assertEqual(self.client.get(self.url_cuenta).status_code, 404)

    def test_mi_cuenta_sin_sesion_redirige_al_login(self):
        response = self.client.get(self.url_cuenta)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse('accounts:login')))

    def test_mi_cuenta_aplica_el_limite_y_redirige_a_mi_cuenta(self):
        self._login()
        self._es_pdf(self.client.get(self.url_cuenta))
        response = self.client.get(self.url_cuenta)
        self.assertRedirects(response, self.url_perfil, fetch_redirect_response=False)
        self.assertTrue(
            any(m.startswith('Ya descargaste este certificado.') for m in self._mensajes(response))
        )

    def test_el_contador_es_el_mismo_en_la_08_y_en_mi_cuenta(self):
        self._login()
        self._es_pdf(self.client.get(self.url_08))
        response = self.client.get(self.url_cuenta)
        self.assertRedirects(response, self.url_perfil, fetch_redirect_response=False)

        Certificate.objects.filter(pk=self.certificate.pk).update(ultima_descarga=None)
        self._es_pdf(self.client.get(self.url_cuenta))
        response = self.client.get(self.url_08)
        self.assertRedirects(response, self.url_08_pantalla, fetch_redirect_response=False)

    @patch('apps.documents.services.presigned_download_url', return_value='https://signed.example/cert.pdf')
    def test_con_s3_la_url_prefirmada_cuenta_como_descarga(self, _mock):
        self._login()
        with override_settings(AWS_S3_BUCKET='test-bucket'):
            response = self.client.get(self.url_cuenta)
            self.assertEqual(response.status_code, 302)
            self.assertEqual(response.url, 'https://signed.example/cert.pdf')
            self.certificate.refresh_from_db()
            self.assertIsNotNone(self.certificate.ultima_descarga)

            response = self.client.get(self.url_08)
            self.assertRedirects(response, self.url_08_pantalla, fetch_redirect_response=False)

    def test_si_falla_la_entrega_no_cuenta_como_descarga(self):
        self._login()
        with override_settings(AWS_S3_BUCKET='test-bucket'), patch(
            'apps.documents.services.presigned_download_url', side_effect=RuntimeError('S3 caído'),
        ):
            with self.assertRaises(RuntimeError):
                self.client.get(self.url_cuenta)
        self.certificate.refresh_from_db()
        self.assertIsNone(self.certificate.ultima_descarga)


# SPEC 12 · paso 1: modelo SubidaPendiente y su admin.

from apps.documents.models import SubidaPendiente


def _crear_admin():
    return User.objects.create_superuser(
        email='admin@test.com',
        password='Secreta123!',
        name='Admin',
        phone='3000000000',
        position='Admin',
    )


def _crear_subida(key='certificates/1/abc.pdf', **kwargs):
    datos = {
        'key': key,
        'destino': SubidaPendiente.Destino.PRIVADO,
        'content_type': 'application/pdf',
    }
    datos.update(kwargs)
    return SubidaPendiente.objects.create(**datos)


class SubidaPendienteModelTests(TestCase):
    def test_esta_pendiente_con_pendiente_y_agotada(self):
        _crear_subida('a.pdf', estado=SubidaPendiente.Estado.PENDIENTE)
        _crear_subida('b.pdf', estado=SubidaPendiente.Estado.AGOTADA)
        self.assertTrue(SubidaPendiente.esta_pendiente('a.pdf'))
        self.assertTrue(SubidaPendiente.esta_pendiente('b.pdf'))

    def test_no_esta_pendiente_si_subida_o_sin_fila(self):
        _crear_subida('c.pdf', estado=SubidaPendiente.Estado.SUBIDA)
        self.assertFalse(SubidaPendiente.esta_pendiente('c.pdf'))
        self.assertFalse(SubidaPendiente.esta_pendiente('no-existe.pdf'))


class SubidaPendienteAdminTests(TestCase):
    def setUp(self):
        self.client.force_login(_crear_admin())

    def test_no_permite_anadir(self):
        response = self.client.get(reverse('admin:documents_subidapendiente_add'))
        self.assertEqual(response.status_code, 403)

    def test_no_permite_eliminar_pendiente_ni_agotada(self):
        for estado in (SubidaPendiente.Estado.PENDIENTE, SubidaPendiente.Estado.AGOTADA):
            subida = _crear_subida(f'{estado}.pdf', estado=estado)
            url = reverse('admin:documents_subidapendiente_delete', args=[subida.pk])
            self.assertEqual(self.client.post(url, {'post': 'yes'}).status_code, 403)
            self.assertTrue(SubidaPendiente.objects.filter(pk=subida.pk).exists())

    def test_permite_eliminar_subida(self):
        subida = _crear_subida(estado=SubidaPendiente.Estado.SUBIDA)
        url = reverse('admin:documents_subidapendiente_delete', args=[subida.pk])
        self.client.post(url, {'post': 'yes'})
        self.assertFalse(SubidaPendiente.objects.filter(pk=subida.pk).exists())

    def test_sin_borrado_masivo(self):
        _crear_subida()
        response = self.client.get(reverse('admin:documents_subidapendiente_changelist'))
        acciones = [nombre for nombre, _ in response.context['action_form'].fields['action'].choices]
        self.assertNotIn('delete_selected', acciones)
        self.assertIn('reintentar_ahora', acciones)

    def test_solo_campos_de_la_tabla_y_todos_de_solo_lectura(self):
        subida = _crear_subida()
        url = reverse('admin:documents_subidapendiente_change', args=[subida.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        adminform = response.context['adminform']
        self.assertEqual(list(adminform.form.fields), [])
        self.assertEqual(
            list(adminform.readonly_fields),
            ['key', 'destino', 'content_type', 'estado', 'intentos', 'ultimo_error',
             'creada', 'ultimo_intento', 'subida_en'],
        )


# SPEC 12 · paso 2: respaldo local y reintentos de los PDF privados.

from pathlib import Path
from unittest.mock import MagicMock

from botocore.exceptions import ClientError
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.documents.models import MAX_INTENTOS


def _error_s3(operacion='PutObject'):
    return ClientError({'Error': {'Code': '503', 'Message': 'S3 caído'}}, operacion)


def _cliente_s3_caido():
    cliente = MagicMock()
    cliente.put_object.side_effect = _error_s3()
    cliente.get_object.side_effect = _error_s3('GetObject')
    return cliente


class _ConBucketYCarpetaTemporal(TestCase):
    """Bucket configurado y PRIVATE_STORAGE_ROOT en una carpeta temporal."""

    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raiz = Path(self._tmp.name)
        override = override_settings(AWS_S3_BUCKET='test-bucket', PRIVATE_STORAGE_ROOT=self._tmp.name)
        override.enable()
        self.addCleanup(override.disable)

    def _usar_s3(self, cliente):
        patcher = patch('apps.documents.services.s3_client', return_value=cliente)
        patcher.start()
        self.addCleanup(patcher.stop)
        return cliente

    def _pendiente_con_copia(self, key='certificates/1/abc.pdf', datos=b'%PDF-copia', **kwargs):
        (self.raiz / key).parent.mkdir(parents=True, exist_ok=True)
        (self.raiz / key).write_bytes(datos)
        return _crear_subida(key, **kwargs)


class SavePrivateConS3CaidoTests(_ConBucketYCarpetaTemporal):
    def test_si_put_object_falla_queda_copia_local_y_subida_pendiente(self):
        from apps.documents.storage import save_private
        self._usar_s3(_cliente_s3_caido())

        with self.assertLogs('apps.documents.storage', level='WARNING'):
            key = save_private('certificates/1/abc.pdf', b'%PDF-prueba')

        self.assertEqual(key, 'certificates/1/abc.pdf')
        self.assertEqual((self.raiz / key).read_bytes(), b'%PDF-prueba')
        subida = SubidaPendiente.objects.get(key=key)
        self.assertEqual(subida.destino, SubidaPendiente.Destino.PRIVADO)
        self.assertEqual(subida.content_type, 'application/pdf')
        self.assertEqual(subida.estado, SubidaPendiente.Estado.PENDIENTE)
        self.assertEqual(subida.intentos, 0)
        self.assertIn('S3 caído', subida.ultimo_error)

    def test_si_s3_funciona_no_hay_copia_local_ni_subida_pendiente(self):
        from apps.documents.storage import save_private
        cliente = self._usar_s3(MagicMock())
        save_private('certificates/1/abc.pdf', b'%PDF-prueba')
        cliente.put_object.assert_called_once()
        self.assertFalse((self.raiz / 'certificates').exists())
        self.assertFalse(SubidaPendiente.objects.exists())

    def test_read_private_lee_la_copia_local_de_una_key_pendiente(self):
        from apps.documents.storage import read_private
        cliente = self._usar_s3(_cliente_s3_caido())
        self._pendiente_con_copia(datos=b'%PDF-local')
        self.assertEqual(read_private('certificates/1/abc.pdf'), b'%PDF-local')
        cliente.get_object.assert_not_called()

    def test_certificado_se_emite_aunque_s3_falle_y_se_lee_de_la_copia_local(self):
        from apps.documents.storage import read_private
        self._usar_s3(_cliente_s3_caido())
        user = User.objects.create_user(
            email='cert-caido@test.com', password='Secreta123!', name='Ana Caída',
            phone='3001234567', position='Jefe',
        )
        course = Course.objects.create(slug='curso-caido', titulo_es='Curso Caído')
        Module.objects.create(course=course, slug='unico', order=1, titulo_es='Único')
        enrollment = Enrollment.objects.create(user=user, course=course)
        enrollment.activate()
        ModuleCompletion.objects.filter(enrollment=enrollment).update(
            estado=ModuleCompletion.Estado.APROBADO,
        )

        with self.assertLogs('apps.documents.storage', level='WARNING'):
            certificate = enrollment.issue_certificate_if_ready()

        self.assertIsNotNone(certificate)
        self.assertTrue(SubidaPendiente.esta_pendiente(certificate.s3_key))
        texto = PdfReader(BytesIO(read_private(certificate.s3_key))).pages[0].extract_text()
        self.assertIn('Ana Caída', texto)


class ReintentarSubidasS3Tests(_ConBucketYCarpetaTemporal):
    def _ejecutar(self, *args):
        from io import StringIO
        salida = StringIO()
        call_command('reintentar_subidas_s3', *args, stdout=salida, stderr=StringIO())
        return salida.getvalue()

    def test_sube_la_pendiente_la_marca_subida_y_borra_la_copia_local(self):
        cliente = self._usar_s3(MagicMock())
        subida = self._pendiente_con_copia(datos=b'%PDF-copia')

        salida = self._ejecutar()

        cliente.put_object.assert_called_once_with(
            Bucket='test-bucket', Key=subida.key, Body=b'%PDF-copia',
            ContentType='application/pdf', ServerSideEncryption='AES256',
        )
        subida.refresh_from_db()
        self.assertEqual(subida.estado, SubidaPendiente.Estado.SUBIDA)
        self.assertEqual(subida.intentos, 1)
        self.assertIsNotNone(subida.subida_en)
        self.assertFalse((self.raiz / subida.key).exists())
        self.assertIn('Subidas: 1. Fallidas: 0. Agotadas: 0.', salida)

    def test_un_fallo_suma_un_intento_sigue_pendiente_y_termina_con_codigo_1(self):
        self._usar_s3(_cliente_s3_caido())
        subida = self._pendiente_con_copia()
        with self.assertRaises(CommandError):
            self._ejecutar()
        subida.refresh_from_db()
        self.assertEqual(subida.estado, SubidaPendiente.Estado.PENDIENTE)
        self.assertEqual(subida.intentos, 1)
        self.assertIsNotNone(subida.ultimo_intento)
        self.assertIn('S3 caído', subida.ultimo_error)
        self.assertTrue((self.raiz / subida.key).exists())

    def test_al_vigesimo_fallo_pasa_a_agotada_con_error_en_el_log_y_codigo_1(self):
        self._usar_s3(_cliente_s3_caido())
        subida = self._pendiente_con_copia(intentos=MAX_INTENTOS - 1)
        with self.assertLogs('apps.documents.management.commands.reintentar_subidas_s3', level='ERROR') as logs:
            with self.assertRaises(CommandError):
                self._ejecutar()
        subida.refresh_from_db()
        self.assertEqual(subida.intentos, MAX_INTENTOS)
        self.assertEqual(subida.estado, SubidaPendiente.Estado.AGOTADA)
        self.assertIn(subida.key, '\n'.join(logs.output))

    def test_una_agotada_no_se_reintenta_sola_y_el_comando_termina_con_codigo_1(self):
        cliente = self._usar_s3(MagicMock())
        subida = self._pendiente_con_copia(estado=SubidaPendiente.Estado.AGOTADA, intentos=MAX_INTENTOS)
        with self.assertRaises(CommandError):
            self._ejecutar()
        cliente.put_object.assert_not_called()
        subida.refresh_from_db()
        self.assertEqual(subida.estado, SubidaPendiente.Estado.AGOTADA)
        self.assertEqual(subida.intentos, MAX_INTENTOS)

    def test_sin_bucket_termina_con_codigo_0_sin_hacer_nada(self):
        cliente = self._usar_s3(MagicMock())
        subida = self._pendiente_con_copia()
        with override_settings(AWS_S3_BUCKET=''):
            salida = self._ejecutar()
        self.assertIn('Sin bucket configurado: nada que reintentar.', salida)
        cliente.put_object.assert_not_called()
        subida.refresh_from_db()
        self.assertEqual(subida.estado, SubidaPendiente.Estado.PENDIENTE)
        self.assertEqual(subida.intentos, 0)

    def test_dry_run_no_cambia_nada(self):
        cliente = self._usar_s3(MagicMock())
        subida = self._pendiente_con_copia()
        salida = self._ejecutar('--dry-run')
        self.assertIn(subida.key, salida)
        cliente.put_object.assert_not_called()
        subida.refresh_from_db()
        self.assertEqual(subida.estado, SubidaPendiente.Estado.PENDIENTE)
        self.assertEqual(subida.intentos, 0)
        self.assertIsNone(subida.ultimo_intento)
        self.assertTrue((self.raiz / subida.key).exists())

    def test_si_falta_la_copia_local_pasa_a_agotada(self):
        cliente = self._usar_s3(MagicMock())
        subida = _crear_subida('certificates/1/sin-copia.pdf')
        with self.assertLogs('apps.documents.management.commands.reintentar_subidas_s3', level='ERROR'):
            with self.assertRaises(CommandError):
                self._ejecutar()
        cliente.put_object.assert_not_called()
        subida.refresh_from_db()
        self.assertEqual(subida.estado, SubidaPendiente.Estado.AGOTADA)
        self.assertEqual(subida.ultimo_error, 'Falta la copia local.')

    def test_sin_pendientes_termina_con_codigo_0(self):
        self._usar_s3(MagicMock())
        _crear_subida(estado=SubidaPendiente.Estado.SUBIDA)
        self.assertIn('Subidas: 0. Fallidas: 0. Agotadas: 0.', self._ejecutar())


class ReintentarAhoraAdminTests(_ConBucketYCarpetaTemporal):
    def setUp(self):
        super().setUp()
        self.client.force_login(_crear_admin())

    def _reintentar(self, subida):
        return self.client.post(
            reverse('admin:documents_subidapendiente_changelist'),
            {'action': 'reintentar_ahora', '_selected_action': [subida.pk]},
        )

    def test_sube_una_agotada(self):
        cliente = self._usar_s3(MagicMock())
        subida = self._pendiente_con_copia(estado=SubidaPendiente.Estado.AGOTADA, intentos=MAX_INTENTOS)
        self._reintentar(subida)
        cliente.put_object.assert_called_once()
        subida.refresh_from_db()
        self.assertEqual(subida.estado, SubidaPendiente.Estado.SUBIDA)
        self.assertIsNotNone(subida.subida_en)
        self.assertFalse((self.raiz / subida.key).exists())

    def test_si_falla_la_deja_pendiente_con_0_intentos(self):
        self._usar_s3(_cliente_s3_caido())
        subida = self._pendiente_con_copia(estado=SubidaPendiente.Estado.AGOTADA, intentos=MAX_INTENTOS)
        self._reintentar(subida)
        subida.refresh_from_db()
        self.assertEqual(subida.estado, SubidaPendiente.Estado.PENDIENTE)
        self.assertEqual(subida.intentos, 0)
        self.assertIn('S3 caído', subida.ultimo_error)
        self.assertTrue((self.raiz / subida.key).exists())

    def test_si_falta_la_copia_local_queda_agotada(self):
        self._usar_s3(MagicMock())
        subida = _crear_subida('certificates/1/sin-copia.pdf')
        self._reintentar(subida)
        subida.refresh_from_db()
        self.assertEqual(subida.estado, SubidaPendiente.Estado.AGOTADA)
        self.assertEqual(subida.ultimo_error, 'Falta la copia local.')


# SPEC 12 · paso 3: entrega con S3 caído.

class EntregaConS3CaidoTests(_ConBucketYCarpetaTemporal):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user(
            email='caido@test.com', password='Secreta123!', name='Ana Caída',
            phone='3001234567', position='Jefe',
        )
        self.course = Course.objects.create(slug='curso-caido', titulo_es='Curso Caído', is_published=True)
        self.module = Module.objects.create(
            course=self.course, slug='unico', order=1, titulo_es='Único', is_published=True,
        )
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.enrollment.activate()
        self.client.force_login(self.user)

    def test_certificado_pendiente_se_entrega_como_archivo_y_respeta_el_limite(self):
        cliente = self._usar_s3(_cliente_s3_caido())
        with self.assertLogs('apps.documents.storage', level='WARNING'):
            ModuleCompletion.objects.filter(enrollment=self.enrollment).update(
                estado=ModuleCompletion.Estado.APROBADO,
            )
            certificate = self.enrollment.issue_certificate_if_ready()
        self.assertTrue(SubidaPendiente.esta_pendiente(certificate.s3_key))
        url = reverse('curso:certificate_download', kwargs={'course_slug': self.course.slug})

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn('attachment', response['Content-Disposition'])
        texto = PdfReader(BytesIO(b''.join(response.streaming_content))).pages[0].extract_text()
        self.assertIn('Ana Caída', texto)
        cliente.generate_presigned_url.assert_not_called()
        certificate.refresh_from_db()
        self.assertIsNotNone(certificate.ultima_descarga)

        # Segunda descarga antes de 24 horas: vuelve a la pantalla 08, sin archivo.
        segunda = self.client.get(url)
        self.assertRedirects(
            segunda,
            reverse('curso:module_list', kwargs={'course_slug': self.course.slug}),
            fetch_redirect_response=False,
        )

    def test_si_falla_la_copia_marcada_se_entrega_el_pdf_marcado_sin_subida_pendiente(self):
        cliente = self._usar_s3(MagicMock())
        cliente.get_object.return_value = {'Body': BytesIO(_minimal_pdf_bytes())}
        cliente.put_object.side_effect = _error_s3()
        resource = Resource.objects.create(
            module=self.module, tipo=Resource.Tipo.PDF, order=1, titulo_es='Guía',
            pdf_ref='pdfs/curso-caido/unico/guia.pdf', is_published=True,
        )
        url = reverse('curso:pdf_download', kwargs={
            'course_slug': self.course.slug, 'module_slug': self.module.slug, 'resource_id': resource.pk,
        })

        with self.assertLogs('apps.documents.views', level='WARNING'):
            response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn('attachment', response['Content-Disposition'])
        reader = PdfReader(BytesIO(b''.join(response.streaming_content)))
        for page in reader.pages:
            self.assertIn('caido@test.com', page.extract_text() or '')
        cliente.put_object.assert_called_once()
        self.assertFalse(SubidaPendiente.objects.exists())
        self.assertFalse((self.raiz / 'tmp').exists())

    def test_pdf_base_pendiente_se_lee_de_la_copia_local(self):
        cliente = self._usar_s3(MagicMock())
        cliente.generate_presigned_url.return_value = 'https://signed.example/marcado.pdf'
        key = 'pdfs/curso-caido/unico/guia.pdf'
        self._pendiente_con_copia(key, datos=_minimal_pdf_bytes())
        resource = Resource.objects.create(
            module=self.module, tipo=Resource.Tipo.PDF, order=1, titulo_es='Guía',
            pdf_ref=key, is_published=True,
        )
        url = reverse('curso:pdf_download', kwargs={
            'course_slug': self.course.slug, 'module_slug': self.module.slug, 'resource_id': resource.pk,
        })

        response = self.client.get(url)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, 'https://signed.example/marcado.pdf')
        cliente.get_object.assert_not_called()
        marcado = cliente.put_object.call_args.kwargs['Body']
        self.assertIn('caido@test.com', PdfReader(BytesIO(marcado)).pages[0].extract_text())
