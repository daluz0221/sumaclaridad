from urllib.parse import urlencode

from django.shortcuts import redirect
from django.urls import reverse

from apps.enrollment.access import render_access_denied

from .services import consentimiento_pendiente


class ConsentimientoMiddleware:
    """
    SPEC 10 · lleva a /accounts/consentimiento/?next=<ruta> a todo usuario autenticado,
    no staff, con el consentimiento vigente pendiente.

    Funciona con lista blanca: solo pasan la Home y las rutas públicas de abajo. Así
    cualquier página privada nueva queda protegida sin tocar este middleware.
    """

    RUTAS_EXACTAS = ('/',)
    PREFIJOS_PERMITIDOS = (
        '/legal/',
        '/preguntas-frecuentes/',
        '/contacto/',
        '/accounts/logout/',
        '/accounts/consentimiento/',
        '/accounts/password-reset/',
        '/static/',
        '/media/',
        '/admin/',
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def _permitida(self, path):
        return path in self.RUTAS_EXACTAS or path.startswith(self.PREFIJOS_PERMITIDOS)

    def __call__(self, request):
        user = request.user
        if (
            user.is_authenticated
            and not self._permitida(request.path)
            and consentimiento_pendiente(user, request) is not None
        ):
            destino = reverse('accounts:consentimiento')
            return redirect(f'{destino}?{urlencode({"next": request.get_full_path()})}')
        return self.get_response(request)


class EnrollmentMiddleware:
    """
    Protege rutas bajo /curso/.
    - No autenticado → login
    - Staff/superuser → pasa
    - Autenticado sin matrícula vigente → 403 access_denied
    """

    PROTECTED_PREFIXES = ('/curso/',)

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if not any(path.startswith(prefix) for prefix in self.PROTECTED_PREFIXES):
            return self.get_response(request)
        
        user = request.user

        if not user.is_authenticated:
            login_url = reverse('accounts:login')
            return redirect(f'{login_url}?next={path}')

        if user.is_staff or user.is_superuser:
            return self.get_response(request)

        vigente = user.enrollments.in_effect().exists()

        if not vigente:
            return render_access_denied(request)
        
        return self.get_response(request)