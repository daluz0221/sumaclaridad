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
        self.client.login(email='alum@test.com', password='Secreta123!')
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)

    @override_settings(AWS_S3_BUCKET='test-bucket')
    @patch('apps.documents.views.issue_watermarked_download', return_value='https://signed.example/file.pdf')
    def test_matricula_vigente_redirige_a_url_firmada(self, _mock):
        enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        enrollment.activate()
        self.client.login(email='alum@test.com', password='Secreta123!')
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, 'https://signed.example/file.pdf')

    def test_pending_es_404(self):
        self.resource.pdf_ref = 'pending://bienvenida-pdf-1'
        self.resource.save(update_fields=['pdf_ref'])
        enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        enrollment.activate()
        self.client.login(email='alum@test.com', password='Secreta123!')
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
        self.client.login(email='cert-dl@test.com', password='Secreta123!')
        response = self.client.get(self.url)
        self.assertRedirects(
            response,
            reverse('curso:module_list', kwargs={'course_slug': self.course.slug}),
            fetch_redirect_response=False,
        )

    @override_settings(AWS_S3_BUCKET='test-bucket')
    @patch('apps.documents.views.presigned_download_url', return_value='https://signed.example/cert.pdf')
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
        self.client.login(email='cert-dl@test.com', password='Secreta123!')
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
        self.client.login(email='cert-dl@test.com', password='Secreta123!')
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
        self.client.login(email='admin-local@test.com', password='Secreta123!')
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
        self.client.login(email='local@test.com', password='Secreta123!')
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

        self.client.login(email='local@test.com', password='Secreta123!')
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
        self.client.login(email='local@test.com', password='Secreta123!')
        self.client.get(url)
        self.assertFalse((Path(self._tmp.name) / 'tmp').exists())

    def test_pdf_ref_fuera_del_almacenamiento_responde_404(self):
        url = self._pdf_resource('../../core/settings.py')
        self.client.login(email='local@test.com', password='Secreta123!')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)
