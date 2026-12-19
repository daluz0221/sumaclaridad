from .services import ambito_del_visitante


def legal(request):
    """Ámbito legal del visitante para el pie, el registro y la cuenta (SPEC 05b)."""
    return {'ambito_legal': ambito_del_visitante(request)}
