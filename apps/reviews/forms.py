from django import forms

from apps.accounts.forms import MaquetaFormMixin

from .models import Review


class TextoField(forms.CharField):
    """
    El navegador envía los saltos de línea como \\r\\n pero los cuenta como un carácter.
    Se normalizan antes de validar para que el límite sea el mismo en los dos lados.
    """

    def to_python(self, value):
        if isinstance(value, str):
            value = value.replace('\r\n', '\n')
        return super().to_python(value)


class ReviewForm(MaquetaFormMixin, forms.ModelForm):
    """Opinión del alumno (pantalla 10). CharField quita los espacios de los extremos."""

    texto = TextoField(
        label='Tu opinión',
        min_length=20,
        max_length=600,
        help_text='Entre 20 y 600 caracteres.',
        widget=forms.Textarea(attrs={
            'data-msg-required': 'Escribe tu opinión antes de enviarla.',
        }),
        error_messages={
            'required': 'Escribe tu opinión antes de enviarla.',
            'min_length': 'Tu opinión debe tener al menos 20 caracteres.',
            'max_length': 'Tu opinión no puede pasar de 600 caracteres.',
        },
    )

    class Meta:
        model = Review
        fields = ['texto']
