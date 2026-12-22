from django.conf import settings
from django.http import Http404
from django.views.static import serve


def serve_public_media(request, path):
    """
    Sirve media/public/. media/private/ nunca tiene URL.

    Con DEBUG=True, todo media/public/ (modo local). Con DEBUG=False (SPEC 12),
    solo las imágenes que no se pudieron subir a S3 y esperan en su copia local.
    """
    if not settings.DEBUG:
        from apps.documents.models import SubidaPendiente

        pendiente = SubidaPendiente.objects.filter(
            key=f'public/{path}',
            destino=SubidaPendiente.Destino.PUBLICO,
            estado__in=[SubidaPendiente.Estado.PENDIENTE, SubidaPendiente.Estado.AGOTADA],
        ).exists()
        if not pendiente:
            raise Http404
    return serve(request, f'public/{path}', document_root=settings.MEDIA_ROOT)
