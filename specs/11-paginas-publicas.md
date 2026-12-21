# SPEC 11 — Páginas públicas: contacto, preguntas frecuentes y páginas de error

> **Estado:** Implementado
> **Depende de:** SPEC 05, SPEC 05b, SPEC 06, SPEC 10
> **Fecha:** 2026-12-21
> **Objetivo:** Que cualquier visitante pueda escribir al negocio desde un formulario protegido o por WhatsApp, consultar todas las preguntas frecuentes activas en su propia página y ver los errores 400, 403 (también el fallo CSRF), 404 y 500 con el diseño de la plataforma.

---

## 1. Por qué existe esta spec

Resuelve los puntos 2, 10 y 14 de `specs/pendientes-para-afinar.md`, agrupados por ser páginas públicas (acordado con el usuario el 2026-12-19). El punto 16 también estaba asignado a esta spec, pero queda fuera (decisión 6).

- **Punto 2:** con `DEBUG=False`, Django muestra sus páginas genéricas de error, en inglés y sin el diseño del cliente.
- **Punto 10:** la app `apps/contact` existe, pero está vacía. No hay forma de escribir al negocio desde la plataforma.
- **Punto 14:** una pregunta activa sin "Mostrar en home" no se ve en ningún sitio.

La maqueta no tiene pantallas de contacto, de preguntas frecuentes ni de error. Se construyen con los componentes que ya tiene, sin editar `styles.css` (decisión del usuario, 2026-12-21).

Además, al revisar el paso 1, el usuario pidió (2026-12-21) que el acordeón de preguntas frecuentes se abra y se cierre con suavidad y que no desplace la sección de abajo. Hoy usa el `<details>` nativo: el cambio es brusco y la altura de la lista varía con cada pregunta abierta.

---

## 2. Alcance

**Dentro:**

- **Página de contacto** en `/contacto/`:
  - formulario con nombre, correo, mensaje y casilla de consentimiento, todos obligatorios;
  - con la sesión iniciada, el nombre y el correo vienen rellenos con los datos de la cuenta, y se pueden cambiar;
  - enlace `wa.me` a WhatsApp, solo si hay número configurado;
  - al enviarlo, redirige a la página de gracias `/contacto/enviado/`.
- **Datos de contacto** editables en el admin (registro único): número de WhatsApp, texto inicial del mensaje de WhatsApp y correo del negocio.
- **Mensajes guardados** en la base de datos, de solo lectura en el admin salvo la casilla "atendido". Cada mensaje se envía además, como copia, al correo del negocio por el `EMAIL_BACKEND` configurado (hoy, la consola).
- **reCAPTCHA v3** con código propio (sin librerías) y **límite de 5 mensajes por hora por IP** con `apps/accounts/limites.py`.
- **Página de preguntas frecuentes** en `/preguntas-frecuentes/`, con todas las preguntas activas, en su orden y con el acordeón de la Home.
- **Acordeón suave y de altura fija** (Home y página de preguntas frecuentes): la pregunta se abre y se cierra con una transición, y la lista reserva el alto de su estado más alto, para que la sección de abajo no se mueva. Con un script propio, `static/js/faq.js` (3.7).
- **Enlaces:**
  - en el pie y en el menú lámina, "Preguntas frecuentes" pasa de `/#faq` a la página nueva, y se añade "Contacto";
  - la sección de preguntas de la Home muestra "Ver todas las preguntas" cuando alguna pregunta activa no está en la Home.
- **Páginas de error** `400.html`, `403.html`, `403_csrf.html`, `404.html` y `500.html` con el aspecto de la pantalla 05 (acceso denegado). La 500 y la del fallo CSRF no dependen de la base de datos ni de la petición.
- `/contacto/` y `/preguntas-frecuentes/` pasan a la lista blanca de `ConsentimientoMiddleware` (SPEC 10).

**Fuera:**

- Regla `.tab[aria-current="page"]` (punto 16). Se mantiene el `style` en línea de `templates/pages/legal.html`, y el punto pasa a "pedido a la maqueta".
- Grupos o temas en las preguntas frecuentes, y un admin propio para ellas.
- Responder a los mensajes desde el admin. Se responde desde el correo o WhatsApp del negocio.
- Proveedor de correo real (Resend/SES) y maquetación del correo (SPEC 13).
- Banner de cookies y GA4.
- Diseño de las pantallas nuevas en la maqueta (puntos nuevos en pendientes).

---

## 3. Modelo de datos

### 3.1 `apps/contact/models.py` — `DatosContacto` (nuevo)

Registro único, con el mismo patrón `load()` que `HomePage` y la configuración de opiniones.

| Campo | Tipo | Notas |
| --- | --- | --- |
| `whatsapp_numero` | `CharField(20, blank=True)` | Solo dígitos, con el prefijo del país y sin `+` (formato de `wa.me`). Lo valida un `RegexValidator` (`^\d{8,15}$`). Vacío: no se muestra el enlace. |
| `whatsapp_texto` | `CharField(200, blank=True)` | Texto inicial del mensaje. Va codificado en el enlace (`?text=`). |
| `correo_destino` | `EmailField(blank=True)` | A dónde llega la copia de cada mensaje. Vacío: el mensaje solo se guarda. |

- `verbose_name`: "datos de contacto". El admin no permite añadir un segundo registro ni eliminarlo.
- Sin borrado lógico: es configuración, como `HomePage`.

### 3.2 `apps/contact/models.py` — `MensajeContacto` (nuevo)

| Campo | Tipo | Notas |
| --- | --- | --- |
| `nombre` | `CharField(150)` | |
| `correo` | `EmailField` | |
| `mensaje` | `TextField(max_length=3000)` | El límite lo aplica el formulario. |
| `usuario` | `ForeignKey(User, null=True, blank=True, on_delete=SET_NULL)` | Si se envió con la sesión iniciada. |
| `consentimiento_ambito` | `CharField(10)` | Ámbito legal del visitante al enviar (`ambito_del_visitante`). |
| `consentimiento_version` | `DateField(null=True)` | `vigente_desde` del consentimiento publicado de ese ámbito. Nula si no hay texto publicado (misma regla que el registro). |
| `recaptcha` | `CharField(choices)` | `verificado`, `sin_verificar` u `omitido` (3.4). |
| `recaptcha_puntuacion` | `FloatField(null=True)` | La puntuación de Google, si respondió. |
| `copia_enviada` | `BooleanField(default=False)` | `True` si se envió la copia al correo del negocio. |
| `atendido` | `BooleanField(default=False)` | Lo marca el admin. |
| `creado` | `DateTimeField(auto_now_add=True)` | |

- `ordering = ['-creado']`, `verbose_name` "mensaje de contacto".
- Sin borrado lógico: el admin puede eliminar un mensaje de verdad (RGPD, derecho de supresión).
- No se guarda la IP. Solo se usa, como hash, en la clave del límite.

**Admin:** lista con fecha, nombre, correo, reCAPTCHA, copia enviada y atendido. Filtros por atendido y reCAPTCHA. Todos los campos son de solo lectura salvo `atendido`, y no se pueden añadir mensajes.

### 3.3 Formulario `ContactoForm` (`apps/contact/forms.py`)

- `nombre`, `correo`, `mensaje` (textarea, máximo 3000) y `acepta_consentimiento` (`BooleanField` obligatorio), con el mismo patrón de etiquetas y `data-msg-required` que `RegisterForm`.
- Texto de la casilla: "Acepto el tratamiento de mis datos según el texto de consentimiento.", con enlace al consentimiento del ámbito del visitante.
- Campo oculto `recaptcha_token`.
- Mensajes de error en español: "Escribe tu nombre.", "Escribe tu correo.", "Escribe tu mensaje.", "Marca la casilla de consentimiento para enviar el mensaje."

### 3.4 reCAPTCHA v3 (`apps/contact/recaptcha.py`)

Ajustes nuevos en `core/settings.py`, leídos de `.env` y añadidos a `.env.example`:

| Ajuste | Por defecto |
| --- | --- |
| `RECAPTCHA_SITE_KEY` | vacío |
| `RECAPTCHA_SECRET_KEY` | vacío |
| `RECAPTCHA_UMBRAL` | `0.5` |

`verificar(token, ip)` devuelve `(estado, puntuacion)`:

| Situación | Resultado | Qué pasa con el mensaje |
| --- | --- | --- |
| Sin claves y `DEBUG=True` | `omitido` | Se guarda (modo local). |
| Sin claves y `DEBUG=False` | `sin_verificar` | Se guarda, y se escribe un aviso en el log. |
| Con claves y sin token (sin JavaScript) | rechazado | No se guarda. Error: "No pudimos comprobar el envío. Activa JavaScript o escríbenos por WhatsApp." |
| Google no responde en 5 s, o responde con error de red | `sin_verificar` | Se guarda. |
| `success` falso, acción distinta de `contacto` o puntuación menor que el umbral | rechazado | No se guarda. Error: "No pudimos comprobar el envío. Inténtalo de nuevo o escríbenos por WhatsApp." |
| Puntuación mayor o igual que el umbral | `verificado` | Se guarda. |

- La llamada a `https://www.google.com/recaptcha/api/siteverify` usa `urllib.request` con un `timeout` de 5 segundos. Sin dependencias nuevas.
- En el navegador, `templates/contact/contacto.html` carga el script de Google con la clave pública solo si hay clave. Un script propio, `static/js/contacto.js`, pide el token con la acción `contacto` al enviar y lo pone en el campo oculto. `static/js/app.js` (copia de la maqueta) no se toca.
- Bajo el botón va el texto que pide Google al ocultar la insignia: "Este sitio está protegido por reCAPTCHA. Se aplican la Política de privacidad y los Términos del servicio de Google.", con sus dos enlaces.

### 3.5 Límite por IP

- `apps/accounts/limites.py` añade `CONTACTO_POR_IP = (5, HORA)`.
- Solo cuentan los mensajes guardados. Un envío con errores de formulario o rechazado por el reCAPTCHA no suma.
- Por encima del límite, el formulario muestra el error "Has enviado varios mensajes seguidos. Inténtalo dentro de una hora o escríbenos por WhatsApp." y no se guarda nada.

### 3.6 Vistas y URLs

| URL | Nombre | Vista | Notas |
| --- | --- | --- | --- |
| `/contacto/` | `contacto` | `ContactoView` (`FormView`) | Orden en el POST: formulario válido → límite por IP → reCAPTCHA → guardar → copia por correo → redirigir. |
| `/contacto/enviado/` | `contacto_enviado` | `TemplateView` | Página de gracias. Se puede abrir directamente: no muestra datos del mensaje. |
| `/preguntas-frecuentes/` | `preguntas_frecuentes` | `PreguntasFrecuentesView` (`apps/pages/views.py`) | |

- `apps/contact/urls.py` se incluye en `core/urls.py` bajo `contacto/`. La de preguntas frecuentes va directa en `core/urls.py`, como la Home.
- **Copia por correo:** `send_mail` a `correo_destino`, con `reply_to` el correo del visitante. Asunto "Nuevo mensaje de contacto: {nombre}". Plantillas de texto `templates/contact/correo_contacto_subject.txt` y `templates/contact/correo_contacto.txt`. Si el envío falla, se escribe en el log, `copia_enviada` queda en `False` y el visitante ve igualmente la página de gracias.

### 3.7 Pantallas derivadas de la maqueta

Todas extienden `base.html` (salvo la 500) y usan solo clases que ya existen en `static/css/styles.css`.

- **Contacto (`templates/contact/contacto.html`):** cabecera con antetítulo y título "Escríbenos" al estilo de las pantallas de cuenta (02 a 04); el formulario con `partials/form_field.html` y `partials/error_summary.html`; un bloque aparte "¿Prefieres WhatsApp?" con un botón que abre `https://wa.me/{numero}?text={texto}` en una pestaña nueva.
- **Gracias (`templates/contact/contacto_enviado.html`):** título "Mensaje enviado", texto "Te responderemos en tu correo lo antes posible." y botón "Volver al inicio".
- **Preguntas frecuentes (`templates/pages/preguntas_frecuentes.html`):** título "Preguntas frecuentes" y el acordeón `.faq` de la Home. La primera pregunta va abierta. Sin preguntas activas, el texto "Todavía no hay preguntas publicadas." y un enlace a contacto. Al final, "¿No encuentras tu respuesta?" con enlace a contacto.
- **Acordeón compartido:** el bloque `.faq` de `templates/pages/home.html` pasa a `templates/partials/faq_lista.html`, y lo usan la Home y la página nueva. Las preguntas pasan por `_textos()`, como en la Home, para los marcadores del número de módulos.
- **Acordeón suave y de altura fija (`static/js/faq.js`):**
  - Se carga solo en la Home y en `/preguntas-frecuentes/`, con un bloque nuevo `extra_js` en `base.html`, después de `app.js`.
  - Toma el control de cada `.faq[data-single]`: cambia `data-single` por `data-faq-suave`, para que el cierre instantáneo de `app.js` no actúe, y mantiene la regla de una pregunta abierta a la vez.
  - Al abrir o cerrar, anima la altura del `<details>` (unos 300 ms, `ease`) con la Web Animations API. La pregunta que se cierra y la que se abre se animan a la vez, con la misma duración, así que la suma de alturas no supera la reservada.
  - Altura fija: calcula el alto de la lista con cada pregunta abierta (una a una) y fija como `min-height` el mayor. Lo recalcula al cambiar el tamaño de la ventana y cuando terminan de cargar las fuentes. Si se cierran todas, queda el hueco reservado.
  - Con `prefers-reduced-motion: reduce`, abre y cierra sin animación, pero mantiene la altura fija.
  - Sin JavaScript, el acordeón funciona como hasta ahora (`<details>` nativo).
  - Sin tocar `styles.css` ni `app.js`: los estilos necesarios van en línea desde el script.
- **"Ver todas las preguntas":** `HomeView` añade `faq_ver_todas`, que es verdadero si hay alguna pregunta activa sin "Mostrar en home". El enlace va bajo el acordeón.
- **Páginas de error (`templates/400.html`, `403.html`, `404.html`):** estructura de la pantalla 05 (`denied finale on-dark`, cabecera oscura), con antetítulo, título, texto y botones "Ir al inicio" y "Contacto".

| Código | Título | Texto |
| --- | --- | --- |
| 400 | Solicitud no válida | No pudimos procesar esta solicitud. Vuelve a intentarlo desde el inicio. |
| 403 | Acceso no disponible | No tienes permiso para ver esta página. |
| 403 (CSRF) | La página ha caducado | El formulario llevaba demasiado tiempo abierto o tu sesión cambió. Vuelve a la página anterior, recárgala y envíalo de nuevo. |
| 404 | Página no encontrada | La dirección no existe o ya no está disponible. |
| 500 | Algo ha fallado | Hemos tenido un problema. Inténtalo de nuevo en unos minutos. |

- **La 500 (`templates/500.html`)** es HTML completo, sin `{% extends %}`, sin consultas y sin context processors: Django la muestra sin contexto. Solo usa `{% load static %}` para el CSS y las fuentes, enlaza a `/` con una ruta fija y lleva una cabecera mínima con la marca, sin menú.
- **La del fallo CSRF (`templates/403_csrf.html`)** sigue las mismas reglas que la 500: Django la muestra con `django.views.csrf.csrf_failure`, sin `request` ni context processors, así que tampoco extiende `base.html` (la cabecera y el pie necesitan la petición). Lleva los botones "Ir al inicio" y "Contacto" con rutas fijas (`/` y `/contacto/`). No muestra el motivo técnico (`reason`) que pasa Django. No hace falta tocar `CSRF_FAILURE_VIEW`: la vista por defecto ya busca `403_csrf.html`.
- `templates/accounts/access_denied.html` no cambia: sigue sirviendo los casos de matrícula (pantalla 05 con motivo).

---

## 4. Plan de implementación

1. **Preguntas frecuentes.**
   - `templates/partials/faq_lista.html` con el acordeón de la Home. `pages/home.html` lo incluye.
   - `PreguntasFrecuentesView`, la URL y `templates/pages/preguntas_frecuentes.html` (3.7).
   - `faq_ver_todas` en `HomeView` y el enlace en la Home.
   - `/preguntas-frecuentes/` en `PREFIJOS_PERMITIDOS` de `ConsentimientoMiddleware`.
   - Acordeón suave y de altura fija: `static/js/faq.js` y el bloque `extra_js` en `base.html` (3.7).
   - Tests nuevos:
     - la Home y `/preguntas-frecuentes/` cargan `js/faq.js`; el resto de páginas, no;
     - la página lista las activas con y sin "Mostrar en home", en su orden, y no las inactivas ni las borradas;
     - sin preguntas activas, muestra el texto vacío;
     - el enlace "Ver todas las preguntas" sale solo si hay alguna activa fuera de la Home;
     - la Home sigue mostrando las mismas preguntas que antes;
     - con el consentimiento pendiente, la página responde sin redirigir.
   - Comprobación manual en el navegador (escritorio y móvil): abrir y cerrar preguntas en la Home y en la página nueva; la transición es suave y la sección de abajo no se mueve.
2. **Enlaces del pie y del menú lámina.**
   - `partials/footer.html` y `partials/header.html`: "Preguntas frecuentes" apunta a `preguntas_frecuentes`, y se añade "Contacto" (en el pie, en el grupo actual; en el menú, en `sheet__foot`). Valores nuevos de `nav_current`: `faq` y `contacto`.
   - Mientras no exista la URL `contacto`, el enlace se añade en el paso 4.
   - Tests nuevos: el pie y el menú enlazan a `/preguntas-frecuentes/` y ya no a `/#faq`.
3. **Modelos de contacto y admin.**
   - `DatosContacto` y `MensajeContacto` (3.1, 3.2), migración y admin.
   - Tests nuevos:
     - `DatosContacto.load()` crea un único registro;
     - el validador rechaza `+34 600…` y acepta `34600123456`;
     - el admin no permite añadir un segundo registro de datos ni eliminarlo;
     - el admin de mensajes no permite añadir y solo deja editar `atendido`.
4. **Página de contacto sin reCAPTCHA ni límite.**
   - `ContactoForm` (3.3), `ContactoView`, `contacto_enviado`, las URL, las plantillas (3.7) y la copia por correo (3.6).
   - `/contacto/` en `PREFIJOS_PERMITIDOS` de `ConsentimientoMiddleware`.
   - Enlace "Contacto" en el pie y en el menú lámina.
   - Tests nuevos:
     - enviar guarda el mensaje con el ámbito y la versión del consentimiento, y redirige a la página de gracias;
     - sin la casilla, o con un campo vacío, muestra el error y no guarda;
     - con la sesión iniciada, el nombre y el correo vienen rellenos y se guarda el `usuario`;
     - con `correo_destino`, se envía la copia (`mail.outbox`) con `reply_to` y queda `copia_enviada=True`;
     - sin `correo_destino`, no se envía nada y el mensaje se guarda;
     - si el envío lanza una excepción, el mensaje se guarda con `copia_enviada=False` y se ve la página de gracias;
     - el enlace de WhatsApp sale solo con número, con el texto codificado;
     - con el consentimiento pendiente, `/contacto/` responde sin redirigir.
5. **Límite por IP.**
   - `CONTACTO_POR_IP` en `limites.py` y su uso en `ContactoView` (3.5).
   - Tests nuevos: el sexto mensaje en una hora desde la misma IP no se guarda y muestra el error; desde otra IP sí; un envío con errores no suma.
6. **reCAPTCHA v3.**
   - Ajustes y `.env.example` (3.4), `apps/contact/recaptcha.py`, `static/js/contacto.js`, el script de Google y el texto legal bajo el botón.
   - Tests nuevos, con `urlopen` simulado (`unittest.mock`), uno por cada fila de la tabla de 3.4: `omitido`, `sin_verificar` sin claves con `DEBUG=False`, rechazo sin token, `sin_verificar` por tiempo de espera, rechazo por puntuación baja, por `success` falso y por otra acción, y `verificado`.
   - Test nuevo: sin `RECAPTCHA_SITE_KEY`, la página no carga el script de Google.
7. **Páginas de error.**
   - `templates/400.html`, `403.html`, `403_csrf.html`, `404.html` y `500.html` (3.7).
   - Tests nuevos:
     - una URL inexistente responde 404 con "Página no encontrada" y la cabecera de la plataforma;
     - `django.views.defaults.permission_denied` y `bad_request` muestran sus plantillas;
     - `500.html` se muestra con `render_to_string` sin contexto, sin consultas (`assertNumQueries(0)`) y con "Algo ha fallado";
     - un POST sin token CSRF con `Client(enforce_csrf_checks=True)` responde 403 con "La página ha caducado", sin consultas.
   - Comprobación manual con `DEBUG=False`: abrir una URL inexistente y forzar un 500 en una vista de prueba local, sin dejarla en el código.
8. **README y pendientes.**
   - README:
     - sección nueva "Contacto": datos de contacto en el admin, mensajes, copia por correo, reCAPTCHA (claves, umbral, modo local y estados) y límite por IP;
     - "Página de inicio": la página de preguntas frecuentes y el enlace "Ver todas las preguntas";
     - sección nueva "Páginas de error": cómo verlas con `DEBUG=False` y por qué la 500 y la del fallo CSRF no usan la base de datos ni la petición.
   - `specs/pendientes-para-afinar.md`:
     - puntos 2, 10 y 14: resueltos en la SPEC 11;
     - punto 16: sin spec (pedido a la maqueta), con el motivo;
     - punto nuevo 24 "Diseño de las pantallas de contacto, preguntas frecuentes y error en la maqueta, y acordeón suave y de altura fija" (origen: SPEC 11);
     - punto nuevo 25 "Mencionar reCAPTCHA en los textos de privacidad" (origen: SPEC 11), para pedirlo al cliente.

---

## 5. Criterios de aceptación

- [x] `docker compose exec web python manage.py test` pasa sin fallos.
- [x] `makemigrations --check` no detecta cambios pendientes.
- [x] `/preguntas-frecuentes/` muestra todas las preguntas activas, estén o no en la Home, en su orden y con el acordeón de la Home.
- [x] Las preguntas inactivas o borradas no salen en ningún sitio.
- [x] La Home muestra "Ver todas las preguntas" solo si hay alguna activa que no está en la Home.
- [x] En la Home y en `/preguntas-frecuentes/`, las preguntas se abren y se cierran con una transición suave (sin ella con `prefers-reduced-motion`).
- [x] Abrir o cerrar una pregunta no desplaza la sección de abajo: la lista mantiene una altura fija.
- [x] Sin JavaScript, el acordeón sigue funcionando.
- [x] El pie y el menú lámina enlazan a `/preguntas-frecuentes/` y a `/contacto/`. Ningún enlace apunta ya a `/#faq`.
- [x] Un visitante sin sesión envía un mensaje: se guarda, llega la copia a `correo_destino` (en la consola) con `reply_to` y ve "Mensaje enviado".
- [x] Sin la casilla de consentimiento, el mensaje no se envía y se ve el error.
- [x] Cada mensaje guarda el ámbito y la versión del consentimiento que aceptó.
- [x] Con la sesión iniciada, el nombre y el correo vienen rellenos.
- [x] Si la copia por correo falla, el mensaje queda guardado con "copia enviada" desmarcada.
- [x] El enlace de WhatsApp sale solo con número configurado y abre `wa.me` con el texto inicial.
- [x] El sexto mensaje en una hora desde la misma IP no se guarda y muestra el error.
- [x] Con claves de reCAPTCHA, un envío con puntuación baja o sin token no se guarda y muestra el error.
- [x] Si Google no responde, el mensaje se guarda como "sin verificar".
- [x] En local sin claves, el formulario funciona y los mensajes quedan como "omitido".
- [x] El admin muestra los mensajes, filtra por atendido y reCAPTCHA y solo deja cambiar "atendido".
- [x] Los datos de contacto se editan en el admin, sin poder crear un segundo registro.
- [x] Con el consentimiento pendiente, `/contacto/` y `/preguntas-frecuentes/` siguen accesibles.
- [x] Con `DEBUG=False`, los errores 400, 403, 404 y 500 muestran las páginas en español con el estilo de la pantalla 05.
- [x] Un formulario enviado con el token CSRF caducado muestra "La página ha caducado" con el estilo de la pantalla 05, en lugar de la página de Django.
- [x] Las páginas 500 y del fallo CSRF se muestran sin consultar la base de datos.
- [x] `styles.css` y `app.js` no tienen cambios.
- [x] El README explica el contacto, el reCAPTCHA, la página de preguntas frecuentes y las páginas de error.
- [x] `specs/pendientes-para-afinar.md` marca los puntos 2, 10 y 14 como resueltos, actualiza el 16 y tiene los puntos nuevos 24 y 25.

---

## 6. Decisiones

1. **Sí:** derivar las pantallas nuevas de los componentes de la maqueta, sin editar `styles.css` (decisión del usuario). Así no se bloquea la spec, y la maqueta las incorpora después (punto 24).
2. **Sí:** página propia `/contacto/`, en lugar de una sección de la Home o solo enlaces.
3. **Sí:** nombre, correo y mensaje, obligatorios. Es lo mínimo para responder.
4. **Sí:** casilla de consentimiento obligatoria (decisión del usuario), con el ámbito y la versión guardados en el mensaje. No se usa `ConsentimientoAceptado`, que es el historial de cuentas de usuario.
5. **Sí:** guardar los mensajes en la base de datos y enviar además la copia. Si el correo falla, la consulta no se pierde.
6. **No:** punto 16 en esta spec. La regla corresponde a la maqueta, y el `style` en línea funciona.
7. **Sí:** datos de contacto en el admin, no en `.env`. El cliente los cambia sin desplegar.
8. **Sí:** reCAPTCHA v3 con código propio. Es una sola llamada HTTP, y no añade dependencias.
9. **Sí:** sin JavaScript y con claves, el envío se rechaza y se ofrece WhatsApp. Aceptarlo dejaría saltarse el reCAPTCHA sin más que no ejecutar el script.
10. **Sí:** si Google falla o faltan las claves en producción, el mensaje se guarda como "sin verificar". El límite por IP sigue activo, y el admin ve la marca.
11. **Sí:** 5 mensajes por hora por IP, con la caché de la SPEC 10. Solo suman los guardados.
12. **Sí:** página de gracias aparte (decisión del usuario), en `/contacto/enviado/`. Evita el reenvío al recargar.
13. **Sí:** `/preguntas-frecuentes/`, en español como el resto de URLs.
14. **Sí:** lista única de preguntas, editadas como hasta ahora dentro de "Página de inicio". No cambia el modelo.
15. **Sí:** "Ver todas las preguntas" solo cuando hay preguntas fuera de la Home. Si no, la página repetiría lo mismo.
16. **Sí:** páginas 400, 403, 404 y 500 con la estructura de la pantalla 05. La 500, independiente de la base de datos y del contexto, porque Django la muestra cuando algo ya ha fallado.
17. **Sí:** página propia del fallo CSRF (decisión del usuario). Es el error más probable de los alumnos, al enviar un formulario tras dejar la pestaña abierta. Se construye independiente, como la 500, porque Django la muestra sin la petición.
18. **No:** guardar la IP en el mensaje. Es un dato personal (RGPD) y el límite solo necesita su hash.
19. **Sí:** acordeón suave y de altura fija en esta spec (decisión del usuario, 2026-12-21, al revisar el paso 1). Va en un script propio, `static/js/faq.js`, para no editar `styles.css` ni `app.js`. La maqueta lo incorpora después (punto 24).

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| Una pregunta del visitante se rechaza por una puntuación baja de reCAPTCHA. | El error ofrece WhatsApp. El umbral se ajusta en `.env` sin desplegar código. |
| En producción, sin `AXES_IPWARE_PROXY_COUNT=1`, todos los visitantes comparten la IP de Caddy y el límite de 5 mensajes por hora sería global. | Mismo ajuste que en la SPEC 10. La SPEC 08 lo comprueba al desplegar. |
| La 500 o la del fallo CSRF heredan, sin querer, algo que consulta la base de datos (un `{% url %}` con contexto, un context processor) y fallan al mostrarse. | No extienden `base.html`, y los tests comprueban que se muestran sin contexto ni consultas. |
| Los textos de privacidad no mencionan reCAPTCHA ni el tratamiento de los mensajes. | Punto nuevo 25 en pendientes, para pedirlo al cliente con el resto de textos legales. |
| `correo_destino` vacío en producción: los mensajes solo se ven en el admin. | La sección del README lo indica, y la lista del admin muestra "copia enviada". |
| La altura reservada deja un hueco bajo la lista cuando una pregunta es mucho más larga que las demás, o cuando se cierran todas. | Es el precio de que la sección de abajo no se mueva. Las respuestas largas se acortan en el admin. |
| `app.js` cambia en una nueva copia de la maqueta y deja de respetar el cambio de `data-single` a `data-faq-suave`. | `faq.js` solo depende de ese atributo. Al copiar la maqueta, se revisa el acordeón (punto 24). |
| Las pantallas derivadas no coinciden con lo que la maqueta diseñe después. | Solo usan componentes existentes. Cuando la maqueta las incorpore, se ajustan las plantillas (punto 24). |

---

## Lo que **no** está en esta spec

- Regla `.tab[aria-current="page"]` (punto 16, pedido a la maqueta).
- Temas en las preguntas frecuentes y un admin propio para ellas.
- Responder a los mensajes desde el admin.
- Proveedor de correo real y maquetación del correo (SPEC 13).
- Banner de cookies y GA4.
- Diseño de las pantallas nuevas en la maqueta (punto nuevo 24).
