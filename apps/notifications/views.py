from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.http import Http404, HttpResponse
from django.shortcuts import render

from apps.notifications.correos import CORREOS, renderizar
from apps.notifications.ejemplos import contexto_ejemplo


@staff_member_required
def lista_correos(request):
    """SPEC 13 · /admin/correos/: los correos de la plataforma, con su asunto de ejemplo."""
    correos = [
        {'nombre': nombre, 'asunto': renderizar(nombre, contexto_ejemplo(nombre))[0]}
        for nombre in CORREOS
    ]
    return render(request, 'admin/correos.html', {
        **admin.site.each_context(request),
        'title': 'Vista previa de los correos',
        'correos': correos,
    })


@staff_member_required
def ver_correo(request, nombre):
    """
    SPEC 13 · /admin/correos/<nombre>/: el HTML tal cual se envía, con datos de ejemplo.

    Con ?formato=texto, la versión de texto plano. No envía nada.
    """
    if nombre not in CORREOS:
        raise Http404('No existe ese correo.')
    _, texto, html = renderizar(nombre, contexto_ejemplo(nombre))
    if request.GET.get('formato') == 'texto':
        return HttpResponse(texto, content_type='text/plain; charset=utf-8')
    return HttpResponse(html)
