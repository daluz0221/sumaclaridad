"""SPEC 12 · las imágenes subidas desde el admin se guardan como WebP."""
from io import BytesIO
from pathlib import PurePath

from django import forms
from django.core.files.base import ContentFile
from django.utils.text import slugify
from PIL import Image, ImageOps

IMAGEN_MAX_BYTES = 10 * 1024 * 1024
LADO_MAXIMO = 2000
CALIDAD_WEBP = 82
FORMATOS_ACEPTADOS = {'JPEG', 'PNG', 'WEBP'}

IMAGEN_DEMASIADO_GRANDE = 'La imagen supera los 10 MB.'
FORMATO_NO_ACEPTADO = 'Sube una imagen JPG, PNG o WebP.'


def _tiene_transparencia(imagen):
    if imagen.mode in ('RGBA', 'LA', 'PA'):
        return True
    return imagen.mode == 'P' and 'transparency' in imagen.info


def convertir_a_webp(archivo):
    """
    Devuelve un ContentFile WebP: orientación EXIF aplicada, lado mayor de
    LADO_MAXIMO px como mucho (nunca se amplía) y transparencia conservada.
    Un WebP animado se queda en su primer fotograma.
    """
    archivo.seek(0)
    with Image.open(archivo) as original:
        if original.format not in FORMATOS_ACEPTADOS:
            raise forms.ValidationError(FORMATO_NO_ACEPTADO, code='invalid_image')
        original.seek(0)
        imagen = ImageOps.exif_transpose(original)
        imagen.load()

    imagen = imagen.convert('RGBA' if _tiene_transparencia(imagen) else 'RGB')
    imagen.thumbnail((LADO_MAXIMO, LADO_MAXIMO))

    salida = BytesIO()
    imagen.save(salida, 'WEBP', quality=CALIDAD_WEBP)
    nombre = slugify(PurePath(archivo.name or '').stem) or 'imagen'
    return ContentFile(salida.getvalue(), name=f'{nombre}.webp')


class ImagenWebPField(forms.ImageField):
    """ImageField del admin que acepta JPG, PNG y WebP de hasta 10 MB y guarda un WebP."""

    default_error_messages = {
        'invalid_image': FORMATO_NO_ACEPTADO,
    }

    def to_python(self, data):
        if data not in self.empty_values and getattr(data, 'size', 0) > IMAGEN_MAX_BYTES:
            raise forms.ValidationError(IMAGEN_DEMASIADO_GRANDE, code='file_too_big')
        archivo = super().to_python(data)
        if archivo is None:
            return None
        return convertir_a_webp(archivo)
