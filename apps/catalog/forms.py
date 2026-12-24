"""SPEC 12 · PDF de módulo desde el admin."""
import uuid
from io import BytesIO
from pathlib import PurePath

from django import forms
from django.utils.text import slugify
from pypdf import PdfReader

from apps.documents.storage import save_private

from .models import Resource

PDF_MAX_BYTES = 20 * 1024 * 1024

SOLO_PDF_LLEVA_ARCHIVO = 'Solo los recursos de tipo PDF llevan archivo.'
PDF_DEMASIADO_GRANDE = 'El PDF supera los 20 MB.'
PDF_NO_VALIDO = 'El archivo no es un PDF válido.'
PDF_CON_CONTRASENA = 'El PDF tiene contraseña. Súbelo sin contraseña para poder ponerle la marca de agua.'


def key_pdf_modulo(module, nombre_original):
    """pdfs/<slug-curso>/<slug-modulo>/<uuid4 hex>-<nombre-original-en-slug>.pdf"""
    nombre = slugify(PurePath(nombre_original or '').stem) or 'documento'
    return f'pdfs/{module.course.slug}/{module.slug}/{uuid.uuid4().hex}-{nombre}.pdf'


class ResourceAdminForm(forms.ModelForm):
    """
    Sustituye pdf_ref por un campo de subida. El PDF se valida, se guarda con
    save_private (S3, o copia local pendiente si S3 falla) y su key va a pdf_ref.
    """

    archivo_pdf = forms.FileField(label='Archivo PDF', required=False)

    class Meta:
        model = Resource
        # SPEC 14: video_ref lo pone `actualizar_video` cuando el vídeo queda listo.
        exclude = ['pdf_ref', 'video_ref']

    def clean_archivo_pdf(self):
        archivo = self.cleaned_data.get('archivo_pdf')
        if not archivo:
            return archivo
        if archivo.size > PDF_MAX_BYTES:
            raise forms.ValidationError(PDF_DEMASIADO_GRANDE)

        archivo.seek(0)
        datos = archivo.read()
        if not datos.startswith(b'%PDF-'):
            raise forms.ValidationError(PDF_NO_VALIDO)
        try:
            reader = PdfReader(BytesIO(datos))
            cifrado = reader.is_encrypted
        except Exception:
            raise forms.ValidationError(PDF_NO_VALIDO)
        if cifrado:
            raise forms.ValidationError(PDF_CON_CONTRASENA)
        try:
            paginas = len(reader.pages)
        except Exception:
            paginas = 0
        if not paginas:
            raise forms.ValidationError(PDF_NO_VALIDO)

        self._pdf_bytes = datos
        return archivo

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('archivo_pdf') and cleaned.get('tipo') != Resource.Tipo.PDF:
            self.add_error('archivo_pdf', SOLO_PDF_LLEVA_ARCHIVO)
        return cleaned

    def save(self, commit=True):
        # Aquí ya se conoce el módulo, también en el inline de un módulo nuevo.
        archivo = self.cleaned_data.get('archivo_pdf')
        if archivo:
            key = key_pdf_modulo(self.instance.module, archivo.name)
            self.instance.pdf_ref = save_private(key, self._pdf_bytes)
        if self.instance.pk:
            # Un vídeo puede quedar listo mientras se guarda este formulario: no se pisa.
            self.instance.refresh_from_db(fields=['video_ref'])
        return super().save(commit=commit)
