"""
SPEC 10 · límites de envío (recuperar contraseña y registro). SPEC 11 · contacto.

Los contadores viven en la caché por defecto, que es `DatabaseCache` (PostgreSQL):
así se comparten entre los procesos de Gunicorn sin añadir servicios.

Cada contador es una ventana fija: empieza con el primer evento y caduca
`ventana_segundos` después. Los correos no aparecen en las claves: se usa su hash.
"""
import hashlib
import time

from axes.helpers import get_client_ip_address
from django.core.cache import cache

HORA = 60 * 60

# (máximo, ventana en segundos)
RESET_POR_CORREO = (3, HORA)
RESET_POR_IP = (10, HORA)
REGISTROS_POR_IP = (5, HORA)
CONTACTO_POR_IP = (5, HORA)  # SPEC 11: solo cuentan los mensajes guardados.

PREFIJO = 'limites'


def clave(*partes):
    return ':'.join([PREFIJO, *[str(p) for p in partes]])


def clave_correo(tipo, email):
    resumen = hashlib.sha256(email.strip().lower().encode('utf-8')).hexdigest()
    return clave(tipo, 'correo', resumen)


def clave_ip(tipo, ip):
    return clave(tipo, 'ip', ip or 'desconocida')


def _leer(clave_cache, ahora):
    datos = cache.get(clave_cache)
    if not datos or datos['expira'] <= ahora:
        return None
    return datos


def sumar(clave_cache, ventana_segundos):
    """Suma 1 al contador y devuelve el total dentro de la ventana."""
    ahora = time.time()
    datos = _leer(clave_cache, ahora) or {'n': 0, 'expira': ahora + ventana_segundos}
    datos['n'] += 1
    # `incr()` de la caché reinicia la caducidad al valor por defecto: se guarda
    # el contador con lo que le queda de ventana.
    cache.set(clave_cache, datos, timeout=max(1, int(datos['expira'] - ahora)))
    return datos['n']


def alcanzado(clave_cache, maximo):
    """True si el contador ya llegó a `maximo` dentro de su ventana. No suma."""
    datos = _leer(clave_cache, time.time())
    return bool(datos) and datos['n'] >= maximo


def superado(clave_cache, maximo, ventana_segundos):
    """Suma 1 al contador de `clave_cache` y devuelve True si pasa de `maximo` dentro de la ventana."""
    return sumar(clave_cache, ventana_segundos) > maximo


def ip_cliente(request):
    """La IP que usa axes (misma configuración de proxy: AXES_IPWARE_PROXY_COUNT)."""
    return get_client_ip_address(request)


def correo_enmascarado(email):
    """Para el log: 'a***@empresa.com'. Nunca el correo completo."""
    usuario, _, dominio = (email or '').partition('@')
    return f'{usuario[:1]}***@{dominio}' if dominio else '***'
