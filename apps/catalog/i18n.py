from django.conf import settings

SUPPORTED_LANGUAGES = ('es', 'en')
DEFAULT_LANGUAGE = 'es'


def get_content_language(user):
    """
    Único punto que decide el idioma del contenido para un usuario.

    - ENGLISH_ENABLED=False (por defecto): siempre 'es'.
    - ENGLISH_ENABLED=True: user.prefer_language si es 'es' o 'en'; si no, 'es'.
    """
    if not getattr(settings, 'ENGLISH_ENABLED', False):
        return DEFAULT_LANGUAGE
    lang = getattr(user, 'prefer_language', None)
    return lang if lang in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE
