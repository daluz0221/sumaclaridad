import logging

from django import forms
from django.db import transaction
from django.utils import timezone
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordResetForm,
    SetPasswordForm,
    UserCreationForm,
)
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.notifications.correos import enviar
from apps.notifications.models import SentEmail
from apps.pages.models import LegalDocument

from .models import ConsentimientoAceptado

User = get_user_model()
logger = logging.getLogger(__name__)


class MaquetaFormMixin:
    """
    Aplica el marcado de la maqueta a los widgets (SPEC 06):
    - class="input" (y "input--select" en los select);
    - aria-describedby apuntando a la ayuda (<id>_helptext) y, si hay error, al error (<id>_error).
    Django añade aria-invalid="true" a los campos con error.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput, forms.HiddenInput)):
                continue
            classes = ['input']
            if isinstance(widget, forms.Select):
                classes.append('input--select')
            current = widget.attrs.get('class', '')
            widget.attrs['class'] = ' '.join([current, *classes]).strip()

    def full_clean(self):
        super().full_clean()
        for name, field in self.fields.items():
            ids = []
            auto_id = self[name].auto_id
            if not auto_id:
                continue
            if field.help_text:
                ids.append(f'{auto_id}_helptext')
            if name in self.errors:
                ids.append(f'{auto_id}_error')
            if ids:
                field.widget.attrs['aria-describedby'] = ' '.join(ids)

    @property
    def error_items(self):
        """[(id_del_campo, mensaje)] para el resumen de errores, en el orden del formulario."""
        items = []
        for name in self.fields:
            for error in self.errors.get(name, []):
                items.append((self[name].auto_id, error))
        return items


PHONE_PREFIXES = [
    ('', 'Indicativo'),
    ('+54', '+54 Argentina'), ('+591', '+591 Bolivia'), ('+56', '+56 Chile'),
    ('+57', '+57 Colombia'), ('+506', '+506 Costa Rica'), ('+593', '+593 Ecuador'),
    ('+503', '+503 El Salvador'), ('+34', '+34 España'), ('+502', '+502 Guatemala'),
    ('+52', '+52 México'), ('+507', '+507 Panamá'), ('+595', '+595 Paraguay'),
    ('+51', '+51 Perú'), ('+1-pr', '+1 Puerto Rico'), ('+1-do', '+1 Rep. Dominicana'),
    ('+598', '+598 Uruguay'), ('+58', '+58 Venezuela'), ('otro', 'Otro país'),
]


def compose_phone(prefix, number):
    """'+57' + '300 123 4567' → '+57 300 123 4567'. '+1-pr'/'+1-do' → '+1'. 'otro' → número tal cual."""
    number = number.strip()
    if prefix == 'otro':
        return number
    return f'{prefix.split("-")[0]} {number}'


class RegisterForm(MaquetaFormMixin, UserCreationForm):
    name = forms.CharField(
        label='Nombre y apellidos',
        max_length=255,
        widget=forms.TextInput(attrs={
            'autocomplete': 'name',
            'data-msg-required': 'Escribe tu nombre y apellidos.',
        }),
        error_messages={'required': 'Escribe tu nombre y apellidos.'},
    )
    email = forms.EmailField(
        label='Email',
        help_text='Será tu usuario para entrar.',
        widget=forms.EmailInput(attrs={
            'autocomplete': 'email',
            'inputmode': 'email',
            'data-msg-required': 'Escribe tu email.',
        }),
        error_messages={'required': 'Escribe tu email.'},
    )
    phone_prefix = forms.ChoiceField(
        label='Indicativo de país',
        choices=PHONE_PREFIXES,
        widget=forms.Select(attrs={
            'aria-label': 'Indicativo de país',
            'data-msg-required': 'Elige el indicativo de país de tu teléfono.',
        }),
        error_messages={'required': 'Elige el indicativo de país de tu teléfono.'},
    )
    phone_number = forms.CharField(
        label='Teléfono',
        max_length=24,
        help_text='Elige el indicativo y escribe el número sin él. Si eliges «Otro país», escribe el número con su indicativo.',
        widget=forms.TextInput(attrs={
            'type': 'tel',
            'autocomplete': 'tel-national',
            'inputmode': 'tel',
            'data-msg-required': 'Escribe tu número de teléfono.',
        }),
        error_messages={'required': 'Escribe tu número de teléfono.'},
    )
    position = forms.CharField(
        label='Cargo',
        max_length=255,
        help_text='Por ejemplo: jefa de ventas, coordinador de turno.',
        widget=forms.TextInput(attrs={
            'autocomplete': 'organization-title',
            'data-msg-required': 'Escribe tu cargo.',
        }),
        error_messages={'required': 'Escribe tu cargo.'},
    )
    company = forms.CharField(
        label='Empresa',
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={'autocomplete': 'organization'}),
    )
    profession = forms.CharField(label='Profesión', max_length=255, required=False)
    accepted_consent = forms.BooleanField(
        label='Acepto el tratamiento de mis datos según el texto de consentimiento.',
        required=True,
        widget=forms.CheckboxInput(attrs={
            'data-msg-required': 'Marca la casilla de consentimiento para crear la cuenta.',
        }),
        error_messages={'required': 'Marca la casilla de consentimiento para crear la cuenta.'},
    )

    class Meta:
        model = User
        fields = ['name', 'email', 'position', 'company', 'profession', 'accepted_consent']

    def __init__(self, *args, ambito='', **kwargs):
        # SPEC 05b: ámbito legal del visitante al enviar (RegisterView), para guardar qué texto aceptó.
        self.ambito = ambito
        super().__init__(*args, **kwargs)
        password1 = self.fields['password1']
        password1.label = 'Contraseña'
        password1.help_text = 'Mínimo 8 caracteres.'
        password1.widget.attrs.update({
            'autocomplete': 'new-password',
            'minlength': '8',
            'data-msg-required': 'Crea una contraseña.',
        })
        password1.error_messages['required'] = 'Crea una contraseña.'
        password2 = self.fields['password2']
        password2.label = 'Confirma la contraseña'
        password2.help_text = ''
        password2.widget.attrs.update({
            'autocomplete': 'new-password',
            'data-match': f'#{self["password1"].auto_id}',
            'data-msg-required': 'Repite la contraseña.',
        })
        password2.error_messages['required'] = 'Repite la contraseña.'
        # Orden de la maqueta (pantalla 02).
        order = ['name', 'email', 'phone_prefix', 'phone_number', 'position', 'company',
                 'profession', 'password1', 'password2', 'accepted_consent']
        self.order_fields(order)

    def clean_email(self):
        email = self.cleaned_data['email']
        if User.all_objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('Este email ya tiene una cuenta. Entra o recupera tu contraseña.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.phone = compose_phone(self.cleaned_data['phone_prefix'], self.cleaned_data['phone_number'])
        user.role = User.Role.VISITANT
        user.accepted_consent = True
        user.consent_date = timezone.now()
        # SPEC 05b: ámbito y versión aceptados. Sin texto publicado, la versión queda vacía:
        # el registro nunca se bloquea por falta de texto.
        user.consent_scope = self.ambito
        user.consent_version = (
            LegalDocument.objects
            .filter(documento='consentimiento', ambito=self.ambito, publicado=True)
            .values_list('vigente_desde', flat=True)
            .first()
        )
        if commit:
            with transaction.atomic():
                user.save()
                # SPEC 10: historial de consentimientos, también con la versión vacía.
                ConsentimientoAceptado.registrar(user, ConsentimientoAceptado.Origen.REGISTRO)
        return user


class ConsentimientoForm(MaquetaFormMixin, forms.Form):
    """SPEC 10 · volver a aceptar el consentimiento vigente. Mismo error que el registro."""

    accepted_consent = forms.BooleanField(
        label='Acepto el tratamiento de mis datos según el texto de consentimiento.',
        widget=forms.CheckboxInput(attrs={
            'data-msg-required': 'Marca la casilla de consentimiento para crear la cuenta.',
        }),
        error_messages={'required': 'Marca la casilla de consentimiento para crear la cuenta.'},
    )


class LoginForm(MaquetaFormMixin, AuthenticationForm):
    """AuthenticationForm usa el campo 'username' internamente;
    con USERNAME_FIELD=email, el valor es el correo."""
    username = forms.EmailField(
        label='Email',
        widget=forms.EmailInput(attrs={
            'autocomplete': 'username',
            'inputmode': 'email',
            'data-msg-required': 'Escribe tu email.',
        }),
        error_messages={'required': 'Escribe tu email.'},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        password = self.fields['password']
        password.label = 'Contraseña'
        password.widget.attrs.update({
            'autocomplete': 'current-password',
            'data-msg-required': 'Escribe tu contraseña.',
        })
        password.error_messages['required'] = 'Escribe tu contraseña.'


class MaquetaPasswordResetForm(MaquetaFormMixin, PasswordResetForm):
    """Paso 1 de recuperar contraseña (pantalla 04)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        email = self.fields['email']
        email.label = 'Email'
        email.widget.attrs.update({
            'autocomplete': 'email',
            'inputmode': 'email',
            'data-msg-required': 'Escribe el email de tu cuenta.',
        })
        email.error_messages['required'] = 'Escribe el email de tu cuenta.'

    def send_mail(
        self,
        subject_template_name,
        email_template_name,
        context,
        from_email,
        to_email,
        html_email_template_name=None,
    ):
        """
        Envía el correo con el servicio propio (SPEC 13); no usa las plantillas de Django.

        Si falla, no sube la excepción, igual que hace Django: un error 500 solo con correos
        registrados revelaría quién tiene cuenta. El fallo queda en el log y en SentEmail.
        """
        ruta = reverse('accounts:password_reset_confirm', kwargs={
            'uidb64': context['uid'],
            'token': context['token'],
        })
        enlace = f'{context["protocol"]}://{context["domain"]}{ruta}'
        try:
            enviar(
                'recuperar_contrasena',
                {**context, 'enlace': enlace},
                [to_email],
                tipo=SentEmail.Tipo.RESET,
            )
        except Exception:
            logger.exception(
                'Recuperar contraseña: no se pudo enviar el correo al usuario %s',
                context['user'].pk,
            )


class MaquetaSetPasswordForm(MaquetaFormMixin, SetPasswordForm):
    """Paso 3 de recuperar contraseña (pantalla 04)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        password1 = self.fields['new_password1']
        password1.label = 'Contraseña nueva'
        password1.help_text = 'Mínimo 8 caracteres.'
        password1.widget.attrs.update({
            'autocomplete': 'new-password',
            'minlength': '8',
            'data-msg-required': 'Escribe una contraseña nueva.',
        })
        password1.error_messages['required'] = 'Escribe una contraseña nueva.'
        password2 = self.fields['new_password2']
        password2.label = 'Confirma la contraseña'
        password2.help_text = ''
        password2.widget.attrs.update({
            'autocomplete': 'new-password',
            'data-match': f'#{self["new_password1"].auto_id}',
            'data-msg-required': 'Repite la contraseña.',
        })
        password2.error_messages['required'] = 'Repite la contraseña.'
