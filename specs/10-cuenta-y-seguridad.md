# SPEC 10 — Cuenta y seguridad: fuerza bruta, límites de envío, registro con sesión y consentimiento vigente

> **Estado:** Implementado
> **Depende de:** SPEC 05b, SPEC 06
> **Fecha:** 2026-12-19
> **Objetivo:** Que el login resista la fuerza bruta, que el registro y la recuperación de contraseña no se puedan usar en masa, que el registro no se muestre con la sesión iniciada y que cada alumno acepte el consentimiento vigente antes de usar la parte privada.

---

## 1. Por qué existe esta spec

Resuelve los puntos 4, 15 y 18 de `specs/pendientes-para-afinar.md`, agrupados por tratar de la cuenta del alumno (acordado con el usuario el 2026-12-19).

- **Punto 18:** el login no tiene límite de intentos, y el registro y la recuperación de contraseña se pueden repetir sin fin. Cada recuperación envía un correo.
- **Punto 4:** con la sesión iniciada, `/accounts/register/` muestra el formulario de registro. El login ya redirige a Mi cuenta.
- **Punto 15:** cuando el admin publica una versión nueva del consentimiento, nadie vuelve a pedírsela a los usuarios registrados. El RGPD pide poder demostrar quién aceptó qué versión y cuándo, y hoy solo se guarda la última aceptación.

El reCAPTCHA del punto 18 se descarta para el registro (decisión del usuario). Se usará en los formularios de contacto, cuando se hagan (SPEC 11).

---

## 2. Alcance

**Dentro:**

- **Fuerza bruta en el login** con `django-axes`, en `/accounts/login/` y en `/admin/login/`:
  - se bloquea la combinación de correo e IP tras 5 fallos, durante 30 minutos;
  - un inicio de sesión correcto pone el contador a cero;
  - cuenta también los correos que no existen, para no revelar cuáles están registrados.
- **Pantalla de bloqueo:** la misma pantalla 03 (login) con el aviso de error `sysmsg` y enlace a recuperar la contraseña. En `/admin/login/`, el formulario del admin con el mismo mensaje.
- **Desbloqueo:** al pasar los 30 minutos, desde Admin → Axes → Access attempts y al terminar la recuperación de contraseña.
- **Solo se guardan los fallos**, nunca los inicios de sesión correctos. Un comando borra los de más de 30 días.
- **IP real detrás de un proxy:** configurable desde `.env`, para Caddy en producción (SPEC 08).
- **Caché compartida en PostgreSQL** (`DatabaseCache`) para los límites de envío.
- **Límite en recuperar contraseña:** 3 correos por hora por dirección y 10 por hora por IP. Por encima, se muestra la pantalla normal de "correo enviado" sin enviar nada.
- **Límite de registro:** 5 cuentas creadas por hora por IP. Por encima, el formulario muestra un error.
- **Registro con la sesión iniciada:** redirige a Mi cuenta. Recuperar contraseña sigue accesible con la sesión iniciada, porque Mi cuenta no tiene "cambiar contraseña".
- **Historial de consentimientos:** modelo nuevo con cada aceptación (registro y reaceptación), de solo lectura en el admin. Migración de datos con las aceptaciones que ya constan en cada usuario.
- **Correo de contacto en el texto legal:** campo nuevo en `LegalDocument`, que se edita en Admin → Textos legales.
- **Volver a aceptar el consentimiento:**
  - pantalla nueva `/accounts/consentimiento/`;
  - middleware que lleva a esa pantalla a todo usuario autenticado, no staff, con el consentimiento pendiente, salvo en las páginas públicas.
- README y `specs/pendientes-para-afinar.md`.

**Fuera (para specs futuras):**

- reCAPTCHA en el registro. Descartado por el usuario.
- reCAPTCHA en los formularios de contacto. Va con el formulario de contacto (SPEC 11, punto 10 de pendientes).
- "Cambiar contraseña" desde Mi cuenta.
- Darse de baja o borrar la cuenta desde la plataforma. La pantalla del consentimiento solo indica a qué correo escribir.
- Guardar el texto exacto de cada versión del consentimiento (instantáneas). Basta con el ámbito y la fecha de vigencia.
- Programar el comando de limpieza y fijar el proxy de Caddy en producción. Van en la SPEC 08.
- Diseño propio de la pantalla del consentimiento en la maqueta. Se arma con los componentes de las pantallas 02 y 03 y se pide a la maqueta como punto nuevo de pendientes.
- Avisar por correo de que hay una versión nueva del consentimiento.
- Límites en otros formularios (opinión, perfil).
- Redis u otro servicio de caché.

---

## 3. Modelo de datos

### 3.1 `apps/accounts/models.py` — `ConsentimientoAceptado` (nuevo)

```python
class ConsentimientoAceptado(models.Model):
    class Origen(models.TextChoices):
        REGISTRO = 'registro', 'Registro'
        REACEPTACION = 'reaceptacion', 'Nueva versión'
        MIGRACION = 'migracion', 'Anterior a la SPEC 10'

    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name='consentimientos')
    ambito = models.CharField(max_length=10, choices=AMBITOS)
    version = models.DateField(null=True, blank=True)  # vigente_desde aceptada; None si no estaba publicada
    aceptado_en = models.DateTimeField()
    origen = models.CharField(max_length=15, choices=Origen.choices)

    class Meta:
        ordering = ['-aceptado_en']
```

- Es un registro legal. No usa el borrado lógico y no entra en la cascada del usuario.
- Admin: listado y ficha de solo lectura, con filtros por ámbito y origen, y un inline de solo lectura en la ficha del usuario. Nadie puede añadir, cambiar ni eliminar registros.
- `User.consent_scope`, `User.consent_version` y `User.consent_date` siguen siendo la última aceptación. Se actualizan a la vez que se crea cada registro.
- Migración de datos: un registro con `origen=MIGRACION` por cada usuario con `accepted_consent=True`, copiando `consent_scope`, `consent_version` y `consent_date`. Los usuarios sin `consent_date` no reciben registro.
- No se guarda la IP (minimización de datos).

### 3.2 `apps/pages/models.py` — `LegalDocument`

Campo nuevo:

```python
correo_contacto = models.EmailField(
    'correo de contacto',
    blank=True,
    help_text='Solo se usa en el consentimiento: a dónde escribe quien no acepta la versión vigente.',
)
```

- Se edita en Admin → Textos legales, en los seis textos, aunque solo lo muestra la pantalla del consentimiento.
- Si está vacío, la pantalla no muestra la frase del correo.

### 3.3 Consentimiento pendiente

Función nueva `consentimiento_pendiente(user, request)` en `apps/accounts/services.py`:

- Ámbito: `user.consent_scope`. Si está vacío, el del visitante (`ambito_del_visitante(request)`, SPEC 05b).
- Devuelve el `LegalDocument` del consentimiento de ese ámbito si está publicado y tiene `vigente_desde`, y además `user.consent_version` es nula o anterior a `vigente_desde`.
- En cualquier otro caso, devuelve `None`. Sin texto publicado no se pide nada.
- Los usuarios staff o superusuarios nunca tienen consentimiento pendiente.

### 3.4 `apps/accounts/middleware.py` — `ConsentimientoMiddleware` (nuevo)

- Va en `MIDDLEWARE` después de `AuthenticationMiddleware` y antes de `EnrollmentMiddleware`.
- Solo actúa con un usuario autenticado y con consentimiento pendiente (3.3).
- Lista de rutas que siempre pasan (lista blanca): `/` (Home), `/legal/`, `/accounts/logout/`, `/accounts/consentimiento/`, `/accounts/password-reset/`, `/static/`, `/media/` y `/admin/`.
- Cualquier otra ruta redirige a `/accounts/consentimiento/?next=<ruta>`. Así queda cubierta también cualquier página privada nueva.

### 3.5 Pantalla del consentimiento (`/accounts/consentimiento/`)

- Vista `ConsentimientoView` (requiere sesión), URL con nombre `accounts:consentimiento` y plantilla `templates/accounts/consentimiento.html`.
- Sin consentimiento pendiente, redirige a `next` (si es una URL segura) o a Mi cuenta.
- Tarjeta de las pantallas 02 y 03:
  - título "Acepta el consentimiento vigente";
  - texto "Actualizamos el texto de consentimiento el {vigente_desde}. Para seguir usando la plataforma, léelo y acéptalo.";
  - enlace "Leer el texto de consentimiento" a `/legal/consentimiento/<ámbito>/`, en una pestaña nueva;
  - casilla obligatoria "Acepto el tratamiento de mis datos según el texto de consentimiento.", con el mismo error que el registro;
  - botón principal "Aceptar" y enlace "Cerrar sesión";
  - si hay `correo_contacto`: "Si no estás de acuerdo, escríbenos a {correo} para darte de baja.".
- Al aceptar: guarda en el usuario el ámbito, la versión y la fecha (3.1), crea el registro con `origen=REACEPTACION` y redirige a `next` o a Mi cuenta.

### 3.6 `django-axes`

En `requirements.txt`: `django-axes[ipware]`, con la versión fijada al instalarla (9.x admite Django 5.2).

En `core/settings.py`:

| Ajuste | Valor |
| --- | --- |
| `INSTALLED_APPS` | `axes` |
| `MIDDLEWARE` | `axes.middleware.AxesMiddleware`, al final |
| `AUTHENTICATION_BACKENDS` | `axes.backends.AxesBackend` primero, luego `ModelBackend` |
| `AXES_FAILURE_LIMIT` | `5` |
| `AXES_COOLOFF_TIME` | `timedelta(minutes=30)` |
| `AXES_LOCKOUT_PARAMETERS` | `[['username', 'ip_address']]` |
| `AXES_RESET_ON_SUCCESS` | `True` |
| `AXES_USERNAME_FORM_FIELD` | `'username'` (el login y el admin envían el correo en ese campo; sin esto axes usa `USERNAME_FIELD` y no bloquea por correo) |
| `AXES_DISABLE_ACCESS_LOG` | `True` (no guarda los inicios de sesión correctos) |
| `AXES_LOCKOUT_CALLABLE` | `'apps.accounts.lockout.respuesta_bloqueo'` |
| `AXES_IPWARE_PROXY_COUNT` | de `.env` (`AXES_IPWARE_PROXY_COUNT`). Vacía en local. `1` detrás de Caddy (SPEC 08) |

`apps/accounts/lockout.py` — `respuesta_bloqueo(request, credentials)`:

- En `/admin/`: el formulario de login del admin con el error.
- En el resto: la plantilla `accounts/login.html` con el formulario vacío y el aviso, con estado 429.
- Texto: "Demasiados intentos fallidos. Vuelve a intentarlo en 30 minutos o recupera tu contraseña.", con enlace a `accounts:password_reset`.

**Desbloqueo al recuperar la contraseña:** cuando `UserPasswordResetConfirmView` guarda la contraseña nueva, se llama a `axes.utils.reset(username=<correo>)`. Con eso se borran los bloqueos de ese correo desde cualquier IP.

**Limpieza:** comando nuevo `limpiar_intentos_acceso` (`apps/accounts/management/commands/`). Borra los `AccessAttempt` y `AccessFailureLog` de más de 30 días. Con `--dry-run`, solo los cuenta. La SPEC 08 lo programa a diario.

### 3.7 Caché y límites de envío

En `core/settings.py`:

```python
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.db.DatabaseCache',
        'LOCATION': 'cache_django',
    }
}
```

- `docker/entrypoint.sh` ejecuta `python manage.py createcachetable` después de `migrate`.

`apps/accounts/limites.py`:

- `superado(clave, maximo, ventana_segundos)`: suma 1 al contador de `clave` en la caché y devuelve `True` si pasa de `maximo` dentro de la ventana.
- `ip_cliente(request)`: la IP que usa axes (misma configuración de proxy).
- Constantes:

| Constante | Valor |
| --- | --- |
| `RESET_POR_CORREO` | 3 por hora |
| `RESET_POR_IP` | 10 por hora |
| `REGISTROS_POR_IP` | 5 por hora |

Comportamiento:

- **Recuperar contraseña** (`UserPasswordResetView.form_valid`):
  - el correo se normaliza a minúsculas para la clave;
  - si se supera alguno de los dos límites, no se envía el correo, se registra un aviso en el log (sin el correo completo) y se redirige igual a `password_reset_done`;
  - la respuesta es la misma con o sin límite, y con el correo registrado o no.
- **Registro** (`RegisterView`):
  - antes de crear la cuenta, si la IP ya creó 5 cuentas en la última hora, el formulario muestra el error general "Demasiados registros desde tu conexión. Inténtalo más tarde." y no crea nada;
  - el contador solo suma cuando la cuenta se crea.

---

## 4. Plan de implementación

1. **Registro con la sesión iniciada (punto 4).**
   - `RegisterView`: un usuario autenticado que entra (GET o POST) se redirige a `accounts:profile`.
   - Tests nuevos: con la sesión iniciada, GET y POST redirigen a Mi cuenta y no crean nada; sin sesión, el registro funciona como hoy; recuperar contraseña con la sesión iniciada responde 200.
2. **django-axes: instalación y configuración.**
   - `requirements.txt`, `INSTALLED_APPS`, `MIDDLEWARE`, `AUTHENTICATION_BACKENDS`, los ajustes de 3.6 y sus migraciones.
   - `AXES_IPWARE_PROXY_COUNT` en `.env.example`, con un comentario.
   - Adaptar los tests existentes que usan `self.client.login(...)` (ver Riesgos).
   - Tests nuevos:
     - 5 fallos con el mismo correo y la misma IP bloquean, y el sexto intento con la contraseña correcta tampoco entra;
     - el mismo correo desde otra IP entra;
     - un correo inexistente se bloquea igual que uno registrado;
     - un inicio de sesión correcto antes del quinto fallo pone el contador a cero;
     - `/admin/login/` se bloquea con las mismas reglas;
     - no se crea ningún `AccessLog` al iniciar sesión.
3. **Pantalla de bloqueo.**
   - `apps/accounts/lockout.py` y el aviso `sysmsg` en `templates/accounts/login.html`.
   - Tests nuevos: el bloqueado ve la 03 con estado 429, el texto y el enlace a recuperar; en `/admin/login/`, el formulario del admin con el error; el mensaje es el mismo con un correo inexistente.
4. **Desbloqueo y limpieza.**
   - Reset de axes al confirmar la contraseña nueva (3.6).
   - Comando `limpiar_intentos_acceso`.
   - Tests nuevos:
     - tras bloquearse, recuperar la contraseña desbloquea ese correo;
     - borrar el `AccessAttempt` en el admin desbloquea;
     - pasados 30 minutos (fecha manipulada) se vuelve a entrar;
     - el comando borra los de más de 30 días y conserva los recientes;
     - `--dry-run` no borra nada.
5. **Caché compartida y límite en recuperar contraseña.**
   - `CACHES`, `createcachetable` en `docker/entrypoint.sh` y `apps/accounts/limites.py`.
   - `UserPasswordResetView` aplica los límites (3.7).
   - Tests nuevos:
     - el cuarto envío en una hora al mismo correo no manda correo (`mail.outbox`) y redirige a `password_reset_done`;
     - el undécimo desde la misma IP con correos distintos tampoco;
     - el límite por correo no distingue mayúsculas;
     - la respuesta es idéntica con un correo inexistente;
     - pasada la hora (caché limpiada) se vuelve a enviar.
6. **Límite de registro por IP.**
   - `RegisterView` aplica `REGISTROS_POR_IP` (3.7).
   - Tests nuevos: la sexta cuenta desde la misma IP en una hora no se crea y muestra el error; desde otra IP sí; un registro con errores de formulario no suma al contador.
7. **Historial de consentimientos.**
   - `ConsentimientoAceptado` (3.1), migración del esquema y migración de datos.
   - `RegisterForm.save()` crea el registro con `origen=REGISTRO`, también con la versión nula.
   - Admin de solo lectura e inline en la ficha del usuario.
   - Tests nuevos: el registro crea su historial con el ámbito y la versión; con el texto sin publicar, la versión queda nula; la migración de datos crea uno por usuario con consentimiento y ninguno para los demás; el admin no permite añadir, cambiar ni eliminar.
8. **Correo de contacto en el texto legal.**
   - `LegalDocument.correo_contacto` (3.2), migración y admin.
   - Tests nuevos: el campo se guarda desde el admin y acepta quedar vacío.
9. **Pantalla del consentimiento.**
   - `consentimiento_pendiente()` (3.3), `ConsentimientoView`, la URL y la plantilla (3.5).
   - Tests nuevos:
     - pendiente con la versión anterior, sin versión y sin ámbito (usa el del visitante);
     - no pendiente con la versión vigente, con el texto sin publicar y para el staff;
     - aceptar actualiza el usuario, crea el historial y redirige a `next`;
     - no aceptar la casilla muestra el error;
     - un `next` externo se ignora;
     - la frase del correo aparece solo con `correo_contacto`;
     - sin nada pendiente, la pantalla redirige a Mi cuenta.
10. **Middleware del consentimiento.**
    - `ConsentimientoMiddleware` (3.4) en `MIDDLEWARE`.
    - Tests nuevos:
      - con el consentimiento pendiente, `/curso/…`, `/accounts/profile/`, la opinión y la descarga de certificados redirigen a la pantalla con `next`;
      - la Home, `/legal/…`, cerrar sesión y recuperar contraseña responden sin redirigir;
      - el staff pasa;
      - un usuario sin sesión no se ve afectado;
      - tras aceptar, se entra al curso.
11. **README y pendientes.**
    - README:
      - sección nueva "Seguridad de la cuenta": bloqueo del login, desbloqueo, límites de envío, `DatabaseCache`, `createcachetable`, `AXES_IPWARE_PROXY_COUNT` y el comando `limpiar_intentos_acceso`;
      - en "Textos legales": volver a aceptar el consentimiento, el historial y `correo_contacto`;
      - en "Borrado lógico": `ConsentimientoAceptado` no se elimina, y borrar un `AccessAttempt` es un borrado real.
    - `specs/pendientes-para-afinar.md`:
      - puntos 4, 15 y 18: resueltos en la SPEC 10; en el 18, el reCAPTCHA del registro queda descartado;
      - punto 10: el formulario de contacto lleva reCAPTCHA (SPEC 11);
      - punto 17: la SPEC 08 programa también `limpiar_intentos_acceso` y fija `AXES_IPWARE_PROXY_COUNT=1` detrás de Caddy;
      - punto nuevo 23 "Diseño de la pantalla «Acepta el consentimiento vigente» en la maqueta" (origen: SPEC 10).

---

## 5. Criterios de aceptación

- [x] `docker compose exec web python manage.py test` pasa sin fallos.
- [x] `makemigrations --check` no detecta cambios pendientes.
- [x] Un usuario con la sesión iniciada que entra en `/accounts/register/` acaba en Mi cuenta.
- [x] Recuperar contraseña sigue accesible con la sesión iniciada.
- [x] Tras 5 fallos con el mismo correo desde la misma IP, el login queda bloqueado 30 minutos, también con la contraseña correcta.
- [x] El mismo correo desde otra IP puede iniciar sesión.
- [x] Un correo inexistente se bloquea igual y muestra el mismo mensaje.
- [x] El bloqueado ve la pantalla 03 con "Demasiados intentos fallidos. Vuelve a intentarlo en 30 minutos o recupera tu contraseña." y el enlace a recuperar.
- [x] `/admin/login/` se bloquea con las mismas reglas y muestra el motivo, sin error 500.
- [x] Recuperar la contraseña desbloquea el correo.
- [x] Borrar el intento en Admin → Axes → Access attempts desbloquea.
- [x] No se guarda ningún registro de los inicios de sesión correctos.
- [x] `limpiar_intentos_acceso` borra los intentos de más de 30 días y conserva los recientes.
- [x] Más de 3 recuperaciones por hora al mismo correo, o más de 10 desde la misma IP, no envían correo y muestran la misma pantalla de "correo enviado".
- [x] Más de 5 cuentas por hora desde la misma IP no se crean y el formulario muestra el error.
- [x] Los contadores se comparten entre procesos: viven en PostgreSQL (`DatabaseCache`), y `createcachetable` se ejecuta al arrancar el contenedor.
- [x] Cada registro y cada reaceptación crean un `ConsentimientoAceptado` con el ámbito, la versión y la fecha.
- [x] Los usuarios que ya tenían consentimiento tienen un registro con origen "Anterior a la SPEC 10".
- [x] El historial se ve en el admin y no se puede añadir, cambiar ni eliminar.
- [x] Al publicar una `vigente_desde` posterior a la del alumno, el alumno no entra a ninguna página privada hasta aceptarla.
- [x] Con el consentimiento pendiente, la Home, los textos legales, cerrar sesión y recuperar contraseña siguen accesibles.
- [x] Un usuario sin ámbito ve el consentimiento del ámbito del visitante, y al aceptar se guarda en su perfil.
- [x] El staff nunca ve la pantalla del consentimiento.
- [x] Sin consentimiento publicado en el ámbito del alumno, no se le pide nada.
- [x] Con `correo_contacto`, la pantalla muestra "Si no estás de acuerdo, escríbenos a {correo} para darte de baja."; sin él, no muestra la frase.
- [x] Tras aceptar, el alumno vuelve a la página que había pedido.
- [x] El README explica el bloqueo, los límites, la caché y el consentimiento vigente.
- [x] `specs/pendientes-para-afinar.md` marca los puntos 4, 15 y 18 como resueltos, actualiza el 10 y el 17 y tiene el punto nuevo 23.

---

## 6. Decisiones

- **Sí:** `django-axes` para la fuerza bruta. Guarda los intentos en PostgreSQL, así que no necesita Redis. Protege también `/admin/`, se desbloquea desde el admin y lee la IP real detrás de un proxy.
- **No:** `django-ratelimit` ni una implementación propia para el login. El bloqueo, el desbloqueo y su admin habría que hacerlos a mano.
- **Sí:** bloquear la combinación de correo e IP, con 5 fallos y 30 minutos. Los alumnos son empleados que pueden compartir la IP de su oficina. Bloquear solo por IP los bloquearía entre sí, y bloquear solo por correo dejaría a cualquiera bloquear a un alumno a propósito.
- **Sí:** desbloqueo por tiempo, desde el admin y al recuperar la contraseña. Quien recupera la contraseña demuestra ser el dueño del correo.
- **Sí:** la pantalla 03 con el aviso `sysmsg`, en lugar de una página de bloqueo propia que la maqueta no tiene.
- **Sí:** guardar solo los fallos y borrarlos a los 30 días. Las IP son datos personales (RGPD), y los inicios correctos no aportan a la protección.
- **Sí:** `DatabaseCache` para los límites de envío. Se comparte entre los procesos de Gunicorn y no añade servicios. La caché en memoria no se comparte, y Redis sería un servicio más en la EC2.
- **Sí:** al superar el límite de recuperación, misma pantalla de "correo enviado". Así no revela si el correo existe ni si está limitado.
- **No:** reCAPTCHA en el registro (decisión del usuario). Lo sustituye el límite de 5 cuentas por hora por IP. Las cuentas falsas no acceden al curso sin matrícula.
- **Sí:** reCAPTCHA en los formularios de contacto, cuando se hagan (SPEC 11).
- **No:** campo trampa (*honeypot*) en el registro. No se pidió, y el límite por IP basta para el volumen esperado.
- **Sí:** el registro con la sesión iniciada redirige a Mi cuenta, como el login.
- **No:** bloquear recuperar contraseña con la sesión iniciada. Es la única forma de cambiar la contraseña.
- **Sí:** pedir el consentimiento cuando su `vigente_desde` es posterior a la versión del alumno. La fecha solo cambia con cambios relevantes, no con una errata (SPEC 05b).
- **Sí:** bloquear todo lo privado hasta aceptar, con una lista blanca de rutas públicas. Una página privada nueva queda protegida sin tocar el middleware.
- **Sí:** el staff queda exento, para no quedarse fuera del admin.
- **Sí:** los usuarios sin ámbito usan el del visitante, y se guarda al aceptar. Es la misma regla del pie y del registro.
- **Sí:** historial `ConsentimientoAceptado` sin borrado lógico. Es la prueba ante el RGPD de quién aceptó qué versión y cuándo.
- **No:** guardar la IP en el historial, ni instantáneas del texto. El ámbito y la fecha de vigencia identifican la versión.
- **Sí:** `correo_contacto` en `LegalDocument`, por ámbito. LATAM y España pueden tener responsables distintos, y es un dato legal.
- **No:** baja de la cuenta desde la plataforma. La pantalla solo indica a qué correo escribir.

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| `AxesBackend` exige `request` en `authenticate()`, y `self.client.login()` de los tests no lo pasa: muchos tests existentes fallarían. | En el paso 2, cambiar esos tests a `force_login()` cuando no prueban el login, o desactivar axes en los tests que lo necesiten con `override_settings(AXES_ENABLED=False)`. Comprobar la recomendación de la versión instalada. |
| En producción, sin `AXES_IPWARE_PROXY_COUNT=1`, todos los alumnos tienen la IP de Caddy: un solo correo mal escrito no bloquea a otros (la combinación lo evita), pero los límites por IP de recuperación y registro se compartirían entre todos. | Ajuste documentado en `.env.example` y en el punto 17 de pendientes. La SPEC 08 lo comprueba al desplegar. |
| La tabla de la caché no existe en un entorno nuevo y los límites dan error 500. | `createcachetable` en `docker/entrypoint.sh`, después de `migrate`. El test runner de Django la crea en los tests. |
| El middleware deja fuera, sin querer, una ruta que debía ser pública, o deja pasar una privada. | Lista blanca explícita y tests para cada ruta pública y para las privadas principales. |
| Redirecciones en bucle entre la pantalla del consentimiento, el login y Mi cuenta. | La pantalla y cerrar sesión están en la lista blanca. Sin nada pendiente, la pantalla redirige y no vuelve a pedir. |
| `next` usado para redirigir a otro sitio. | Solo se sigue si `url_has_allowed_host_and_scheme` lo acepta. Si no, va a Mi cuenta. |

---

## Lo que **no** está en esta spec

- reCAPTCHA en el registro (descartado) y en el contacto (SPEC 11).
- "Cambiar contraseña" en Mi cuenta.
- Baja o borrado de la cuenta por el alumno.
- Instantáneas del texto del consentimiento y correo de aviso de una versión nueva.
- Programar la limpieza y configurar el proxy en producción (SPEC 08).
- Diseño de la pantalla del consentimiento en la maqueta (punto nuevo 23 de pendientes).
- Límites en otros formularios y Redis.
