"""
Opciones de los textos legales (SPEC 05b).

Se definen aquí una sola vez para que las usen `pages.LegalDocument` y
`accounts.User` sin que `accounts` importe los modelos de `pages`.
"""

DOCUMENTOS = [
    ('privacidad', 'Política de privacidad'),
    ('terminos', 'Términos y condiciones'),
    ('consentimiento', 'Consentimiento de datos'),
]

AMBITOS = [
    ('latam', 'LATAM'),
    ('espana', 'España'),
]
