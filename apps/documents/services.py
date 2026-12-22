import uuid
from datetime import timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

import boto3
from django.conf import settings
from django.db.models import Q
from django.http import FileResponse, HttpResponseRedirect
from django.utils import timezone
from django.utils.formats import date_format
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas

from apps.documents.storage import read_private, save_private, use_local_storage


def is_s3_pdf_key(value):
    if not value or value.startswith('pending://'):
        return False
    return True


def s3_client():
    kwargs = {'region_name': settings.AWS_S3_REGION}
    if settings.AWS_ACCESS_KEY_ID:
        kwargs['aws_access_key_id'] = settings.AWS_ACCESS_KEY_ID
        kwargs['aws_secret_access_key'] = settings.AWS_SECRET_ACCESS_KEY
    return boto3.client('s3', **kwargs)


def fetch_base_pdf(key):
    return read_private(key)


def watermark_pdf(source_bytes, name, email, when=None):

    when = when or timezone.localtime()
    stamp = f'{name} · {email} · {when.strftime("%Y-%m-%d")}'

    reader = PdfReader(BytesIO(source_bytes))
    writer = PdfWriter()

    for page in reader.pages:
        width = float(page.mediabox.width)
        height = float(page.mediabox.height)
        overlay_buf = BytesIO()
        c = canvas.Canvas(overlay_buf, pagesize=(width, height))
        c.setFillColorRGB(0.45, 0.45, 0.45)
        c.setFillAlpha(0.28)
        c.setFont('Helvetica', 9)
        c.drawString(18, 16, stamp)
        c.save()
        overlay_buf.seek(0)
        overlay = PdfReader(overlay_buf)
        page.merge_page(overlay.pages[0])
        writer.add_page(page)

    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def store_watermarked_pdf(pdf_bytes, user_id, resource_id):
    key = f'tmp/watermarked/{user_id}/{resource_id}/{uuid.uuid4().hex}.pdf'
    s3_client().put_object(
        Bucket=settings.AWS_S3_BUCKET,
        Key=key,
        Body=pdf_bytes,
        ContentType='application/pdf',
        ServerSideEncryption='AES256',
    )

    return key


def presigned_download_url(key, filename):
    return s3_client().generate_presigned_url(
        'get_object',
        Params={
            'Bucket': settings.AWS_S3_BUCKET,
            'Key': key,
            'ResponseContentDisposition': f'attachment; filename="{filename}"',
        },
        ExpiresIn=settings.AWS_S3_SIGNED_URL_TTL,
    )


def marcar_pdf(base_key, user):
    """PDF base (de S3 o de su copia local pendiente) con la marca de agua del alumno."""
    raw = fetch_base_pdf(base_key)
    return watermark_pdf(raw, user.name, user.email)


def issue_watermarked_download(marked, user, resource_id, filename):
    """
    Guarda en S3 la copia temporal ya marcada y devuelve su URL prefirmada.

    SPEC 12: va aparte de marcar_pdf para que la vista pueda capturar un fallo
    de S3 aquí y entregar el PDF marcado en la propia respuesta.
    """
    marked_key = store_watermarked_pdf(marked, user.id, resource_id)
    return presigned_download_url(marked_key, filename)


def render_certificate_pdf(name, course_title, codigo, idioma):
    idioma = idioma if idioma in ('es', 'en') else 'es'
    copy = {
        'es': {
            'title': 'Certificado',
            'line': 'Se certifica que',
            'completed': 'ha aprobado el curso',
            'code': 'Código',
        },
        'en': {
            'title': 'Certificate',
            'line': 'This certifies that',
            'completed': 'has completed the course',
            'code': 'Code',
        },
    }[idioma]
    buffer = BytesIO()
    c = canvas.Canvas(buffer)
    c.setFont('Helvetica-Bold', 22)
    c.drawString(72, 760, copy['title'])
    c.setFont('Helvetica', 12)
    c.drawString(72, 710, copy['line'])
    c.setFont('Helvetica-Bold', 14)
    c.drawString(72, 680, name or '')
    c.setFont('Helvetica', 12)
    c.drawString(72, 650, copy['completed'])
    c.setFont('Helvetica-Bold', 14)
    c.drawString(72, 620, course_title or '')
    c.setFont('Helvetica', 12)
    c.drawString(72, 560, f"{copy['code']}: {codigo}")
    c.showPage()
    c.save()
    return buffer.getvalue()


def store_certificate_pdf(pdf_bytes, enrollment_id, codigo):
    key = f'certificates/{enrollment_id}/{codigo}.pdf'
    return save_private(key, pdf_bytes)


# SPEC 09 · descarga del certificado con límite de 24 horas.

ZONA_BOGOTA = ZoneInfo('America/Bogota')
FORMATO_FECHA_HORA_LARGA = r'j \d\e F \d\e Y \a \l\a\s H:i'


def fecha_hora_larga(valor):
    """Fecha y hora en formato largo y en hora de Bogotá: «20 de diciembre de 2026 a las 15:30»."""
    return date_format(timezone.localtime(valor, ZONA_BOGOTA), FORMATO_FECHA_HORA_LARGA)


def mensaje_limite_descarga(certificate):
    return (
        'Ya descargaste este certificado. Podrás volver a descargarlo a partir del '
        f'{fecha_hora_larga(certificate.proxima_descarga())}.'
    )


def entregar_certificado(certificate, filename):
    """
    Entrega el PDF del certificado (local, o copia local pendiente de subir a S3)
    o redirige a su URL prefirmada (S3) y fija `ultima_descarga`. Lo comparten la pantalla 08 y Mi cuenta.

    `ultima_descarga` solo se actualiza si la entrega se preparó sin error, y con
    una actualización condicional: si otra petición descargó el certificado
    mientras tanto, devuelve None y la vista muestra el aviso del límite.
    """
    from apps.enrollment.models import HORAS_ENTRE_DESCARGAS, Certificate

    from apps.documents.models import SubidaPendiente

    # SPEC 12: un certificado pendiente de subir a S3 se entrega desde su copia local.
    if use_local_storage() or SubidaPendiente.esta_pendiente(certificate.s3_key):
        response = FileResponse(
            BytesIO(read_private(certificate.s3_key)),
            as_attachment=True,
            filename=filename,
            content_type='application/pdf',
        )
    else:
        response = HttpResponseRedirect(presigned_download_url(certificate.s3_key, filename))

    ahora = timezone.now()
    limite = ahora - timedelta(hours=HORAS_ENTRE_DESCARGAS)
    actualizados = (
        Certificate.objects
        .filter(pk=certificate.pk)
        .filter(Q(ultima_descarga__isnull=True) | Q(ultima_descarga__lte=limite))
        .update(ultima_descarga=ahora)
    )
    if not actualizados:
        certificate.refresh_from_db(fields=['ultima_descarga'])
        return None
    certificate.ultima_descarga = ahora
    return response
