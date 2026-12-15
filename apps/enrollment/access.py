"""
Contexto de la pantalla 05 · Acceso denegado (SPEC 06).

Dos variantes de la maqueta:
- 'caducada': el usuario tuvo acceso activo y ya pasó su fecha de caducidad.
- 'sin-acceso': cualquier otro caso (sin matrícula, o matrícula aún sin activar).
"""
from django.shortcuts import render

from apps.enrollment.models import Enrollment


def access_denied_context(user, course=None):
    """
    {'motivo': 'sin-acceso' | 'caducada', 'caducada_desde': datetime | None}

    Con `course`, solo mira la matrícula de ese curso (mixin por curso).
    Sin `course`, mira todas las del usuario (middleware y /accounts/access-denied/).
    """
    if not getattr(user, 'is_authenticated', False):
        return {'motivo': 'sin-acceso', 'caducada_desde': None}

    expired = Enrollment.objects.expired().filter(user=user)
    if course is not None:
        expired = expired.filter(course=course)

    latest = expired.order_by('-expiration_date').first()
    if latest:
        return {'motivo': 'caducada', 'caducada_desde': latest.expiration_date}
    return {'motivo': 'sin-acceso', 'caducada_desde': None}


def render_access_denied(request, course=None):
    return render(
        request,
        'accounts/access_denied.html',
        access_denied_context(request.user, course=course),
        status=403,
    )
