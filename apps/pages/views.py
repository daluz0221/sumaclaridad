from django.urls import reverse
from django.views.generic import TemplateView

from .models import HomePage
from .services import con_marcadores, curso_de_la_home, estado_visitante


def _textos(obj, modulos):
    """Textos *_es del registro ya resueltos, sin el sufijo: {'titulo': 'Los 6 módulos'}."""
    return {
        field.name.removesuffix('_es'): con_marcadores(getattr(obj, field.name), modulos)
        for field in obj._meta.fields
        if field.name.endswith('_es')
    }


def _datos(queryset, modulos, dos_cifras=False):
    """Datos de portada o del curso. Los que quedan sin valor no se muestran."""
    datos = []
    for obj in queryset:
        dato = _textos(obj, modulos)
        dato['valor'] = con_marcadores(obj.valor_es, modulos, dos_cifras=dos_cifras)
        if dato['valor']:
            datos.append(dato)
    return datos


def _botones(estado, course):
    """Botón principal (portada y cierre) y secundario (solo portada) según el visitante."""
    perfil = reverse('accounts:profile')
    if estado == 'anonimo':
        return (
            {'texto': 'Crear cuenta', 'url': reverse('accounts:register')},
            {'texto': 'Entrar', 'url': reverse('accounts:login')},
        )
    if estado == 'con-acceso':
        url = reverse('curso:module_list', args=[course.slug]) if course else reverse('curso:home')
        principal = {'texto': 'Ir al curso', 'url': url}
    else:
        principal = {'texto': 'Ver mi matrícula', 'url': f'{perfil}#matricula'}
    return principal, {'texto': 'Mi cuenta', 'url': perfil}


class HomeView(TemplateView):
    """Pantalla 01 · Home pública. Nunca redirige: la sesión solo cambia botones y enlaces."""

    template_name = 'pages/home.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        home = HomePage.load()
        course = curso_de_la_home(home)
        total = course.modules.filter(is_published=True).count() if course else 0
        estado = estado_visitante(self.request.user, course)
        boton_principal, boton_secundario = _botones(estado, course)

        context.update(
            home=home,
            estado=estado,
            textos=_textos(home, total),
            hero_facts=_datos(home.hero_facts.all(), total),
            facts=_datos(home.facts.all(), total, dos_cifras=True),
            boton_principal=boton_principal,
            boton_secundario=boton_secundario,
        )
        return context
