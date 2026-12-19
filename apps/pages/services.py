import re

from django.db.models import Exists, OuterRef

from apps.catalog.models import Course, Module

from .legal import AMBITOS, COOKIE_AMBITO

MARCADOR = '{modulos}'
# [con uno|con varios]: una única barra y sin corchetes dentro.
SINGULAR_PLURAL = re.compile(r'\[([^\[\]|]*)\|([^\[\]|]*)\]')


def curso_de_la_home(home) -> Course | None:
    """
    El curso destacado si se puede mostrar; si no, el primero que se pueda.

    Se puede mostrar un curso publicado con al menos un módulo publicado.
    """
    mostrables = Course.objects.filter(
        Exists(Module.objects.filter(course=OuterRef('pk'), is_published=True)),
        is_published=True,
    )
    destacado = mostrables.filter(pk=home.curso_destacado_id).first()
    return destacado or mostrables.order_by('titulo_es', 'pk').first()


def con_marcadores(texto, modulos, dos_cifras=False) -> str:
    """
    Resuelve [con uno|con varios] y después {modulos}.

    Con 0 módulos el marcador desaparece y se juntan los espacios, pero no los
    saltos de línea, que separan párrafos. Lo que no encaja se deja igual.
    """
    texto = SINGULAR_PLURAL.sub(lambda m: m[1] if modulos == 1 else m[2], texto)
    if MARCADOR not in texto:
        return texto
    if modulos:
        return texto.replace(MARCADOR, f'{modulos:02d}' if dos_cifras else str(modulos))
    return re.sub(r' {2,}', ' ', texto.replace(MARCADOR, '')).strip()


def estado_visitante(user, course) -> str:
    """'anonimo' | 'con-acceso' | 'sin-acceso', respecto al curso de la Home."""
    if not user.is_authenticated:
        return 'anonimo'
    if user.is_staff or user.is_superuser:
        return 'con-acceso'
    if course and user.enrollments.in_effect().filter(course=course).exists():
        return 'con-acceso'
    return 'sin-acceso'


def ambito_del_visitante(request) -> str:
    """
    Ámbito legal del visitante (SPEC 05b): la cookie si es válida; si no,
    España cuando la primera etiqueta de Accept-Language es es-ES, y LATAM en los demás casos.
    """
    cookie = request.COOKIES.get(COOKIE_AMBITO)
    if cookie in dict(AMBITOS):
        return cookie
    cabecera = request.META.get('HTTP_ACCEPT_LANGUAGE', '')
    primera = cabecera.split(',')[0].split(';')[0].strip().lower()
    return 'espana' if primera == 'es-es' else 'latam'


def secciones_numeradas(documento) -> list:
    """
    Secciones del documento con su número por posición (1, 2…) y su ancla
    `seccion-{n}`. El admin no escribe números: se ponen aquí.
    """
    secciones = list(documento.secciones.all())
    for numero, seccion in enumerate(secciones, start=1):
        seccion.numero = numero
        seccion.ancla = f'seccion-{numero}'
    return secciones
