from django.urls import reverse

# url_name (o namespace) → id de enlace activo en la cabecera de la maqueta.
_NAV_CURRENT = {
    ':root': 'inicio',  # sin namespace (core/urls.py)
    'accounts:register': 'registro',
    'accounts:login': 'entrar',
    'accounts:profile': 'cuenta',
    'reviews:opinion': 'cuenta',
    ':preguntas_frecuentes': 'faq',  # SPEC 11
    ':contacto': 'contacto',
    ':contacto_enviado': 'contacto',
}


def _nav_current(request):
    match = getattr(request, 'resolver_match', None)
    if match is None:
        return ''
    if match.namespace == 'curso':
        return 'curso'
    return _NAV_CURRENT.get(f'{match.namespace}:{match.url_name}', '')


def site_chrome(request):
    """Datos de la cabecera de la maqueta (SPEC 06): sesión, saludo, enlace "Curso" y enlace activo."""
    user = getattr(request, 'user', None)
    context = {'nav_current': _nav_current(request)}

    if user is None or not user.is_authenticated:
        context.update(nav_session='anon', nav_greet='', nav_course_url='')
        return context

    name = (getattr(user, 'name', '') or '').strip()
    greet = name.split()[0] if name else user.email

    if user.is_staff or user.is_superuser or user.enrollments.in_effect().exists():
        course_url = reverse('curso:home')
    else:
        course_url = reverse('accounts:profile') + '#matricula'

    context.update(nav_session='user', nav_greet=greet, nav_course_url=course_url)
    return context
