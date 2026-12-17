from django.db.models import Exists, OuterRef

from apps.catalog.models import Course, Module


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
