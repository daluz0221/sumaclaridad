import logging

from axes.utils import reset as axes_reset
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.http import HttpResponseRedirect
from django.shortcuts import redirect
from django.db import transaction
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.generic import CreateView, FormView, TemplateView
from apps.catalog.i18n import get_content_language
from apps.documents.services import fecha_hora_larga
from apps.enrollment.access import access_denied_context
from apps.enrollment.models import Certificate
from apps.notifications.services import enviar_bienvenida
from apps.pages.services import ambito_del_visitante
from apps.reviews.services import contexto_opinion

from . import limites
from .models import ConsentimientoAceptado
from .services import ambito_del_usuario, consentimiento_pendiente
from .forms import ConsentimientoForm, LoginForm, MaquetaPasswordResetForm, MaquetaSetPasswordForm, RegisterForm

logger = logging.getLogger(__name__)


class RegisterView(CreateView):
    form_class = RegisterForm
    template_name = 'accounts/register.html'
    success_url = reverse_lazy('accounts:profile')

    def dispatch(self, request, *args, **kwargs):
        # SPEC 10 · punto 4: con la sesión iniciada, el registro lleva a Mi cuenta (como el login).
        if request.user.is_authenticated:
            return redirect('accounts:profile')
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['ambito'] = ambito_del_visitante(self.request)
        return kwargs

    def form_valid(self, form):
        # SPEC 10: 5 cuentas por hora por IP. El contador solo suma cuando la cuenta se crea.
        maximo, ventana = limites.REGISTROS_POR_IP
        clave_ip = limites.clave_ip('registro', limites.ip_cliente(self.request))
        if limites.alcanzado(clave_ip, maximo):
            form.add_error(None, 'Demasiados registros desde tu conexión. Inténtalo más tarde.')
            return self.form_invalid(form)
        response = super().form_valid(form)
        limites.sumar(clave_ip, ventana)
        # Con varios backends (SPEC 10, axes) hay que indicar con cuál entra.
        login(self.request, self.object, backend='django.contrib.auth.backends.ModelBackend')
        # SPEC 13: si el correo falla, el registro sigue (queda en el log y en SentEmail).
        enviar_bienvenida(self.object)
        messages.success(self.request, 'Cuenta creada correctamente.')
        return response

class UserLoginView(LoginView):
    form_class = LoginForm
    template_name = 'accounts/login.html'
    redirect_authenticated_user = True

class UserLogoutView(LogoutView):
    next_page = reverse_lazy('accounts:login')

class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = 'accounts/profile.html'
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        lang = get_content_language(self.request.user)
        enrollments = (
            self.request.user.enrollments
            .select_related('course')
            .order_by('-activation_date', '-id')
        )
        vigentes_ids = set(enrollments.in_effect().values_list('id', flat=True))
        items = []
        for enrollment in enrollments:
            vigente = enrollment.id in vigentes_ids
            if enrollment.active_access and vigente:
                estado = 'Vigente'
            elif enrollment.active_access and not vigente:
                estado = 'Caducada'
            else:
                estado = 'Pendiente de activación'
            items.append({
                'enrollment': enrollment,
                'curso_titulo': enrollment.course.localized_titulo(lang),
                'estado': estado,
                'vigente': vigente,
            })
        context['enrollment_items'] = items
        context['certificados'] = self._certificados(lang)
        context.update(self._estado_principal(items))
        context.update(contexto_opinion(self.request.user))
        return context

    def _certificados(self, lang):
        """
        SPEC 09 · "Mis certificados": los certificados vivos del usuario, del más
        reciente al más antiguo, también de matrículas o cursos eliminados (los
        joins y `select_related` no aplican el gestor por defecto).
        """
        certificados = (
            Certificate.objects
            .filter(enrollment__user=self.request.user)
            .select_related('enrollment__course')
            .order_by('-generado_en', '-pk')
        )
        items = []
        for certificate in certificados:
            proxima = certificate.proxima_descarga()
            items.append({
                'certificate': certificate,
                'curso_titulo': certificate.enrollment.course.localized_titulo(lang),
                'generado_en': certificate.generado_en,
                'puede_descargar': certificate.puede_descargar(),
                'proxima_descarga': proxima,
                'proxima_descarga_texto': fecha_hora_larga(proxima) if proxima else '',
            })
        return items

    @staticmethod
    def _estado_principal(items):
        """
        Línea de estado del hero (pantalla 06): vigente si hay alguna vigente;
        si no, caducada (la más reciente); si no, sin acceso.
        """
        for item in items:
            if item['estado'] == 'Vigente':
                return {'estado_principal': 'vigente', 'estado_fecha': item['enrollment'].expiration_date}
        caducadas = [i['enrollment'].expiration_date for i in items if i['estado'] == 'Caducada']
        if caducadas:
            return {'estado_principal': 'caducada', 'estado_fecha': max(caducadas)}
        return {'estado_principal': 'sin-acceso', 'estado_fecha': None}

class UserPasswordResetView(PasswordResetView):
    form_class = MaquetaPasswordResetForm
    template_name = 'accounts/password_reset.html'
    success_url = reverse_lazy('accounts:password_reset_done')

    def form_valid(self, form):
        # SPEC 10: 3 correos por hora por dirección y 10 por hora por IP. Por encima no se
        # envía nada, pero la respuesta es la misma (no revela si el correo existe ni si
        # está limitado).
        email = form.cleaned_data['email'].strip().lower()
        ip = limites.ip_cliente(self.request)
        por_correo = limites.superado(
            limites.clave_correo('reset', email), *limites.RESET_POR_CORREO)
        por_ip = limites.superado(
            limites.clave_ip('reset', ip), *limites.RESET_POR_IP)
        if por_correo or por_ip:
            logger.warning(
                'Recuperar contraseña: límite superado (%s) para %s desde %s; no se envía el correo.',
                'correo' if por_correo else 'IP', limites.correo_enmascarado(email), ip,
            )
            return HttpResponseRedirect(self.get_success_url())
        return super().form_valid(form)

class UserPasswordResetDoneView(PasswordResetDoneView):
    template_name = 'accounts/password_reset_done.html'

class UserPasswordResetConfirmView(PasswordResetConfirmView):
    form_class = MaquetaSetPasswordForm
    template_name = 'accounts/password_reset_confirm.html'
    success_url = reverse_lazy('accounts:password_reset_complete')

    def form_valid(self, form):
        response = super().form_valid(form)
        # SPEC 10: quien recupera la contraseña demuestra ser el dueño del correo;
        # se borran sus bloqueos de axes desde cualquier IP.
        axes_reset(username=form.user.email)
        return response

class UserPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = 'accounts/password_reset_complete.html'

class ConsentimientoView(LoginRequiredMixin, FormView):
    """
    SPEC 10 · volver a aceptar el consentimiento vigente (/accounts/consentimiento/).

    Sin nada pendiente, redirige a `next` (si es segura) o a Mi cuenta. Al aceptar,
    guarda en el usuario el ámbito, la versión y la fecha, crea el historial con
    origen "Nueva versión" y vuelve a `next`.
    """

    form_class = ConsentimientoForm
    template_name = 'accounts/consentimiento.html'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            self.documento = consentimiento_pendiente(request.user, request)
            if self.documento is None:
                return redirect(self._destino())
        return super().dispatch(request, *args, **kwargs)

    def _destino(self):
        siguiente = self.request.POST.get('next') or self.request.GET.get('next')
        if siguiente and url_has_allowed_host_and_scheme(
            siguiente,
            allowed_hosts={self.request.get_host()},
            require_https=self.request.is_secure(),
        ):
            return siguiente
        return reverse('accounts:profile')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'documento': self.documento,
            'ambito': self.documento.ambito,
            'next': self.request.POST.get('next') or self.request.GET.get('next', ''),
        })
        return context

    def form_valid(self, form):
        user = self.request.user
        user.accepted_consent = True
        user.consent_scope = ambito_del_usuario(user, self.request)
        user.consent_version = self.documento.vigente_desde
        user.consent_date = timezone.now()
        with transaction.atomic():
            user.save(update_fields=['accepted_consent', 'consent_scope', 'consent_version', 'consent_date'])
            ConsentimientoAceptado.registrar(user, ConsentimientoAceptado.Origen.REACEPTACION)
        return redirect(self._destino())


class AccessDeniedView(TemplateView):
    template_name = 'accounts/access_denied.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(access_denied_context(self.request.user))
        return context

    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        response.status_code = 403
        return response
