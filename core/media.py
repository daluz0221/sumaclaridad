from django.conf import settings
from django.http import Http404
from django.views.static import serve


def serve_public_media(request, path):
    """Sirve media/public/ solo con DEBUG=True. media/private/ nunca tiene URL."""
    if not settings.DEBUG:
        raise Http404
    return serve(request, f'public/{path}', document_root=settings.MEDIA_ROOT)
