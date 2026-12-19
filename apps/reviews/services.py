from .models import Review, ReviewSettings

Nivel = ReviewSettings.QuienPuedeOpinar

AVISOS_SIN_PERMISO = {
    Nivel.MATRICULA_ACTIVADA: 'Podrás dejar tu opinión cuando tengas acceso al curso.',
    Nivel.MATRICULA_VIGENTE: 'Podrás dejar tu opinión mientras tengas acceso vigente al curso.',
    Nivel.CURSO_TERMINADO: (
        'Podrás dejar tu opinión cuando completes el curso y recibas tu certificado.'
    ),
}


def puede_opinar(user) -> bool:
    """Aplica el nivel elegido en la configuración de opiniones."""
    if not user.is_authenticated:
        return False

    nivel = ReviewSettings.load().quien_puede_opinar
    if nivel == Nivel.REGISTRADOS:
        return True
    if nivel == Nivel.MATRICULA_ACTIVADA:
        return user.enrollments.filter(active_access=True).exists()
    if nivel == Nivel.MATRICULA_VIGENTE:
        return user.enrollments.in_effect().exists()
    if nivel == Nivel.CURSO_TERMINADO:
        from core.soft_delete import certificado_vivo
        return user.enrollments.filter(certificado_vivo()).exists()
    return False


def ultima_opinion(user) -> Review | None:
    """La opinión más reciente del usuario, en cualquier estado."""
    return user.reviews.order_by('-creada_en', '-pk').first()


def puede_enviar(user) -> bool:
    """Tiene permiso y su última opinión no está pendiente de revisión."""
    if not puede_opinar(user):
        return False
    ultima = ultima_opinion(user)
    return ultima is None or ultima.estado != Review.Estado.PENDIENTE


def aviso_sin_permiso() -> str:
    """Texto para quien no puede opinar. Vacío si puede opinar cualquier registrado."""
    return AVISOS_SIN_PERMISO.get(ReviewSettings.load().quien_puede_opinar, '')


ESTADOS_EN_PANTALLA = {
    Review.Estado.PENDIENTE: 'pendiente',
    Review.Estado.APROBADA: 'publicada',
    Review.Estado.RECHAZADA: 'rechazada',
}


def contexto_opinion(user) -> dict:
    """Contexto de la pantalla 10 y de la tarjeta "Tu opinión" del perfil."""
    ultima = ultima_opinion(user)
    return {
        'opinion_estado': ESTADOS_EN_PANTALLA[ultima.estado] if ultima else 'no-enviada',
        'ultima_opinion': ultima,
        'puede_enviar': puede_enviar(user),
        'aviso_sin_permiso': None if puede_opinar(user) else aviso_sin_permiso(),
    }


def nombre_publico(user) -> str:
    """Firma de una opinión en la Home: "ana torres" → "Ana T.". Nunca usa el email."""
    palabras = (user.name or '').split()
    if not palabras:
        return ''
    nombre = palabras[0][0].upper() + palabras[0][1:]
    if len(palabras) == 1:
        return nombre
    return f'{nombre} {palabras[1][0].upper()}.'
