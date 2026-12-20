"""SPEC 10 · consentimiento vigente: cuándo hay que volver a pedirlo."""
from apps.pages.models import LegalDocument
from apps.pages.services import ambito_del_visitante


def ambito_del_usuario(user, request):
    """El ámbito aceptado por el usuario; si no tiene, el del visitante (SPEC 05b)."""
    return user.consent_scope or ambito_del_visitante(request)


def consentimiento_pendiente(user, request):
    """
    El `LegalDocument` del consentimiento que el usuario debe aceptar, o `None`.

    Pendiente cuando el texto de su ámbito está publicado con `vigente_desde` y la
    versión del usuario es nula o anterior. Sin texto publicado no se pide nada.
    El staff y los superusuarios nunca tienen consentimiento pendiente.
    """
    if not user.is_authenticated or user.is_staff or user.is_superuser:
        return None
    documento = (
        LegalDocument.objects
        .filter(
            documento='consentimiento',
            ambito=ambito_del_usuario(user, request),
            publicado=True,
            vigente_desde__isnull=False,
        )
        .first()
    )
    if documento is None:
        return None
    if user.consent_version is None or user.consent_version < documento.vigente_desde:
        return documento
    return None
