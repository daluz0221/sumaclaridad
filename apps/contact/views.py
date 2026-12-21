import hashlib
import logging
from urllib.parse import quote

from django.conf import settings
from django.core.mail import EmailMessage
from django.shortcuts import redirect
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.generic import FormView, TemplateView

from apps.accounts import limites
from apps.pages.models import LegalDocument
from apps.pages.services import ambito_del_visitante

from . import recaptcha
from .forms import ContactoForm
from .models import DatosContacto, MensajeContacto

logger = logging.getLogger(__name__)

ERROR_LIMITE = 'Has enviado varios mensajes seguidos. Inténtalo dentro de una hora o escríbenos por WhatsApp.'
ERRORES_RECAPTCHA = {
    recaptcha.SIN_TOKEN: 'No pudimos comprobar el envío. Activa JavaScript o escríbenos por WhatsApp.',
    recaptcha.RECHAZADO: 'No pudimos comprobar el envío. Inténtalo de nuevo o escríbenos por WhatsApp.',
}


def clave_limite(request):
    """Clave del límite por IP. La IP no se guarda en claro: solo su hash (SPEC 11, 3.2)."""
    ip = limites.ip_cliente(request) or 'desconocida'
    return limites.clave_ip('contacto', hashlib.sha256(ip.encode('utf-8')).hexdigest())


def enlace_whatsapp(datos):
    """https://wa.me/<número>?text=<texto codificado>, o '' si no hay número."""
    if not datos.whatsapp_numero:
        return ''
    url = f'https://wa.me/{datos.whatsapp_numero}'
    if datos.whatsapp_texto:
        url += f'?text={quote(datos.whatsapp_texto, safe="")}'
    return url


def version_consentimiento(ambito):
    """`vigente_desde` del consentimiento publicado del ámbito; None sin texto publicado (como el registro)."""
    return (
        LegalDocument.objects
        .filter(documento='consentimiento', ambito=ambito, publicado=True)
        .values_list('vigente_desde', flat=True)
        .first()
    )


def enviar_copia(mensaje, correo_destino):
    """
    Copia del mensaje al correo del negocio, con reply_to al visitante.

    Devuelve True si se envió. Si falla, lo escribe en el log y devuelve False:
    el mensaje ya está guardado y el visitante ve igualmente la página de gracias.
    """
    contexto = {
        'mensaje': mensaje,
        'admin_url': settings.SITE_URL + reverse('admin:contact_mensajecontacto_change', args=[mensaje.pk]),
    }
    asunto = ' '.join(
        render_to_string('contact/correo_contacto_subject.txt', contexto).splitlines()
    ).strip()
    cuerpo = render_to_string('contact/correo_contacto.txt', contexto)
    correo = EmailMessage(
        asunto,
        cuerpo,
        settings.DEFAULT_FROM_EMAIL,
        [correo_destino],
        reply_to=[mensaje.correo],
    )
    try:
        correo.send(fail_silently=False)
    except Exception:
        logger.exception('Contacto: no se pudo enviar la copia del mensaje %s.', mensaje.pk)
        return False
    return True


class ContactoView(FormView):
    """SPEC 11 · /contacto/: formulario y enlace a WhatsApp."""

    template_name = 'contact/contacto.html'
    form_class = ContactoForm

    def get_initial(self):
        initial = super().get_initial()
        user = self.request.user
        if user.is_authenticated:
            initial.update(nombre=user.name, correo=user.email)
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['whatsapp_url'] = enlace_whatsapp(DatosContacto.load())
        # Clave pública: sin ella no se carga el script de Google.
        context['recaptcha_site_key'] = settings.RECAPTCHA_SITE_KEY
        return context

    def form_valid(self, form):
        # Orden (3.6): formulario válido → límite por IP → reCAPTCHA → guardar → copia → redirigir.
        maximo, ventana = limites.CONTACTO_POR_IP
        clave_ip = clave_limite(self.request)
        if limites.alcanzado(clave_ip, maximo):
            form.add_error(None, ERROR_LIMITE)
            return self.form_invalid(form)

        estado, puntuacion = recaptcha.verificar(
            form.cleaned_data['recaptcha_token'], limites.ip_cliente(self.request),
        )
        if estado in ERRORES_RECAPTCHA:
            form.add_error(None, ERRORES_RECAPTCHA[estado])
            return self.form_invalid(form)

        datos = DatosContacto.load()
        ambito = ambito_del_visitante(self.request)
        user = self.request.user
        mensaje = MensajeContacto.objects.create(
            nombre=form.cleaned_data['nombre'],
            correo=form.cleaned_data['correo'],
            mensaje=form.cleaned_data['mensaje'],
            usuario=user if user.is_authenticated else None,
            consentimiento_ambito=ambito,
            consentimiento_version=version_consentimiento(ambito),
            recaptcha=estado,
            recaptcha_puntuacion=puntuacion,
        )
        # Solo suman los mensajes guardados.
        limites.sumar(clave_ip, ventana)
        if datos.correo_destino and enviar_copia(mensaje, datos.correo_destino):
            mensaje.copia_enviada = True
            mensaje.save(update_fields=['copia_enviada'])
        return redirect('contacto_enviado')


class ContactoEnviadoView(TemplateView):
    """SPEC 11 · /contacto/enviado/: página de gracias. No muestra datos del mensaje."""

    template_name = 'contact/contacto_enviado.html'
