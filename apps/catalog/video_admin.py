"""SPEC 14 · vídeo de un recurso en el admin: estado, panel de subida y sus vistas JSON."""
import json
import logging
import time
from pathlib import PurePath

from django.conf import settings
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponseNotAllowed, JsonResponse
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.urls import path, reverse
from django.utils.html import format_html

from apps.media_video import bunny
from apps.media_video.models import (
    FIRMA_SUBIDA_TTL,
    VIDEO_EXTENSIONES,
    VIDEO_MAX_BYTES,
    Video,
)
from apps.media_video.services import actualizar_video, build_embed_url, is_bunny_video_id

from .models import Resource

logger = logging.getLogger(__name__)

GUARDA_ANTES = 'Guarda el recurso para poder subir el vídeo.'
SOLO_VIDEO = 'Solo los recursos de tipo Vídeo llevan vídeo.'
FALTA_BUNNY = 'Falta configurar Bunny (BUNNY_LIBRARY_ID y BUNNY_API_KEY).'
VIDEO_EXTENSION = 'Sube un vídeo MP4, MOV, MKV o WebM.'
VIDEO_GRANDE = 'El vídeo supera los 5 GB. Expórtalo en Full HD con menos calidad.'
VIDEO_VACIO = 'El archivo está vacío.'
BUNNY_NO_RESPONDE = 'No se pudo conectar con Bunny. Inténtalo de nuevo en unos minutos.'
SUBIDA_CORTADA = 'La subida se ha cortado. Vuelve a intentarlo.'
SUBIDA_CANCELADA = 'Subida cancelada.'
SERVIDOR_NO_RESPONDE = 'No se pudo conectar con la plataforma. Recarga la página e inténtalo de nuevo.'


def _ultimo_video(resource):
    return Video.objects.filter(resource=resource).order_by('-pk').first()


def _texto_en_curso(video):
    """Texto de un vídeo que aún no está en uso, o '' si no hay nada que contar."""
    if video.estado == Video.Estado.SUBIENDO:
        return 'Subiendo'
    if video.estado == Video.Estado.PROCESANDO:
        return f'Procesando ({video.progreso} %)'
    # El comando borra pronto en Bunny los fallidos: el motivo se sigue viendo después.
    fallido_y_borrado = (
        video.estado == Video.Estado.BORRADO and video.listo_en is None and video.ultimo_error
    )
    if video.estado == Video.Estado.ERROR or fallido_y_borrado:
        return f'Error: {video.ultimo_error.rstrip(".")}. Vuelve a subirlo.'
    return ''


def texto_estado(resource):
    """Estado del vídeo de un recurso guardado. No llama a Bunny."""
    ultimo = _ultimo_video(resource)
    en_uso = is_bunny_video_id(resource.video_ref)
    nuevo = ''
    if ultimo is not None and not (en_uso and ultimo.guid == resource.video_ref):
        nuevo = _texto_en_curso(ultimo)
    if not en_uso:
        return nuevo or 'Sin vídeo'

    texto = 'Vídeo listo'
    url = build_embed_url(resource.video_ref)
    if url:
        # Django manda `Referrer-Policy: same-origin`. Sin dominio de origen, Bunny responde 403.
        texto = format_html(
            '{} · <a href="{}" target="_blank" rel="noopener"'
            ' referrerpolicy="strict-origin-when-cross-origin">Ver vídeo</a>', texto, url,
        )
    if nuevo:
        texto = format_html('{} · Vídeo nuevo: {}', texto, nuevo[0].lower() + nuevo[1:])
    return texto


def texto_panel(resource):
    """Como `texto_estado`, con el aviso de que ya se puede cerrar la página."""
    texto = texto_estado(resource)
    ultimo = _ultimo_video(resource)
    if ultimo is None or ultimo.estado != Video.Estado.PROCESANDO:
        return texto
    aviso = f'Procesando en Bunny: {ultimo.progreso} %. Ya puedes cerrar esta página.'
    if is_bunny_video_id(resource.video_ref):
        return format_html('{}<br>{}', texto, aviso)
    return aviso


def _texto_boton(resource):
    return 'Reemplazar vídeo' if is_bunny_video_id(resource.video_ref) else 'Subir vídeo'


def _hay_en_curso(resource):
    return Video.objects.filter(resource=resource, estado__in=Video.EN_CURSO).exists()


def _url(nombre, *args):
    return reverse(f'admin:catalog_resource_video_{nombre}', args=args)


class EstadoVideoMixin:
    """Columna de solo lectura del inline del módulo."""

    @admin.display(description='vídeo')
    def estado_video(self, obj):
        if obj is None or not obj.pk:
            return 'Guarda para subir el vídeo'
        if obj.tipo != Resource.Tipo.VIDEO:
            return '—'
        return format_html(
            '{}<br><a href="{}" target="_blank" rel="noopener">{}</a>',
            texto_estado(obj),
            reverse('admin:catalog_resource_change', args=[obj.pk]),
            'Cambiar vídeo' if is_bunny_video_id(obj.video_ref) else 'Subir vídeo',
        )


class SubidaVideoMixin:
    """
    Panel y vistas de `ResourceAdmin`. El archivo va del navegador a Bunny por TUS, con
    una firma que solo sirve para ese vídeo. La API key no sale del servidor.
    """

    class Media:
        js = ('js/vendor/tus.min.js', 'js/video_admin.js')

    @admin.display(description='vídeo')
    def panel_video(self, obj):
        if obj is None or not obj.pk:
            return GUARDA_ANTES
        # El tipo guardado: si el formulario tiene errores, `obj` lleva el enviado.
        guardado = Resource.all_objects.get(pk=obj.pk)
        if guardado.tipo != Resource.Tipo.VIDEO:
            return SOLO_VIDEO
        if not bunny.esta_configurado():
            return format_html('{}<br>{}', texto_estado(guardado), FALTA_BUNNY)
        if guardado.deleted_at:
            return texto_estado(guardado)
        config = {
            'urls': {'crear': _url('crear', obj.pk), 'estado': _url('estado', obj.pk)},
            'extensiones': VIDEO_EXTENSIONES,
            'max_bytes': VIDEO_MAX_BYTES,
            'en_curso': _hay_en_curso(guardado),
            'mensajes': {
                'extension': VIDEO_EXTENSION,
                'grande': VIDEO_GRANDE,
                'vacio': VIDEO_VACIO,
                'cortada': SUBIDA_CORTADA,
                'cancelada': SUBIDA_CANCELADA,
                'servidor': SERVIDOR_NO_RESPONDE,
            },
        }
        return render_to_string('admin/catalog/panel_video.html', {
            'config': json.dumps(config),
            'estado': texto_panel(guardado),
            'boton': _texto_boton(guardado),
            'accept': ','.join(f'.{extension}' for extension in VIDEO_EXTENSIONES),
        })

    def get_urls(self):
        def vista(ruta, metodo, nombre):
            return path(
                f'<int:object_id>/video/{ruta}', self.admin_site.admin_view(metodo),
                name=f'catalog_resource_video_{nombre}',
            )

        return [
            vista('crear/', self.video_crear, 'crear'),
            vista('<int:video_id>/subido/', self.video_subido, 'subido'),
            vista('estado/', self.video_estado, 'estado'),
        ] + super().get_urls()

    def _recurso_de_video(self, request, object_id):
        """El recurso activo, o la respuesta de error que corresponda."""
        if request.method != 'POST':
            return None, HttpResponseNotAllowed(['POST'])
        resource = Resource.objects.select_related('module__course').filter(pk=object_id).first()
        if not self.has_change_permission(request, resource):
            raise PermissionDenied
        if resource is None:
            raise Http404
        if resource.tipo != Resource.Tipo.VIDEO:
            return None, JsonResponse({'error': SOLO_VIDEO}, status=400)
        return resource, None

    def video_crear(self, request, object_id):
        resource, error = self._recurso_de_video(request, object_id)
        if error:
            return error
        if not bunny.esta_configurado():
            return JsonResponse({'error': FALTA_BUNNY}, status=503)

        nombre = request.POST.get('nombre', '')
        try:
            tamano = int(request.POST.get('tamano', ''))
        except ValueError:
            tamano = 0
        problema = None
        if PurePath(nombre).suffix.lower().lstrip('.') not in VIDEO_EXTENSIONES:
            problema = VIDEO_EXTENSION
        elif tamano <= 0:
            problema = VIDEO_VACIO
        elif tamano > VIDEO_MAX_BYTES:
            problema = VIDEO_GRANDE
        if problema:
            return JsonResponse({'error': problema}, status=400)

        module = resource.module
        titulo = f'{module.course.titulo_es} / {module.titulo_es} / {resource.titulo_es}'
        try:
            guid = bunny.crear_video(titulo)
        except bunny.ErrorBunny as exc:
            logger.warning('No se pudo crear el vídeo del recurso %s: %s', resource.pk, exc)
            return JsonResponse({'error': BUNNY_NO_RESPONDE}, status=502)
        video = Video.objects.create(
            resource=resource, guid=guid, nombre_archivo=nombre[-255:], tamano=tamano,
            subido_por=request.user,
        )
        expira = int(time.time() + FIRMA_SUBIDA_TTL.total_seconds())
        return JsonResponse({
            'endpoint': bunny.URL_SUBIDA,
            'guid': guid,
            'libreria': settings.BUNNY_LIBRARY_ID,
            'firma': bunny.firmar_subida(guid, expira),
            'expira': expira,
            'titulo': titulo,
            'url_subido': _url('subido', resource.pk, video.pk),
        })

    def video_subido(self, request, object_id, video_id):
        resource, error = self._recurso_de_video(request, object_id)
        if error:
            return error
        video = get_object_or_404(Video, pk=video_id, resource=resource)
        Video.objects.filter(pk=video.pk, estado=Video.Estado.SUBIENDO).update(
            estado=Video.Estado.PROCESANDO,
        )
        return JsonResponse({'ok': True})

    def video_estado(self, request, object_id):
        resource, error = self._recurso_de_video(request, object_id)
        if error:
            return error
        for video in resource.videos.filter(estado__in=Video.EN_CURSO).order_by('pk'):
            actualizar_video(video)
        resource.refresh_from_db()
        return JsonResponse({
            'html': str(format_html('{}', texto_panel(resource))),
            'boton': _texto_boton(resource),
            'en_curso': _hay_en_curso(resource),
        })
