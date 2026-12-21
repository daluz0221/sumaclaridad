from urllib.parse import urlencode

from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import RedirectView, TemplateView

from apps.reviews.models import Review
from apps.reviews.services import nombre_publico

from .legal import AMBITOS, COOKIE_AMBITO, COOKIE_AMBITO_MAX_AGE, DOCUMENTOS
from .models import HomePage, LegalDocument
from .services import (
    ambito_del_visitante,
    con_marcadores,
    curso_de_la_home,
    estado_visitante,
    secciones_numeradas,
)


# Los puntos del carrusel caben en el móvil.
MAX_OPINIONES = 6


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


def _url_modulo(module, course, estado):
    """Enlace de un módulo: nunca lleva a "Acceso denegado" a quien se sabe que no tiene acceso."""
    if estado == 'sin-acceso':
        return f"{reverse('accounts:profile')}#matricula"
    detalle = reverse('curso:module_detail', args=[course.slug, module.slug])
    if estado == 'anonimo':
        return f"{reverse('accounts:login')}?{urlencode({'next': detalle}, safe='/')}"
    return detalle


def _opiniones(home):
    """Solo salen la firma pública y el cargo: nunca el apellido completo ni el email."""
    if not home.mostrar_opiniones:
        return []
    return [
        {
            'texto': review.texto,
            'autor': nombre_publico(review.user),
            'cargo': review.user.position,
        }
        for review in Review.objects.para_home()[:MAX_OPINIONES]
    ]


class HomeView(TemplateView):
    """Pantalla 01 · Home pública. Nunca redirige: la sesión solo cambia botones y enlaces."""

    template_name = 'pages/home.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        home = HomePage.load()
        course = curso_de_la_home(home)
        # También para el staff: la página pública solo enseña lo publicado.
        modules = list(course.modules.filter(is_published=True)) if course else []
        total = len(modules)
        estado = estado_visitante(self.request.user, course)
        boton_principal, boton_secundario = _botones(estado, course)

        textos = _textos(home, total)

        context.update(
            home=home,
            estado=estado,
            textos=textos,
            hero_facts=_datos(home.hero_facts.all(), total),
            facts=_datos(home.facts.all(), total, dos_cifras=True),
            steps=[_textos(step, total) for step in home.steps.all()],
            modules=[
                {
                    'num': f'{module.order:02d}',
                    'titulo': module.localized_titulo(),
                    'resumen': module.localized_resumen() or textos['modulos_resumen_comun'],
                    'url': _url_modulo(module, course, estado),
                }
                for module in modules
            ],
            modulos_nota={
                'anonimo': textos['modulos_nota_anonimo'],
                'sin-acceso': textos['modulos_nota_sin_acceso'],
            }.get(estado, ''),
            opiniones=_opiniones(home),
            faqs=[_textos(faq, total) for faq in home.faqs.filter(activa=True, mostrar_en_home=True)],
            faq_ver_todas=home.faqs.filter(activa=True, mostrar_en_home=False).exists(),
            boton_principal=boton_principal,
            boton_secundario=boton_secundario,
        )
        return context


class PreguntasFrecuentesView(TemplateView):
    """
    SPEC 11 · /preguntas-frecuentes/: todas las preguntas activas, estén o no en la Home,
    en su orden y con el acordeón de la Home.
    """

    template_name = 'pages/preguntas_frecuentes.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        home = HomePage.load()
        course = curso_de_la_home(home)
        total = course.modules.filter(is_published=True).count() if course else 0
        context['faqs'] = [_textos(faq, total) for faq in home.faqs.filter(activa=True)]
        return context


class CambiarAmbitoView(View):
    """
    Selector de ámbito del pie (SPEC 05b): guarda la cookie y vuelve a `next`.

    Solo POST. Un ámbito inválido no cambia la cookie. Un `next` que no es del
    mismo sitio vuelve a la portada.
    """

    http_method_names = ['post']

    def post(self, request):
        destino = request.POST.get('next', '')
        if not url_has_allowed_host_and_scheme(
            destino, allowed_hosts={request.get_host()}, require_https=request.is_secure(),
        ):
            destino = '/'
        response = redirect(destino)
        ambito = request.POST.get('ambito')
        if ambito in dict(AMBITOS):
            response.set_cookie(
                COOKIE_AMBITO,
                ambito,
                max_age=COOKIE_AMBITO_MAX_AGE,
                samesite='Lax',
                httponly=True,
            )
        return response


# Etiquetas cortas de las pestañas de documento (maqueta_sumaclaridad/11-legal.html).
PESTANAS_DOCUMENTO = {
    'privacidad': 'Privacidad',
    'terminos': 'Términos',
    'consentimiento': 'Consentimiento',
}


class LegalView(TemplateView):
    """
    Pantalla 11 · Legal (SPEC 05b): /legal/<documento>/<ambito>/.

    La URL manda: muestra ese documento y ese ámbito, sea cual sea la cookie.
    Sin publicar, el visitante ve el aviso y los títulos; el staff, el borrador completo.
    """

    template_name = 'pages/legal.html'

    def get_context_data(self, documento, ambito, **kwargs):
        if documento not in dict(DOCUMENTOS) or ambito not in dict(AMBITOS):
            raise Http404
        legal = get_object_or_404(LegalDocument, documento=documento, ambito=ambito)
        staff = self.request.user.is_staff
        context = super().get_context_data(**kwargs)
        context.update(
            legal=legal,
            secciones=secciones_numeradas(legal),
            mostrar_texto=legal.publicado or staff,
            borrador=not legal.publicado and staff,
            pestanas_documento=[
                (clave, PESTANAS_DOCUMENTO[clave], reverse('legal', args=[clave, ambito]), clave == documento)
                for clave, _ in DOCUMENTOS
            ],
            pestanas_ambito=[
                (clave, nombre, reverse('legal', args=[documento, clave]), clave == ambito)
                for clave, nombre in AMBITOS
            ],
        )
        return context


class LegalIndexView(RedirectView):
    """/legal/: la política de privacidad del ámbito del visitante."""

    def get_redirect_url(self, *args, **kwargs):
        return reverse('legal', args=['privacidad', ambito_del_visitante(self.request)])
