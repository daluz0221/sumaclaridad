from django.shortcuts import redirect
from django.urls import reverse

from apps.enrollment.access import render_access_denied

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