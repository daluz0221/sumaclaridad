from io import BytesIO

from django.contrib import messages
from django.core.exceptions import SuspiciousFileOperation
from django.http import FileResponse, Http404, HttpResponseRedirect
from django.shortcuts import redirect
from django.views import View
from django.utils.text import slugify

from apps.catalog.i18n import get_content_language
from apps.catalog.models import Resource
from apps.documents.services import (
    is_s3_pdf_key,
    issue_watermarked_download,
    presigned_download_url,
    watermark_pdf,
)
from apps.documents.storage import read_private, use_local_storage
from apps.enrollment.mixins import CourseEnrollmentRequiredMixin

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

        url = issue_watermarked_download(
            base_key=resource.pdf_ref,
            user=request.user,
            resource_id=resource.id,
            filename=filename,
        )
        return HttpResponseRedirect(url)

class CertificateDownloadView(CourseEnrollmentRequiredMixin, View):
    def _not_available(self, request):
        # SPEC 06b: en vez de un 403, vuelve a la pantalla 08, que explica qué falta.
        messages.warning(request, 'El certificado aún no está disponible.')
        return redirect('curso:module_list', course_slug=self.course.slug)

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

        lang = get_content_language(request.user)
        filename = f'{slugify(self.course.localized_titulo(lang)) or "certificado"}.pdf'

        if use_local_storage():
            return _pdf_attachment(read_private(certificate.s3_key), filename)

        url = presigned_download_url(certificate.s3_key, filename)
        return HttpResponseRedirect(url)