"""
SPEC 10 · pantalla de bloqueo de django-axes (`AXES_LOCKOUT_CALLABLE`).

Tras 5 fallos con el mismo correo e IP, axes llama a `respuesta_bloqueo` en lugar
de su respuesta por defecto:

- en `/admin/`: el formulario de login del admin con el motivo como error;
- en el resto: la pantalla 03 (login) con el formulario vacío y el aviso `sysmsg`.

El mensaje es el mismo exista o no el correo, para no revelar cuáles están registrados.
"""
from django.contrib import admin
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth import REDIRECT_FIELD_NAME
from django.shortcuts import render
from django.urls import reverse
from django.utils.html import format_html

from .forms import LoginForm

ESTADO_BLOQUEO = 429


def mensaje_bloqueo():
    return format_html(
        'Demasiados intentos fallidos. Vuelve a intentarlo en 30 minutos o '
        '<a href="{}">recupera tu contraseña</a>.',
        reverse('accounts:password_reset'),
    )


def respuesta_bloqueo(request, credentials):
    if request.path.startswith(reverse('admin:index')):
        return _bloqueo_admin(request)
    return render(request, 'accounts/login.html', {
        'form': LoginForm(request),
        'bloqueo': mensaje_bloqueo(),
    }, status=ESTADO_BLOQUEO)


def _bloqueo_admin(request):
    form = AdminAuthenticationForm(request)
    # Formulario sin datos con un único error general: el motivo del bloqueo.
    form.cleaned_data = {}
    form.add_error(None, mensaje_bloqueo())
    context = {
        **admin.site.each_context(request),
        'title': 'Iniciar sesión',
        'subtitle': None,
        'app_path': request.get_full_path(),
        'form': form,
        REDIRECT_FIELD_NAME: request.POST.get(REDIRECT_FIELD_NAME, reverse('admin:index')),
        'username': '',
    }
    return render(request, 'admin/login.html', context, status=ESTADO_BLOQUEO)
