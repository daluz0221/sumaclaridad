from django import forms

from apps.accounts.forms import MaquetaFormMixin

MAX_MENSAJE = 3000


class ContactoForm(MaquetaFormMixin, forms.Form):
    """SPEC 11 · formulario de /contacto/. Mismo patrón de etiquetas y errores que RegisterForm."""

    nombre = forms.CharField(
        label='Nombre',
        max_length=150,
        widget=forms.TextInput(attrs={
            'autocomplete': 'name',
            'data-msg-required': 'Escribe tu nombre.',
        }),
        error_messages={'required': 'Escribe tu nombre.'},
    )
    correo = forms.EmailField(
        label='Email',
        help_text='Te responderemos a este correo.',
        widget=forms.EmailInput(attrs={
            'autocomplete': 'email',
            'inputmode': 'email',
            'data-msg-required': 'Escribe tu correo.',
        }),
        error_messages={'required': 'Escribe tu correo.'},
    )
    mensaje = forms.CharField(
        label='Mensaje',
        max_length=MAX_MENSAJE,
        help_text=f'Hasta {MAX_MENSAJE} caracteres.',
        widget=forms.Textarea(attrs={
            # Sin rows/cols: el alto lo pone styles.css, como en la maqueta.
            'rows': False,
            'cols': False,
            'data-msg-required': 'Escribe tu mensaje.',
        }),
        error_messages={'required': 'Escribe tu mensaje.'},
    )
    acepta_consentimiento = forms.BooleanField(
        label='Acepto el tratamiento de mis datos según el texto de consentimiento.',
        widget=forms.CheckboxInput(attrs={
            'data-msg-required': 'Marca la casilla de consentimiento para enviar el mensaje.',
        }),
        error_messages={'required': 'Marca la casilla de consentimiento para enviar el mensaje.'},
    )
    # Lo rellena static/js/contacto.js con el token de reCAPTCHA v3 (paso 6).
    recaptcha_token = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['mensaje'].widget.attrs['data-counter'] = f'{self["mensaje"].auto_id}_count'
