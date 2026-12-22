import logging
from io import BytesIO

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import SuspiciousFileOperation
from django.http import FileResponse, Http404, HttpResponseRedirect
from django.shortcuts import redirect
from django.views import View
from django.utils.text import slugify

from apps.catalog.i18n import get_content_language
from apps.catalog.models import Resource
from apps.documents.services import (
    entregar_certificado,
    is_s3_pdf_key,
    issue_watermarked_download,
    marcar_pdf,
    mensaje_limite_descarga,
    watermark_pdf,
)
from apps.documents.storage import ERRORES_S3, read_private, use_local_storage
from apps.enrollment.mixins import CourseEnrollmentRequiredMixin
from apps.enrollment.models import Certificate

logger = logging.getLogger(__name__)


def _pdf_attachment(pdf_bytes, filename):
    return FileResponse(
        BytesIO(pdf_bytes),
        as_attachment=True,
        filename=filename,
        content_type='application/pdf',
    )


class PdfDownloadView(CourseEnrollmentRequiredMixin, View):
    def get(self, request, course_slug, module_slug, resource_id):
        qs = Resource.objects.filter(
            pk=resource_id,
            tipo=Resource.Tipo.PDF,
            module__course=self.course,
            module__slug=module_slug,
        )
        if not (request.user.is_staff or request.user.is_superuser):
            qs = qs.filter(is_published=True, module__is_published=True)

        resource = qs.first()
        if resource is None or not is_s3_pdf_key(resource.pdf_ref):
            raise Http404

        lang = get_content_language(request.user)
        parts = [
            resource.localized_titulo(lang),
            self.course.localized_titulo(lang),
            resource.module.localized_titulo(lang),
        ]
        stem = '-'.join(slugify(part) for part in parts if part)
        filename = f'{stem or "recurso"}.pdf'

        if use_local_storage():
            # Modo local (solo desarrollo): se marca y se entrega sin guardar copia.
            try:
                base = read_private(resource.pdf_ref)
            except SuspiciousFileOperation:
                raise Http404
            marked = watermark_pdf(base, request.user.name, request.user.email)
            return _pdf_attachment(marked, filename)

        marked = marcar_pdf(resource.pdf_ref, request.user)
        try:
            url = issue_watermarked_download(
                marked,
                user=request.user,
                resource_id=resource.id,
                filename=filename,
            )
        except ERRORES_S3 as exc:
            # SPEC 12: la copia temporal no se reintenta; el PDF marcado ya está en memoria.
            logger.warning(
                'S3 no disponible al guardar la copia con marca de agua del recurso %s; '
                'se entrega en la respuesta (%s).', resource.id, exc,
            )
            return _pdf_attachment(marked, filename)
        return HttpResponseRedirect(url)

def _nombre_certificado(user, course):
    lang = get_content_language(user)
    return f'{slugify(course.localized_titulo(lang)) or "certificado"}.pdf'


class CertificateDownloadView(CourseEnrollmentRequiredMixin, View):
    """Pantalla 08: descarga (y primera emisión) del certificado del curso."""

    def _volver(self):
        return redirect('curso:module_list', course_slug=self.course.slug)

    def _not_available(self, request):
        # SPEC 06b: en vez de un 403, vuelve a la pantalla 08, que explica qué falta.
        messages.warning(request, 'El certificado aún no está disponible.')
        return self._volver()

    def get(self, request, course_slug):
        enrollment = self.enrollment
        allowed = (
            enrollment is not None
            and enrollment.is_in_effect()
            and enrollment.all_modules_approved()
        )
        if not allowed:
            return self._not_available(request)

        certificate = enrollment.issue_certificate_if_ready()
        if certificate is None or not certificate.s3_key:
            return self._not_available(request)

        # SPEC 09: como máximo una descarga cada 24 horas.
        if not certificate.puede_descargar():
            messages.info(request, mensaje_limite_descarga(certificate))
            return self._volver()

        response = entregar_certificado(certificate, _nombre_certificado(request.user, self.course))
        if response is None:
            messages.info(request, mensaje_limite_descarga(certificate))
            return self._volver()
        return response


class MiCertificadoDownloadView(LoginRequiredMixin, View):
    """
    SPEC 09 · Mi cuenta: descarga de un certificado propio por su código.

    No exige matrícula vigente ni curso activo: el certificado sigue siendo del
    alumno aunque la matrícula caduque o el curso se elimine.
    """

    def get(self, request, codigo):
        # Los joins no aplican el gestor por defecto: la matrícula y el curso
        # pueden estar eliminados.
        certificate = (
            Certificate.objects
            .select_related('enrollment__course')
            .filter(codigo=codigo, enrollment__user=request.user)
            .first()
        )
        if certificate is None or not certificate.s3_key:
            raise Http404

        if not certificate.puede_descargar():
            messages.info(request, mensaje_limite_descarga(certificate))
            return redirect('accounts:profile')

        course = certificate.enrollment.course
        response = entregar_certificado(certificate, _nombre_certificado(request.user, course))
        if response is None:
            messages.info(request, mensaje_limite_descarga(certificate))
            return redirect('accounts:profile')
        return response
