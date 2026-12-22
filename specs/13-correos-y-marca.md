# SPEC 13 — Correos y marca: correos HTML con la marca Suma Claridad y retirada de "Jefes a Punto"

> **Estado:** Borrador
> **Depende de:** SPEC 04, SPEC 05, SPEC 06, SPEC 10, SPEC 11, SPEC 12
> **Fecha:** 2026-12-21
> **Objetivo:** Que todos los correos de la plataforma (recuperar contraseña, aviso de caducidad, copia del contacto y el nuevo de bienvenida) se envíen en HTML con la marca Suma Claridad y una versión de texto plano, y que el nombre anterior "Jefes a Punto" desaparezca de la plataforma y del código.

---

## 1. Por qué existe esta spec

Resuelve los puntos 3 y 12 de `specs/pendientes-para-afinar.md`. Van juntos porque los dos tocan los correos: el asunto de recuperación y el remitente por defecto todavía usan el nombre anterior.

- **Punto 3:** hay tres correos y los tres son de texto plano sin diseño:
  - recuperar contraseña (`templates/accounts/password_reset_email.html`, que en realidad es texto, y `password_reset_subject.txt`);
  - aviso de caducidad (`templates/notifications/aviso_caducidad_email.txt` y `aviso_caducidad_subject.txt`, SPEC 04);
  - copia del mensaje de contacto al negocio (`templates/contact/correo_contacto.txt` y `correo_contacto_subject.txt`, SPEC 11).
  - Cada uno se monta de una forma distinta: `PasswordResetForm.send_mail`, `send_mail` y `EmailMessage`.
- **Punto 12:** "Jefes a Punto" sigue en:
  - el asunto "Restablecer clave — Jefes a Punto", que ve el alumno;
  - el remitente por defecto `no-reply@jefesapunto.com` (`core/settings.py` y `.env.example`);
  - la ayuda de `Resource.pdf_ref` (`apps/catalog/models.py`);
  - el título del `README.md`, el nombre y el usuario de la base de datos de `.env.example`;
  - los datos de los tests de `accounts`, `catalog`, `documents`, `enrollment` y `notifications`.

La maqueta no tiene diseño de correo. El diseño se deriva de sus colores, su tipografía y su botón principal (decisión del usuario).

---

## 2. Alcance

**Dentro:**

- **Base común de correo** (`templates/emails/base.html`) con cabecera y pie de marca, estilos en línea escritos a mano y maquetación con tablas de 600 px.
- **Cuatro correos**, cada uno con asunto, texto plano y HTML:
  - recuperar contraseña;
  - aviso de caducidad;
  - copia del mensaje de contacto al negocio;
  - **bienvenida al registrarse** (nuevo).
- **Un servicio único de envío** (`apps/notifications/correos.py`) que usan los cuatro.
- **Vista previa para el staff** de cada correo, en HTML y en texto, con datos de ejemplo.
- **Retirar "Jefes a Punto"** del asunto, del remitente por defecto, de `.env.example`, del README, de la ayuda de `pdf_ref` y de los tests.
- README y `specs/pendientes-para-afinar.md`.

**Fuera:**

- Proveedor de correo real (Resend, SES o SMTP), SPF, DKIM y la prueba de envío en Gmail, Outlook y Apple Mail: SPEC 08 (decisión del usuario).
- Aviso al negocio de una reseña recibida. Si hace falta, va en otra spec.
- Diseño de correo hecho por el diseñador. Si llega, se integra con el resto de la maqueta (futura SPEC 15).
- Renombrar la base de datos local: el `.env` local y el volumen de Docker no se tocan.
- Cambiar el slug de los cursos existentes con `jefes-a-punto`: se cambia a mano desde el admin, sin redirecciones.
- Las migraciones antiguas, las specs cerradas, `maquetas_app/` y `Plan_Accion_Produccion.pdf`: son historial.
- Correos en inglés: el inglés está apagado (SPEC 02).
- Registrar la copia del contacto en `SentEmail`: sigue como en la SPEC 11, con el fallo solo en el log.

---

## 3. Modelo de datos

### 3.1 `apps/notifications/models.py` — `SentEmail.Tipo`

Se añade un valor a las opciones:

```python
class Tipo(models.TextChoices):
    RESET = 'reset', 'Recuperación de contraseña'
    CADUCIDAD = 'caducidad', 'Aviso de caducidad'
    BIENVENIDA = 'bienvenida', 'Bienvenida'
    OTRO = 'otro', 'Otro'
```

- Migración nueva, solo de `choices`.
- `cuerpo` sigue guardando la versión de **texto plano**. El HTML no se guarda: se puede volver a generar desde la plantilla.

### 3.2 `apps/catalog/models.py` — ayuda de `Resource.pdf_ref`

- `help_text` pasa de `pdfs/jefes-a-punto/bienvenida/guia-1.pdf` a `pdfs/suma-claridad/bienvenida/guia-1.pdf`.
- Migración nueva, solo de `help_text`. El campo sigue oculto en el admin (SPEC 12).

### 3.3 Plantillas (`templates/emails/`)

Cada correo tiene una carpeta con tres archivos. Las plantillas actuales se mueven aquí y se borran de su sitio anterior.

```
templates/emails/
├── base.html
├── base.txt
├── recuperar_contrasena/   asunto.txt · cuerpo.txt · cuerpo.html
├── aviso_caducidad/        asunto.txt · cuerpo.txt · cuerpo.html
├── copia_contacto/         asunto.txt · cuerpo.txt · cuerpo.html
└── bienvenida/             asunto.txt · cuerpo.txt · cuerpo.html
```

| Antes | Después |
| --- | --- |
| `accounts/password_reset_subject.txt` | `emails/recuperar_contrasena/asunto.txt` |
| `accounts/password_reset_email.html` (texto) | `emails/recuperar_contrasena/cuerpo.txt` |
| `notifications/aviso_caducidad_subject.txt` | `emails/aviso_caducidad/asunto.txt` |
| `notifications/aviso_caducidad_email.txt` | `emails/aviso_caducidad/cuerpo.txt` |
| `contact/correo_contacto_subject.txt` | `emails/copia_contacto/asunto.txt` |
| `contact/correo_contacto.txt` | `emails/copia_contacto/cuerpo.txt` |

- Los `cuerpo.txt` y los `asunto.txt` llevan `{% autoescape off %}`, como hoy.
- Los `cuerpo.html` extienden `emails/base.html`. Los `cuerpo.txt` extienden `emails/base.txt`.

### 3.4 Diseño de `emails/base.html`

Derivado de `maqueta_sumaclaridad/css/styles.css`. Todo con estilos en línea y tablas, sin CSS externo, sin `<style>` del que dependa la maquetación y sin imágenes.

| Parte | Diseño |
| --- | --- |
| Fondo | `#F3EDE2` (`--papel`). |
| Contenedor | Tabla centrada de 600 px como mucho, al 100 % en móvil. |
| Cabecera | Fondo `#2C3328` (`--exhibicion`), "Suma Claridad" como texto en `#F7F4EE` (`--blanco`) con `"Bodoni Moda", Didot, Georgia, serif`, y una línea de 4 px en `#97D45C` (`--lima`) debajo. |
| Cuerpo | Fondo `#F7F4EE`, texto `#1A1A1A` (`--tinta`) con `Poppins, Arial, Helvetica, sans-serif`, 16 px y altura de línea 1.6. |
| Botón | Enlace con aspecto de `.btn--primary`: fondo `#1A1A1A`, texto `#F7F4EE`, 600, 15 px, radio de 10 px y 52 px de alto. Debajo, el enlace completo en texto, por si el botón no se ve. |
| Pie | Texto `#3A3A38` (`--tinta-suave`) de 13 px: "Suma Claridad", el enlace a `SITE_URL` y el motivo del correo. |

Bloques que rellena cada correo: `preheader` (texto oculto que se ve en la bandeja de entrada), `titulo`, `contenido` y `motivo` (la frase del pie).

`emails/base.txt` lleva la misma estructura en texto: el contenido, una línea en blanco, "—", "Suma Claridad · {SITE_URL}" y el motivo.

### 3.5 Contenido de cada correo

Los textos se basan en los actuales. "Clave" pasa a "contraseña", como en las pantallas.

| Correo | Asunto | Contenido | Botón | Motivo (pie) |
| --- | --- | --- | --- | --- |
| Recuperar contraseña | "Restablece tu contraseña — Suma Claridad" | El texto actual. | "Crear contraseña nueva" → enlace de `password_reset_confirm`. | "Recibes este correo porque alguien pidió restablecer la contraseña de tu cuenta. Si no fuiste tú, ignóralo." |
| Aviso de caducidad | El actual: "Tu acceso a {curso} caduca el {fecha}". | El texto actual. | "Ir a mi curso" → `{enlace}`. | "Recibes este correo porque tienes una matrícula activa en Suma Claridad." |
| Copia del contacto | El actual: "Nuevo mensaje de contacto: {nombre}". | El texto actual, con el mensaje en un recuadro. | "Abrir en el admin" → `{admin_url}`. | "Copia del formulario de contacto de {SITE_URL}." |
| Bienvenida | "Te damos la bienvenida a Suma Claridad" | "Hola, {nombre}:" / "Tu cuenta en Suma Claridad ya está creada." / "Desde Mi cuenta verás tus cursos y tus certificados." | "Ir a Mi cuenta" → `SITE_URL` + `accounts:profile`. | "Recibes este correo porque creaste una cuenta en Suma Claridad con esta dirección." |

### 3.6 Servicio de envío (`apps/notifications/correos.py`, nuevo)

- **Constante `CORREOS`**: los cuatro nombres de carpeta (`recuperar_contrasena`, `aviso_caducidad`, `copia_contacto`, `bienvenida`).
- **`renderizar(nombre, contexto)`** → `(asunto, texto, html)`.
  - Añade al contexto `site_url` (`settings.SITE_URL`).
  - El asunto se deja en una línea, como hoy.
- **`enviar(nombre, contexto, destinatarios, *, tipo=None, reply_to=None)`**:
  - `EmailMultiAlternatives` con el texto como cuerpo y el HTML como alternativa `text/html`, desde `DEFAULT_FROM_EMAIL`.
  - Con `tipo`, registra el envío en `SentEmail` con `registrar_correo` (éxito o fallo con el error).
  - Si falla, **relanza la excepción**. Cada llamador decide qué hacer, como hoy.

Quién lo usa:

| Correo | Llamador | Si falla |
| --- | --- | --- |
| Recuperar contraseña | `send_mail` de `apps/accounts/forms.py` (el form de recuperar contraseña). Usa el contexto que da Django y deja de llamar a `super().send_mail`. | Como hoy: sube la excepción y queda en `SentEmail` con éxito falso. |
| Aviso de caducidad | `enviar_aviso_caducidad` (`apps/notifications/services.py`). | Como hoy: sube, la matrícula no se marca y el comando termina con código 1. |
| Copia del contacto | `enviar_copia` (`apps/contact/views.py`), con `reply_to` al visitante y sin `tipo`. | Como hoy: log y devuelve `False`. |
| Bienvenida | `enviar_bienvenida(user)` (nuevo, en `apps/notifications/services.py`), llamado desde `RegisterView.form_valid` después de crear la cuenta y de iniciar la sesión. | La cuenta se crea igual y el alumno entra (decisión del usuario). El fallo queda en el log y en `SentEmail` con éxito falso. |

`UserPasswordResetView` deja de usar `email_template_name` y `subject_template_name`: el form ya no los necesita.

### 3.7 Vista previa para el staff

- **URL:** `/admin/correos/` (lista) y `/admin/correos/<nombre>/` (un correo), declaradas en `core/urls.py` antes de `admin.site.urls`.
- **Acceso:** `staff_member_required`. Un usuario que no es staff va al login del admin.
- **Lista:** los cuatro correos, con su asunto de ejemplo y enlaces a "HTML" y "Texto".
- **Un correo:** el HTML tal cual se envía. Con `?formato=texto`, el texto plano como `text/plain`. Un nombre que no está en `CORREOS` da 404.
- **Datos de ejemplo** (`apps/notifications/ejemplos.py`): un contexto fijo por correo ("Ana Pérez", el curso "Suma Claridad", una fecha a 15 días, un mensaje de contacto de ejemplo, enlaces con `SITE_URL`). No lee ni escribe la base de datos y no envía nada.

### 3.8 Ajustes

| Ajuste | Antes | Después |
| --- | --- | --- |
| `DEFAULT_FROM_EMAIL` (por defecto en `core/settings.py` y en `.env.example`) | `no-reply@jefesapunto.com` | `Suma Claridad <no-reply@sumaclaridad.com>` |
| `POSTGRES_DB` y `POSTGRES_USER` en `.env.example` | `jefesapunto` | `sumaclaridad` |

- El `.env` local **no** se cambia: con el volumen de Docker ya creado, cambiar el nombre no renombra la base de datos.
- El dominio `sumaclaridad.com` lo confirma el cliente (punto 13 de pendientes). Si es otro, solo cambia la variable.

---

## 4. Plan de implementación

1. **Servicio de envío y base de correo.**
   - `templates/emails/base.html` y `base.txt` (3.4).
   - `apps/notifications/correos.py` con `CORREOS`, `renderizar` y `enviar` (3.6).
   - `SentEmail.Tipo.BIENVENIDA` y su migración (3.1).
   - Tests nuevos:
     - `enviar` manda un correo con cuerpo de texto y una alternativa `text/html`, desde `DEFAULT_FROM_EMAIL`;
     - con `tipo`, deja un `SentEmail` con éxito verdadero, o con éxito falso y el error si el backend falla, y relanza la excepción;
     - sin `tipo`, no crea `SentEmail`;
     - el asunto sale en una sola línea.
2. **Aviso de caducidad.**
   - Mover sus plantillas a `emails/aviso_caducidad/` y crear `cuerpo.html` (3.3, 3.5).
   - `enviar_aviso_caducidad` usa `enviar`.
   - Ajustar los tests existentes de `notifications` y añadir: el correo lleva HTML con el botón "Ir a mi curso" y el enlace al curso; el texto plano sigue igual.
3. **Recuperar contraseña.**
   - Mover sus plantillas a `emails/recuperar_contrasena/`, crear `cuerpo.html` y el asunto nuevo.
   - `send_mail` del form usa `enviar`. `UserPasswordResetView` sin `email_template_name` ni `subject_template_name`.
   - Tests: el asunto es "Restablece tu contraseña — Suma Claridad"; el correo lleva HTML con el botón y el enlace de confirmación válido; el enlace de texto plano funciona; un fallo del backend sigue quedando en `SentEmail`.
4. **Copia del contacto.**
   - Mover sus plantillas a `emails/copia_contacto/` y crear `cuerpo.html`.
   - `enviar_copia` usa `enviar` con `reply_to`.
   - Tests: la copia lleva HTML, `reply_to` al visitante y el enlace al admin; si el backend falla, devuelve `False` y el visitante ve la página de gracias.
5. **Bienvenida.**
   - `emails/bienvenida/` (3.5), `enviar_bienvenida(user)` y la llamada en `RegisterView.form_valid`.
   - Tests:
     - registrarse envía un correo de bienvenida al alumno, con su nombre y el enlace a Mi cuenta, y crea un `SentEmail` de tipo bienvenida;
     - si el backend falla, la cuenta se crea, la sesión queda iniciada, se redirige a Mi cuenta y hay un `SentEmail` con éxito falso;
     - un registro rechazado (formulario inválido o límite por IP) no envía nada.
6. **Vista previa para el staff.**
   - `apps/notifications/ejemplos.py`, las vistas y las URL de `/admin/correos/` (3.7).
   - Tests: el staff ve la lista y cada correo en HTML y en texto; un usuario sin staff no entra; un nombre desconocido da 404; ver la vista previa no envía correos ni crea `SentEmail`.
7. **Retirar "Jefes a Punto".**
   - `DEFAULT_FROM_EMAIL`, `.env.example` (3.8), título del README y ayuda de `pdf_ref` con su migración (3.2).
   - Tests de `accounts`, `catalog`, `documents`, `enrollment` y `notifications`: "Jefes a Punto" → "Suma Claridad" y `jefes-a-punto` → `suma-claridad`.
   - Comprobación: `git grep -niE "jefes|jefesapunto" -- . ':!specs' ':!maquetas_app' ':!**/migrations/**' ':!Plan_Accion_Produccion.pdf'` no devuelve nada.
8. **README y pendientes.**
   - README:
     - sección "Correos": los cuatro correos, cuándo se envía cada uno, dónde están sus plantillas, el servicio `enviar`, la vista previa en `/admin/correos/` y que el backend es de consola en local;
     - `DEFAULT_FROM_EMAIL` con el dominio que confirme el cliente;
     - el `.env` local puede seguir con `jefesapunto` como nombre de la base de datos; los cursos con el slug `jefes-a-punto` se cambian a mano desde el admin.
   - `specs/pendientes-para-afinar.md`:
     - puntos 3 y 12: resueltos en la SPEC 13, con un resumen;
     - punto 17 (SPEC 08), en "Además": configurar el proveedor de correo, SPF y DKIM del dominio, fijar `DEFAULT_FROM_EMAIL`, y enviar los cuatro correos a Gmail, Outlook y Apple Mail para revisarlos;
     - punto 13: el dominio de los correos sigue siendo un dato que se pide al cliente.

---

## 5. Criterios de aceptación

- [ ] `docker compose exec web python manage.py test` pasa sin fallos.
- [ ] `makemigrations --check` no detecta cambios pendientes.
- [ ] Los cuatro correos se envían con una versión de texto plano y otra HTML.
- [ ] El HTML de los cuatro usa la base común: cabecera con "Suma Claridad", botón con su enlace y pie con el motivo.
- [ ] El HTML no carga imágenes, hojas de estilo ni fuentes externas.
- [ ] Al registrarse, el alumno recibe el correo de bienvenida con el enlace a Mi cuenta.
- [ ] Si falla el correo de bienvenida, la cuenta se crea igual, el alumno entra y el fallo queda en `SentEmail`.
- [ ] El asunto de recuperación es "Restablece tu contraseña — Suma Claridad" y su enlace permite crear una contraseña nueva.
- [ ] El aviso de caducidad y la copia del contacto mantienen su comportamiento ante un fallo de envío.
- [ ] Un usuario staff ve en `/admin/correos/` cada correo en HTML y en texto, sin que se envíe nada.
- [ ] Un usuario que no es staff no puede abrir `/admin/correos/`.
- [ ] El remitente por defecto es `Suma Claridad <no-reply@sumaclaridad.com>`.
- [ ] El `git grep` del paso 7 no encuentra "jefes" ni "jefesapunto" fuera de las specs, `maquetas_app/`, las migraciones y el PDF del plan.
- [ ] El README explica los correos, la vista previa y la configuración del remitente.
- [ ] `specs/pendientes-para-afinar.md` marca los puntos 3 y 12 como resueltos y amplía el punto 17.

---

## 6. Decisiones

1. **Sí:** una sola spec para los puntos 3 y 12. El asunto y el remitente con el nombre anterior son parte de los correos.
2. **Sí:** maquetar los tres correos existentes y crear el de bienvenida (decisión del usuario). Es el único correo nuevo que ve el alumno.
3. **No:** aviso de reseña recibida. Va en otra spec si hace falta.
4. **Sí:** diseño derivado de la maqueta, sin esperar al diseñador (decisión del usuario). Usa los mismos colores, la misma tipografía con fuentes de respaldo y el mismo botón principal.
5. **Sí:** base común con estilos en línea a mano, sin `premailer` (decisión del usuario). Son cuatro correos y una sola base, y así no se añaden dependencias.
6. **Sí:** "Suma Claridad" como texto en la cabecera, sin logotipo en imagen. Gmail y Outlook bloquean a menudo las imágenes, y un correo sin imágenes no depende de S3 ni de la URL pública.
7. **Sí:** versión de texto plano en cada correo. Algunos clientes solo leen el texto, y los filtros de spam lo tienen en cuenta.
8. **Sí:** un único servicio `enviar` para los cuatro correos. Hoy cada uno se monta de una forma distinta.
9. **Sí:** el form de recuperar contraseña renderiza con el servicio propio en lugar de `super().send_mail`. Así tiene HTML y registro en `SentEmail` igual que los demás.
10. **Sí:** si falla el correo de bienvenida, el registro sigue (decisión del usuario). Mismo criterio que la copia del contacto.
11. **No:** guardar el HTML en `SentEmail`. Basta con el texto plano, y el HTML se puede volver a generar.
12. **Sí:** vista previa en `/admin/correos/`, solo para el staff (decisión del usuario). Permite revisar el diseño en el navegador sin proveedor de correo.
13. **No:** proveedor real ni prueba en Gmail, Outlook y Apple Mail en esta spec (decisión del usuario). Van en la SPEC 08, que configura el dominio.
14. **Sí:** remitente por defecto `Suma Claridad <no-reply@sumaclaridad.com>` (decisión del usuario). El nombre visible ayuda a reconocer el correo. Si el cliente da otro dominio, solo cambia la variable.
15. **Sí:** el nombre nuevo de la base de datos solo va en `.env.example` (decisión del usuario). Producción se crea desde cero, y en local cambiarlo obligaría a recrear el volumen.
16. **No:** redirigir ni migrar el slug `jefes-a-punto` (decisión del usuario). Se cambia a mano desde el admin antes del go-live.
17. **No:** tocar las migraciones antiguas ni las specs cerradas. Son historial.

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| El HTML se ve roto en Outlook de escritorio, que no admite parte del CSS. | Tablas, estilos en línea y sin imágenes. El enlace del botón también va en texto. La SPEC 08 lo revisa en clientes reales. |
| Los correos caen en spam con el dominio nuevo. | SPF y DKIM en la SPEC 08. La versión de texto plano y la ausencia de imágenes también ayudan. |
| El cliente confirma otro dominio. | Solo cambia `DEFAULT_FROM_EMAIL`. El dominio no aparece en las plantillas: se usa `SITE_URL`. |
| Cambiar el form de recuperar contraseña rompe el enlace del token. | Un test comprueba que el enlace del correo permite crear una contraseña nueva. |
| El correo de bienvenida retrasa el registro si el proveedor tarda. | Con el backend de consola no pasa. Si se nota con el proveedor real, la SPEC 08 lo revisa (tiempo de espera del backend). |
| Mover las plantillas deja alguna referencia a la ruta anterior. | Los tests de cada correo y un `grep` de las rutas antiguas en el paso correspondiente. |

---

## Lo que **no** está en esta spec

- Proveedor de correo real, SPF, DKIM y prueba en clientes reales (SPEC 08).
- Aviso al negocio de una reseña recibida.
- Diseño de correo hecho por el diseñador.
- Renombrar la base de datos local y redirigir el slug anterior.
- Correos en inglés.
