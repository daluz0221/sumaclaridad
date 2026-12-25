# Suma Claridad

## Requisitos
- Docker Desktop
- Git

## Arranque local
cp .env.example .env
docker compose up --build

# En otra terminal, crear superusuario:
docker compose exec web python manage.py createsuperuser

# Opcional: curso de ejemplo "Suma Claridad", con un módulo:
docker compose exec web python manage.py seed_suma_claridad

El comando se puede repetir: no duplica nada ni borra los módulos añadidos a mano, pero **sobrescribe** los textos del curso, del módulo `bienvenida` y de sus recursos de ejemplo. Si la página de inicio no tiene curso destacado, le asigna este.

## URLs
- Página de inicio: http://localhost:8000 — pública, con o sin sesión. Nunca redirige.
- Admin: http://localhost:8000/admin
- Vista previa de los correos (solo staff): http://localhost:8000/admin/correos/
- Registro: http://localhost:8000/accounts/register/
- Curso (requiere matrícula activa): http://localhost:8000/curso/
- Opinión del alumno (requiere sesión): http://localhost:8000/accounts/opinion/
- Textos legales: http://localhost:8000/legal/ — públicos. Redirige a la política de privacidad del ámbito del visitante.
- Aceptar el consentimiento vigente (requiere sesión): http://localhost:8000/accounts/consentimiento/
- Preguntas frecuentes: http://localhost:8000/preguntas-frecuentes/ — pública.
- Contacto: http://localhost:8000/contacto/ — pública.

## Idioma
La interfaz y el contenido se muestran solo en español.
La base del inglés está lista (campos `*_en`, `User.prefer_language`), pero apagada:
- `ENGLISH_ENABLED=False` (por defecto): todo en español, también el certificado.
- `ENGLISH_ENABLED=True`: el contenido respeta el idioma preferido del alumno (editable solo desde el admin).

El idioma se decide en un único punto: `apps/catalog/i18n.py` → `get_content_language(user)`.

## Archivos y S3
Todo lo que se guarda de forma permanente va al bucket `AWS_S3_BUCKET`: certificados, PDF de módulo e imágenes.

**Modo local (sin `AWS_S3_BUCKET`).** Solo funciona con `DEBUG=True`: con `DEBUG=False` y sin bucket, Django no arranca (`ImproperlyConfigured`).
- PDFs privados en `media/private/` (ignorado por git):
  - certificados: `media/private/certificates/<id_matricula>/<codigo>.pdf`;
  - PDF de módulo: `media/private/<pdf_ref>`.
- Imágenes en `media/public/` (`MEDIA_URL='/media/'`), servidas solo con `DEBUG=True` (`core/media.py`).
- La descarga de los PDF pasa por la vista, que comprueba la matrícula. El PDF con marca de agua no se guarda.
- `media/private/` nunca tiene URL.

**PDFs privados (con bucket).** Cifrados en S3 (`AES256`) y entregados con URL prefirmada (`apps/documents/storage.py` y `services.py`).

**PDF de módulo desde el admin.** En el inline de recursos del módulo y en la página del recurso, campo "Archivo PDF":
- Solo en recursos de tipo PDF. Se rechaza, con su mensaje y sin guardar nada, un archivo que no es un PDF válido (cabecera `%PDF-` y que `pypdf` lo abra), un PDF con contraseña (no admite la marca de agua) o uno de más de 20 MB.
- El sistema le da una key única: `pdfs/<curso>/<modulo>/<uuid>-<nombre>.pdf`. `pdf_ref` no se ve en el admin.
- Reemplazar el PDF no borra el anterior: se conserva en S3.
- La columna "PDF" muestra "Sin PDF", "PDF subido" o "PDF subido (pendiente de subir a S3)", con el enlace "Ver PDF".
- Un recurso PDF puede guardarse sin archivo. Las keys escritas a mano y los `pending://` anteriores siguen funcionando.

**Imágenes** (`Course.image` y las tres de la página de inicio). Con bucket, se guardan en S3 con `django-storages` (`core/storages.py`):
- En el mismo bucket, bajo el prefijo `public/` (`public/courses/`, `public/home/`), con URL directa sin firma y `Cache-Control` de un año (un nombre nunca se reutiliza).
- `AWS_S3_CUSTOM_DOMAIN` (opcional): dominio de CloudFront para las imágenes. Vacío: URL directa del bucket.
- Al subirlas desde el admin se convierten a WebP (`apps/documents/imagenes.py`): lado mayor de 2000 px como mucho, calidad 82, orientación de la foto respetada y transparencia conservada. Se aceptan JPG, PNG y WebP de hasta 10 MB.
- Sin imagen, las pantallas 07 y 12 muestran los marcadores de la maqueta.
- **Las imágenes subidas antes de la SPEC 12** están en `media/public/` y no se ven con `DEBUG=False`: hay que volver a subirlas a mano desde el admin (son como mucho cuatro).

**Qué necesita el bucket:**
- Una política de lectura pública **solo para `public/*`**. Los PDF nunca usan ese prefijo.
- "Block Public Access" ajustado para permitir esa política (sin bloquear las políticas públicas del bucket). Si no, las imágenes dan 403.

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Sid": "ImagenesPublicas",
    "Effect": "Allow",
    "Principal": "*",
    "Action": "s3:GetObject",
    "Resource": "arn:aws:s3:::<bucket>/public/*"
  }]
}
```

**Subidas pendientes.** Si S3 falla al guardar un certificado, un PDF de módulo o una imagen:
- El archivo se guarda en una copia local (`media/private/<key>` o `media/<key>`), también con `DEBUG=False`, y queda en Admin → Subidas pendientes a S3.
- Mientras tanto se sirve desde la copia local: el certificado y el PDF por sus vistas, y la imagen por `/media/public/…`, que con `DEBUG=False` solo sirve las imágenes pendientes. Nadie nota la caída.
- Si falla la copia temporal con marca de agua, el PDF marcado se entrega en la propia respuesta, sin reintento.
- **Estados:** `pendiente` (se reintenta), `agotada` (20 intentos fallidos; ya no se reintenta sola) y `subida` (queda como historial y se puede eliminar). Las pendientes y agotadas no se pueden eliminar.
- **Copia local en producción:** `media/` tiene que estar en un volumen persistente, o un redespliegue borra las copias pendientes. Si falta la copia, la subida pasa a "agotada" con "Falta la copia local.".

**Comando `reintentar_subidas_s3`:** reintenta las subidas `pendiente`, en orden de llegada. Si lo logra, la marca `subida` y borra la copia local.

  docker compose exec web python manage.py reintentar_subidas_s3

- **Frecuencia prevista:** cada 15 minutos (20 intentos ≈ 5 horas). La programación llega con la SPEC 08. Hasta entonces se lanza a mano.
- **Simulación:** `--dry-run` lista las pendientes sin subir ni cambiar nada.
- **Resumen:** "Subidas: N. Fallidas: N. Agotadas: N.". Al agotarse una subida, sale un ERROR en el log con su key.
- **Código de salida 1** si algún intento falla o si existe alguna subida agotada; 0 en otro caso. Sin bucket, no hace nada y termina con 0.
- Dos ejecuciones a la vez no suben dos veces el mismo archivo (bloqueo por fila).

**Acción "Reintentar ahora"** (Admin → Subidas pendientes a S3): un intento en el momento sobre las pendientes y agotadas seleccionadas. Si sale bien, pasa a `subida`. Si falla, vuelve a `pendiente` con un ciclo nuevo de 20 intentos.

## Vídeo
Los vídeos de los módulos están en Bunny Stream. Se suben desde el admin, sin entrar en el panel de Bunny ni copiar identificadores.

**Configuración:** `BUNNY_LIBRARY_ID` y `BUNNY_API_KEY` (la API key de la librería de Stream, no la de la cuenta) para subir, consultar y borrar. `BUNNY_TOKEN_SECURITY_KEY` firma la URL del reproductor. Sin las dos primeras, el admin funciona y el panel indica qué falta.

**Dominios permitidos:** la librería de Bunny solo muestra el reproductor en los dominios de su lista de seguridad; en cualquier otro responde 403. Antes de publicar el sitio hay que añadir el dominio de producción. Para probar desde un teléfono en la red local, se añade la IP del PC (sin puerto) y también en `ALLOWED_HOSTS`.

**Una librería por entorno.** El comando `sincronizar_videos` borra vídeos en Bunny. Si copias la base de datos de producción a local, no lo lances allí con la clave real: borraría vídeos de producción.

**Subir un vídeo:** Admin → Resources → recurso de tipo Vídeo ya guardado → panel "Vídeo". En la tabla del módulo, la columna "Vídeo" muestra el estado y enlaza a esa página.
- MP4, MOV, MKV o WebM de hasta 5 GB. Necesita JavaScript y no depende del botón "Guardar".
- El archivo va del navegador a Bunny (TUS, con `static/js/vendor/tus.min.js`), sin pasar por Django. El servidor solo genera una firma que sirve para ese vídeo y caduca a las 24 horas. La API key no sale del servidor.
- Si se corta la conexión, continúa sola al volver (hasta unos 5 minutos de corte). Al cerrar o recargar la página, hay que empezar de nuevo.
- Cuando termina la subida se puede cerrar la página: Bunny procesa el vídeo por su cuenta.

**Estados:** subiendo, procesando, listo, error y borrado. Se actualizan con la página del recurso abierta o con el comando. El registro completo está en Admin → Vídeos en Bunny, de solo lectura.
- `Resource.video_ref` es el vídeo que ve el alumno. No se ve en el admin y se rellena solo cuando el vídeo queda listo. Los identificadores escritos a mano y los `pending://` anteriores siguen funcionando.
- **El alumno**, si aún no hay vídeo y el primero se está procesando, ve "El vídeo se está preparando. Vuelve en unos minutos.". La página del alumno nunca llama a Bunny.
- **Una subida cancelada** o interrumpida sale como "Subiendo" hasta que el comando la da por abandonada, a las 48 horas. Mientras tanto se puede subir otro vídeo.

**Reemplazar:** el alumno sigue viendo el vídeo anterior hasta que el nuevo está listo. Si el nuevo falla, el anterior se queda.

**Borrado en Bunny.** No se puede deshacer, y solo lo hace el comando:

| Vídeo | Se borra |
| --- | --- |
| Fallido o abandonado (48 horas subiendo) | En la siguiente ejecución |
| Reemplazado | Pasado `BUNNY_EMBED_TOKEN_TTL` (1 hora) |
| De un recurso eliminado, también con su módulo o su curso | A los 30 días. Hasta entonces, restaurarlo recupera el vídeo |

Un vídeo que usa otro recurso no se borra. La confirmación de eliminar avisa de cuántos vídeos se borrarán. Pasados los 30 días, el recurso se puede restaurar, pero vuelve sin vídeo.

**Comando `sincronizar_videos`:** actualiza los estados y hace los borrados.

  docker compose exec web python manage.py sincronizar_videos

- **Frecuencia prevista:** cada 5 minutos. La programación llega con la SPEC 08. Hasta entonces se lanza a mano. Sin él, nada se borra, y un vídeo subido solo pasa a "listo" al abrir la página de su recurso.
- **Simulación:** `--dry-run` lista lo que consultaría, marcaría y borraría, sin llamar a Bunny ni cambiar nada.
- **Resumen:** "Listos: N. En proceso: N. Con error: N. Borrados: N. Fallos de conexión: N.".
- **Código de salida 1** si falló alguna llamada a Bunny; se reintenta en la siguiente ejecución. Un vídeo que Bunny no pudo procesar no cuenta como fallo: se ve en el admin. Sin configurar Bunny, no hace nada y termina con 0.
- Dos ejecuciones a la vez no se pisan (bloqueo por fila).

El cliente de la API está en `apps/media_video/bunny.py`, las reglas en `apps/media_video/services.py` y el panel en `apps/catalog/video_admin.py`.

## Diseño visual: la maqueta es la fuente de la verdad
El diseño de la plataforma sale de `maqueta_sumaclaridad/` (HTML, CSS y JS estáticos). Ante cualquier duda visual, manda la maqueta.
- `static/css/styles.css` es una **copia byte a byte** de `maqueta_sumaclaridad/css/styles.css`. No se edita en Django: si cambia la maqueta, se vuelve a copiar.
- Fuentes locales (sin Google Fonts): Bodoni Moda y Poppins en `static/fonts/` (woff2, subconjuntos latin y latin-ext, con sus licencias OFL). Se declaran en `static/css/fonts.css`.
- `static/js/app.js`: menú lateral, validación de formularios, carrusel, acordeón de preguntas frecuentes, mostrar contraseña, avisos cerrables, contador de caracteres y póster del vídeo (carga el iframe de Bunny al pulsar play). Sin dependencias.
- Piezas comunes: `templates/base.html`, `templates/partials/header.html` (`dark=True` para la cabecera oscura), `partials/footer.html` (`from="papel|exhibicion|granite"`: color de la sección anterior para la cenefa), `partials/form_field.html` y `partials/error_summary.html`.
- Los formularios usan `MaquetaFormMixin` (`apps/accounts/forms.py`) para aplicar las clases de la maqueta.
- `styles.css` es el único CSS de diseño (el `app.css` provisional se retiró en la SPEC 06b). Donde la maqueta no tiene regla para un caso real (imagen real dentro de un marcador, iframe del vídeo), las plantillas usan un `style` en línea mínimo.
- Página de inicio: pantalla 01 (`templates/pages/home.html`).
- Pantallas del curso: 07 Mis cursos (`templates/curso/home.html`), 08 Módulos (`modules_list.html`, incluye la 12 "Curso completado" cuando todos los módulos están aprobados) y 09 Detalle de módulo (`module_detail.html`). El vídeo muestra el póster de la maqueta y carga el reproductor de Bunny al pulsar play.
- **El vídeo necesita JavaScript:** el reproductor de Bunny no funciona sin JS, ni siquiera dentro de su iframe. Sin JS, el marco del vídeo muestra "Para ver el vídeo, activa JavaScript en tu navegador." (`<noscript>` de `module_detail.html`).
- **Bloque `before_main`** (`templates/base.html`): lo que la maqueta pone entre la cabecera y `<main>`. Lo usan la barra del curso de la 09 (`course-bar` con migas, botón "Módulos" e índice `module-index`) y el aviso "Curso completado" de la 08.
- **`module-index`:** la maqueta lo dibuja con 6 columnas fijas. La plantilla pone `style="grid-template-columns: repeat(N, 1fr)"` en línea, con N = módulos visibles, hasta que la maqueta tenga su regla (`specs/pendientes-para-afinar.md`, punto 20).
- **"Mis certificados"** (Mi cuenta, pantalla 06) no tiene diseño propio en la maqueta: se arma con las `card` de esa pantalla (`specs/pendientes-para-afinar.md`, punto 19).

## Página de inicio
Todo el contenido se edita en Admin → Página de inicio. Son fijos los textos de los botones, que dependen de la sesión, y la numeración. La migración `pages.0002` carga los textos iniciales.
- **Curso destacado:** la Home presenta un solo curso, publicado y con al menos un módulo publicado. Si el elegido no lo cumple, o no hay ninguno elegido, usa el primero que lo cumpla, por orden de título. La ayuda del campo indica cuál se está usando.
- **Cifras automáticas**, en cualquier texto de esa pantalla:
  - `{modulos}` se cambia por el número de módulos publicados: "Los {modulos} módulos" → "Los 6 módulos".
  - `[con uno|con varios]` elige el texto según haya un módulo o varios: "[El módulo|Los {modulos} módulos]" → "El módulo" o "Los 6 módulos".
- **Máximo 4** datos de portada, datos del curso y pasos. Con más se rompe el diseño, así que el admin no deja guardarlos.
- **Preguntas frecuentes**, sin máximo. Cada una tiene dos casillas: "Activa" (se publica) y "Mostrar en home". La Home muestra las que tienen las dos.
  - **Página propia** `/preguntas-frecuentes/`: todas las activas, estén o no en la Home, en su orden y con el mismo acordeón (`templates/partials/faq_lista.html`). El pie y el menú lámina enlazan a ella.
  - **"Ver todas las preguntas":** sale bajo el acordeón de la Home solo si hay alguna pregunta activa sin "Mostrar en home". Si no, la página repetiría lo mismo.
  - **Acordeón suave y de altura fija** (`static/js/faq.js`, solo en esas dos páginas): las preguntas se abren y se cierran con una transición, y la lista reserva el alto de su pregunta más larga abierta, para que la sección de abajo no se mueva. Sin animación con "reducir movimiento" del sistema. Sin JavaScript, funciona el acordeón nativo.
- **Opiniones:** las 6 aprobadas más recientes, firmadas con nombre, inicial y cargo ("Ana T."). La casilla "Mostrar opiniones" oculta la sección.
- **Resumen de cada módulo:** se edita en Admin → Modules (`resumen_es`). Si está vacío, sale el "resumen común" de la página de inicio.
- **Imágenes** (portada, "Para quién es" y cierre): opcionales. Como las del curso, se guardan en S3 bajo `public/home/` y se convierten a WebP (ver "Archivos y S3").

Los botones y los enlaces de los módulos cambian según el visitante: sin sesión, con acceso al curso destacado (matrícula vigente o staff) o con sesión pero sin acceso. Las reglas están en `apps/pages/services.py` y la vista en `apps/pages/views.py`.

## Opiniones
Los alumnos escriben su opinión sobre el curso (20 a 600 caracteres) en `/accounts/opinion/`. No se publica nada hasta que el equipo la aprueba.
- **Moderación:** Admin → Opiniones, con las acciones "Aprobar" y "Rechazar". El texto no se puede editar. Se guarda quién la revisó y cuándo.
- **Una pendiente como máximo por usuario.** Cuando el equipo la revisa, el alumno puede enviar otra. Las anteriores se conservan.
- **Quién puede opinar:** Admin → Configuración de opiniones. El cambio se aplica al momento, sin reiniciar. Niveles:
  - Cualquier usuario registrado.
  - Matrícula activada, vigente o caducada (**por defecto**).
  - Solo matrícula vigente.
  - Curso terminado, con certificado emitido.
- **En la página de inicio:** `Review.objects.para_home()` devuelve la última opinión aprobada de cada usuario activo, de la revisión más reciente a la más antigua. La Home muestra las 6 primeras, así que una opinión aprobada puede no verse.

Las reglas están en `apps/reviews/services.py`.

## Contenido del cliente
Dos documentos para pedir al cliente, en un solo envío, todos los textos, archivos y datos que faltan. Están en `documentos/cliente/`:
- `solicitud-de-contenido.pdf`: la lista de lo que se pide, con explicación, ejemplo, límite y si es obligatorio.
- `plantilla-de-contenido.docx`: los mismos datos, con los mismos números y un hueco para cada respuesta.

Los dos salen de `contenido.py`. Si cambia lo que se pide, se edita ese archivo y se vuelven a generar: no se editan a mano. Los límites de caracteres se leen de los modelos.

```sh
# Una vez, y de nuevo si se recrea el contenedor: la web no necesita python-docx
docker compose exec web pip install -r documentos/cliente/requirements.txt

# Modelo, sin datos personales: actualiza los dos documentos del repositorio
docker compose exec web python documentos/cliente/generar.py

# Para enviar: los deja en documentos/cliente/envio/
docker compose exec web python documentos/cliente/generar.py \
  --enlace-drive "https://…"
```

- **Parámetros:** para enviar basta con `--enlace-drive`. Con él se pueden añadir `--fecha-limite 2027-01-15` (no puede ser pasada), `--contacto-nombre` y `--contacto-correo`.
- **Los documentos con datos personales no van al repositorio.** Quedan en `envio/`, que git ignora. El enlace de la carpeta daría acceso al contenido de pago.
- **Carpeta de Google Drive:** se crea a mano y se comparte solo con las personas que tengan que usarla. Su estructura y los nombres de archivo están en la segunda página del PDF.
- **Cuando llegue el contenido:** `documentos/cliente/guia-de-carga.md` dice en qué pantalla del admin va cada respuesta. Después no hay que volver a ejecutar `seed_suma_claridad`, porque sobrescribe los textos.
- **Test:** si se añade al admin un campo de texto en español que no está en `contenido.py`, un test falla. Hay que pedirlo o añadirlo a `EXCLUIDOS` con su motivo.

## Textos legales
Política de privacidad, términos y condiciones y consentimiento de datos, para LATAM y España: seis textos en `/legal/<documento>/<ámbito>/` (por ejemplo, `/legal/terminos/espana/`).
- **Admin → Textos legales.** Los seis los crea la migración `pages.0005`, sin publicar. Se editan, pero no se añaden ni se borran.
- **Secciones:** cada texto se divide en secciones con título y cuerpo. El número ("1. Responsable") y el índice "En esta página" se ponen solos, por el campo "orden". El cuerpo es texto plano: una línea en blanco separa párrafos. El HTML se muestra como texto.
- **Publicación:** solo se puede publicar un texto con fecha de vigencia y al menos una sección. Sin publicar, los visitantes ven el aviso "Texto legal pendiente" con los títulos de las secciones, y el staff ve el texto completo con el aviso "Borrador: no publicado".
- **Versión:** la fecha "vigente desde", que se muestra como "Última actualización". No cambia sola: se cambia a mano cuando el cambio es relevante. Una errata no la cambia.
- **Ámbito del visitante:** decide los enlaces del pie, del registro y de la cuenta. Es la cookie `ambito_legal` (un año), que se guarda con el selector del pie. Sin cookie, España si la primera preferencia de idioma del navegador es `es-ES`, y LATAM en los demás casos. La página legal muestra siempre el ámbito de su URL.
- **Al registrarse** se guardan en el usuario el ámbito (`consent_scope`) y la fecha de vigencia del consentimiento de ese ámbito (`consent_version`). Si ese consentimiento no está publicado, la versión queda vacía y la cuenta se crea igual. Los usuarios anteriores a la SPEC 05b no tienen ámbito ni versión. Los dos campos se ven en Admin → Users, de solo lectura.
- **Volver a aceptar el consentimiento:** al publicar el consentimiento de un ámbito con una "vigente desde" posterior a la versión del alumno (o con el alumno sin versión), el alumno no entra a ninguna página privada hasta aceptarlo. Todas lo llevan a `/accounts/consentimiento/?next=<página>`, y al aceptar vuelve a la página que había pedido.
  - **Siguen accesibles:** la Home, las preguntas frecuentes, el contacto, los textos legales, cerrar sesión, recuperar contraseña, los archivos estáticos y el admin. Es una lista blanca: cualquier página privada nueva queda protegida sola.
  - **Nunca se pide** al staff ni a los superusuarios, ni si el consentimiento del ámbito no está publicado.
  - **Usuarios sin ámbito:** ven el consentimiento del ámbito del visitante, y al aceptar se guarda en su perfil.
  - **Correo de contacto:** campo "correo de contacto" de cada texto legal, en Admin → Textos legales. Solo lo muestra la pantalla del consentimiento: "Si no estás de acuerdo, escríbenos a {correo} para darte de baja.". Sin correo, no aparece la frase.
- **Historial de consentimientos:** Admin → Historial de consentimientos, y un bloque de solo lectura en la ficha de cada usuario. Cada registro y cada nueva aceptación guardan el ámbito, la versión ("vigente desde") y la fecha. Los usuarios que ya tenían consentimiento antes de la SPEC 10 tienen un registro con origen "Anterior a la SPEC 10". Nadie puede añadir, cambiar ni eliminar registros. No se guarda la IP. `consent_scope`, `consent_version` y `consent_date` del usuario siguen siendo la última aceptación.

Las reglas están en `apps/pages/services.py` y las vistas en `apps/pages/views.py`. El consentimiento pendiente está en `apps/accounts/services.py` y `apps/accounts/middleware.py`.

## Seguridad de la cuenta
- **Bloqueo del login (django-axes):** tras 5 fallos con el mismo correo desde la misma IP, ese correo queda bloqueado 30 minutos desde esa IP, también con la contraseña correcta. Aplica a `/accounts/login/` y a `/admin/login/`. Cuenta también los correos que no existen, y el mensaje es el mismo. Un inicio de sesión correcto pone el contador a cero.
- **Pantalla de bloqueo:** la de "Entrar" con el aviso "Demasiados intentos fallidos. Vuelve a intentarlo en 30 minutos o recupera tu contraseña." (estado 429). En `/admin/login/`, el formulario del admin con el mismo mensaje.
- **Desbloqueo:** al pasar los 30 minutos, al terminar la recuperación de contraseña (desbloquea ese correo desde cualquier IP) o borrando el intento en Admin → Axes → Access attempts.
- **Qué se guarda:** solo los intentos fallidos, con la IP. Los inicios de sesión correctos no se guardan. El comando `limpiar_intentos_acceso` borra los intentos de más de 30 días (`--dry-run` solo los cuenta). La SPEC 08 lo programa a diario. Hasta entonces:

  docker compose exec web python manage.py limpiar_intentos_acceso

- **Límites de envío:**
  - recuperar contraseña: 3 correos por hora por dirección (sin distinguir mayúsculas) y 10 por hora por IP. Por encima no se envía nada, pero se muestra la misma pantalla de "correo enviado", y queda un aviso en el log con el correo enmascarado;
  - registro: 5 cuentas creadas por hora por IP. Por encima, el formulario muestra "Demasiados registros desde tu conexión. Inténtalo más tarde.". Los envíos con errores no cuentan.
- **Caché:** los contadores viven en PostgreSQL (`DatabaseCache`, tabla `cache_django`), compartidos entre procesos. `docker/entrypoint.sh` ejecuta `createcachetable` al arrancar el contenedor.
- **IP real detrás de un proxy:** `AXES_IPWARE_PROXY_COUNT` en `.env`. Vacío en local. En producción, detrás de Caddy, `1` (SPEC 08). Sin ese valor, todos los alumnos comparten la IP del proxy en los límites de recuperación y registro.
- **Registro con la sesión iniciada:** `/accounts/register/` lleva a Mi cuenta. Recuperar contraseña sigue accesible con la sesión iniciada, porque Mi cuenta no tiene "cambiar contraseña".
- **Tests:** `client.login()` no funciona con axes (no pasa `request`). Usa `client.force_login(user)`, o `@override_settings(AXES_ENABLED=False)` si el test prueba la autenticación en sí.

La configuración está en `core/settings.py`, la pantalla de bloqueo en `apps/accounts/lockout.py` y los límites en `apps/accounts/limites.py`.

## Contacto
Formulario en `/contacto/` (nombre, correo, mensaje y casilla de consentimiento, todos obligatorios) y enlace a WhatsApp. Al enviarlo, lleva a `/contacto/enviado/`. Con la sesión iniciada, el nombre y el correo vienen rellenos y se pueden cambiar.
- **Datos de contacto:** Admin → Datos de contacto, un único registro. Se cambian sin desplegar:
  - **número de WhatsApp:** solo dígitos, con el prefijo del país y sin "+" (por ejemplo, `34600123456`). Vacío: no sale el bloque de WhatsApp;
  - **texto inicial** del mensaje de WhatsApp, que aparece ya escrito al abrir el chat;
  - **correo del negocio:** recibe una copia de cada mensaje. Vacío: los mensajes solo se guardan.
- **Mensajes:** Admin → Mensajes de contacto, del más reciente al más antiguo, con filtros por "atendido" y por reCAPTCHA. Solo se cambia la casilla "atendido": se responde desde el correo o el WhatsApp del negocio. Se pueden eliminar (derecho de supresión). Cada mensaje guarda el ámbito y la versión del consentimiento que aceptó, y el usuario si tenía la sesión iniciada. No se guarda la IP.
- **Copia por correo:** asunto "Nuevo mensaje de contacto: {nombre}", con "responder a" el correo del visitante y un enlace al mensaje en el admin. Para contestar basta con pulsar "Responder": la respuesta va al visitante. El envío se explica en "Correos". Si el envío falla, se escribe en el log, el mensaje queda guardado con "copia enviada" desmarcada y el visitante ve igualmente la página de gracias. Revisa esa columna si `correo_destino` está vacío o falla el correo.
- **reCAPTCHA v3**, invisible, con código propio (`apps/contact/recaptcha.py`, sin librerías). Variables en `.env`:
  - `RECAPTCHA_SITE_KEY` y `RECAPTCHA_SECRET_KEY`: claves v3 de https://www.google.com/recaptcha/admin, con el dominio del sitio (y `localhost` para probar en local);
  - `RECAPTCHA_UMBRAL`: puntuación mínima, de 0.0 (bot) a 1.0 (persona). Por defecto, `0.5`. Se ajusta sin tocar código.
  - Al enviar, `static/js/contacto.js` pide el token con la acción `contacto`. El script de Google solo se carga si hay clave pública, y la insignia se oculta porque el formulario lleva el texto legal de Google.
  - **Estados** que guarda cada mensaje:
    - `verificado`: puntuación igual o mayor que el umbral;
    - `sin_verificar`: Google no respondió en 5 segundos, o faltan las claves con `DEBUG=False` (con un aviso en el log). El mensaje se guarda: el límite por IP sigue activo y el admin ve la marca;
    - `omitido`: modo local, sin claves y con `DEBUG=True`.
  - **Se rechaza sin guardar** (el error ofrece WhatsApp): con claves y sin token, porque el navegador no ejecutó JavaScript, o con una respuesta de Google no válida, de otra acción o con puntuación bajo el umbral.
- **Límite por IP:** 5 mensajes por hora (`CONTACTO_POR_IP` en `apps/accounts/limites.py`, misma caché que la SPEC 10). Solo cuentan los mensajes guardados: los envíos con errores o rechazados por el reCAPTCHA no suman. Por encima, el formulario muestra "Has enviado varios mensajes seguidos. Inténtalo dentro de una hora o escríbenos por WhatsApp.". La clave del contador usa el hash de la IP. En producción necesita `AXES_IPWARE_PROXY_COUNT=1`, como el resto de límites.
- **Consentimiento pendiente:** `/contacto/` y `/preguntas-frecuentes/` siguen accesibles.

El formulario está en `apps/contact/forms.py`, las vistas en `apps/contact/views.py` y las plantillas en `templates/contact/`.

## Páginas de error
Con `DEBUG=False`, Django muestra las plantillas propias, en español y con el aspecto de la pantalla 05 (acceso denegado), con los botones "Ir al inicio" y "Contacto":
- `400.html` (solicitud no válida), `403.html` (acceso no disponible) y `404.html` (página no encontrada): extienden `base.html`, con la cabecera y el pie de la plataforma. El contenido común está en `templates/partials/error_contenido.html`.
- `500.html` (algo ha fallado) y `403_csrf.html` ("La página ha caducado", al enviar un formulario con el token CSRF caducado): HTML completo, sin `{% extends %}`, sin `{% url %}` y sin consultas, con una cabecera mínima y rutas fijas. Django muestra la 500 cuando algo ya ha fallado, quizá la propia base de datos, así que no puede depender de ella ni de la petición. La del fallo CSRF sigue la misma regla, y no muestra el motivo técnico. Django la busca por su nombre: no hace falta `CSRF_FAILURE_VIEW`.
- `templates/accounts/access_denied.html` sigue siendo la pantalla de matrícula (sin acceso o caducada).

**Cómo verlas en local:** con `DEBUG=True`, Django muestra sus páginas de depuración. Para ver las propias, arranca con `DEBUG=False` y `--insecure`, para que se sirvan los estáticos:

  docker compose exec -e DEBUG=False web python manage.py runserver 0.0.0.0:8001 --insecure

El puerto 8001 tiene que estar publicado en `docker-compose.yml`, o se usa `docker compose run --rm -p 8001:8001` en lugar de `exec`. Una URL inexistente muestra la 404. Para la 500, una vista de prueba local que lance una excepción, sin dejarla en el código.

## Correos
Todos los correos salen en HTML con la marca Suma Claridad y con una versión de texto plano.

| Correo | Cuándo se envía | Carpeta en `templates/emails/` |
| --- | --- | --- |
| Recuperar contraseña | Al pedirlo en `/accounts/password-reset/`. | `recuperar_contrasena/` |
| Aviso de caducidad | Con el comando `avisar_caducidad` (ver "Aviso de caducidad"). | `aviso_caducidad/` |
| Copia del contacto | Al recibir un mensaje en `/contacto/`, si hay correo del negocio. | `copia_contacto/` |
| Bienvenida | Al registrarse. | `bienvenida/` |

Hay un quinto correo, técnico, que no ve ningún alumno: la verificación al desplegar (`verificacion/`).

- **Plantillas:** cada carpeta tiene `asunto.txt`, `cuerpo.txt` y `cuerpo.html`. La cabecera y el pie están en `base.html` y `base.txt`, y el botón en `_boton.html`. Van con tablas y estilos en línea, sin imágenes ni archivos externos, porque muchos programas de correo los bloquean.
- **Vista previa:** http://localhost:8000/admin/correos/, solo para el staff. Muestra cada correo en HTML y en texto con datos de ejemplo (`apps/notifications/ejemplos.py`). No envía nada.
- **Envío:** todos usan `enviar(nombre, contexto, destinatarios, tipo=…, reply_to=…)`, de `apps/notifications/correos.py`. Con `tipo`, el envío queda en Admin → Correos enviados, con el error si falla. La copia del contacto no se registra ahí.
- **Si falla el envío:**
  - recuperar contraseña: se muestra la pantalla normal, para no revelar qué correos tienen cuenta;
  - bienvenida: la cuenta se crea igual y el alumno entra;
  - aviso de caducidad: se reintenta en la siguiente ejecución del comando;
  - copia del contacto: el mensaje queda guardado sin copia.
  - Los fallos de recuperar contraseña, bienvenida y copia del contacto quedan en el log.
- **En local** salen por la consola de `web` (`docker compose logs web`), porque `EMAIL_BACKEND` es el de consola.
- **Remitente:** `DEFAULT_FROM_EMAIL` en `.env`. Por defecto, `Suma Claridad <no-reply@sumaclaridad.com>`.
- **Enlaces:** usan `SITE_URL`, salvo el de recuperar contraseña, que usa el dominio de la petición.

**Integrar un proveedor externo:** los correos no dependen del proveedor, sino de la interfaz `MotorCorreo` (`apps/notifications/motores.py`).
1. Crear una clase que herede de `MotorCorreo`, con un método `enviar(correo)` que lance `ErrorEnvioCorreo` si falla. Sus claves van en variables de entorno.
2. Poner su ruta en `MOTOR_CORREO`. Por defecto es `apps.notifications.motores.MotorDjango`, que usa `EMAIL_BACKEND`.

Si el proveedor funciona por SMTP, no hace falta otra clase: basta con `MotorDjango` y los ajustes `EMAIL_*` de Django. Si `MOTOR_CORREO` no es válido, la web arranca igual, no se envía ningún correo y el log lo explica.

**Verificación al desplegar:** en cada arranque del contenedor, `docker/entrypoint.sh` ejecuta `verificar_correo`, que envía un correo real a `CORREO_LUFEP_VALIDACION`. También se puede lanzar a mano:

  docker compose exec web python manage.py verificar_correo

- Con la variable vacía no se envía nada. Es lo normal en local.
- Que termine bien significa que el proveedor aceptó el correo, no que llegó. Después de cada despliegue hay que mirar el buzón: si no llega, hay que revisar el log.
- Si falla o tarda más de 30 segundos, el log muestra un aviso y la web arranca igual.

**Si vienes de una versión con el nombre anterior del curso:**
- el `.env` local puede seguir con el nombre anterior en `POSTGRES_DB` y `POSTGRES_USER`. No los cambies con el volumen de Docker ya creado: eso no renombra la base de datos;
- los cursos que aún tengan el slug anterior se cambian a mano en Admin → Cursos. Sus URL cambian y no hay redirecciones.

## Aviso de caducidad
La matrícula caduca a los 6 meses de activarse. El comando `avisar_caducidad` envía un correo a cada alumno cuya matrícula vigente caduca en 15 días o menos.
- **Ejecución:** una vez al día, de forma automática (cron). No se lanza desde el admin. La programación diaria llega con la SPEC 08. Hasta entonces se lanza a mano:

  docker compose exec web python manage.py avisar_caducidad

- **Simulación:** `--dry-run` lista a quién se avisaría, sin enviar correos ni marcar nada.
- **A quién avisa:** matrículas vigentes (acceso activo y sin caducar) que caducan en 15 días o menos. Si un día no se ejecuta, el aviso sale al siguiente.
- **A quién no:** usuarios inactivos, staff, matrículas con certificado emitido y cursos sin publicar.
- **Una sola vez por fecha de caducidad:** al enviar, la matrícula guarda la fecha avisada (`aviso_caducidad_para`). Repetir el comando no reenvía nada. Si la matrícula se renueva, su fecha de caducidad cambia y se vuelve a avisar cuando entra en la ventana.
- **Fallos:** si falla un envío, el comando sigue con los demás, no marca esa matrícula (se reintenta al día siguiente) y termina con código de salida 1.
- **Enlace del correo:** `{SITE_URL}/curso/<slug>/`. `SITE_URL` se configura en `.env` (por defecto `http://localhost:8000`). En producción hay que fijarla con el dominio real, o los enlaces apuntarán a `localhost`.
- **Correo:** plantillas en `templates/emails/aviso_caducidad/`. El envío y el proveedor se explican en "Correos".
- **Admin → Matrículas:** columna y filtro "Aviso de caducidad" ("Avisada" / "Sin avisar"), de solo lectura.

La selección está en `Enrollment.objects.por_avisar_caducidad()` (`apps/enrollment/models.py`) y el envío en `apps/notifications/services.py`.

## Publicar y eliminar cursos
El admin aplica estas reglas en la ficha del curso, en la del módulo y en las acciones masivas. Muestra el motivo, sin error 500. `Course.delete()` y `Module.delete()` aplican las mismas reglas fuera del admin.
- **Publicar un curso** exige al menos un módulo publicado. Se puede publicar el curso y añadir su primer módulo publicado en el mismo envío.
- **Un curso publicado no se queda sin módulos publicados:** no se despublica ni se elimina su último módulo publicado. Primero se despublica el curso.
- **Matrículas vigentes:** un curso con matrículas vigentes no se despublica ni se elimina. Con matrículas solo caducadas o desactivadas, sí.
- **Eliminar un curso lo despublica.** Restaurarlo lo deja sin publicar.
- **Restaurar un curso** no se puede si otro curso activo usa su slug. Hay que cambiar el slug antes. La acción "Restaurar seleccionados" avisa y sigue con los demás.

"Matrícula vigente" es siempre `Enrollment.objects.in_effect()`. Las reglas están en `apps/catalog/models.py` y el admin en `apps/catalog/admin.py`.

## Certificado
- **Cuándo se emite:** cuando el alumno tiene aprobados todos los módulos **publicados** del curso. Los módulos sin publicar o eliminados no cuentan. Un curso sin módulos publicados no da certificado.
- **Emisión automática:** al despublicar o eliminar un módulo publicado, se emite el certificado a cada matrícula vigente del curso que queda con todo aprobado. Si una falla, queda en el log y se sigue con las demás. Eliminar el curso entero no emite nada.
- **Nunca se revoca:** publicar un módulo nuevo no cambia los certificados emitidos. No se emiten certificados nuevos de un curso eliminado.
- **Descarga:** desde la pantalla 08 (`/curso/<slug>/certificado/`, con matrícula vigente) y desde Mi cuenta → "Mis certificados" (`/accounts/certificados/<codigo>/`), también con la matrícula caducada o el curso eliminado. Nadie descarga el certificado de otro usuario: responde 404.
- **Límite:** una descarga cada 24 horas por certificado, sumando las dos pantallas (`Certificate.ultima_descarga`). Mientras tanto, las dos pantallas muestran desde qué fecha y hora (de Bogotá) se puede volver a descargar.

La emisión está en `apps/enrollment/models.py` y `apps/enrollment/signals.py`, y la entrega del PDF en `apps/documents/services.py`.

## Borrado lógico
Todo lo que se puede eliminar se marca y deja de verse; no se borra de la base.
- **Qué entra:** usuarios, cursos, módulos, recursos, matrículas, avances, certificados, opiniones, datos/pasos/preguntas de la Home, secciones legales, y los correos enviados (recuperación de contraseña, aviso de caducidad, bienvenida y verificación).
- **Qué no se borra:** la página de inicio, la configuración de opiniones y los seis textos legales. El admin no deja eliminarlos.
- **Admin:** el listado muestra solo los activos. El filtro «Eliminado» enseña los retirados. La acción «Restaurar seleccionados» los recupera, junto con lo que se eliminó en la misma cascada.
- **Si la restauración choca** con otro registro activo (mismo slug de curso o de módulo, misma matrícula, mismo avance, o un segundo vídeo publicado en el módulo), no se restaura y el admin muestra el motivo. Si choca algo de su cascada, no se restaura nada: hay que resolver el choque antes. Los demás registros elegidos sí se restauran.
- **Vídeos:** los de un recurso eliminado se borran de Bunny a los 30 días (ver "Vídeo").
- **Cascada:** al eliminar un curso se marcan sus módulos, recursos, matrículas y avances, y el curso queda sin publicar. Al eliminar un usuario se marcan sus matrículas y opiniones, y la cuenta queda inactiva.
- **Los certificados no entran en la cascada:** siguen vivos aunque se elimine su curso, su matrícula o su usuario. Solo se eliminan si el admin los elimina directamente.
- **Unicidad:** el slug del curso y el del módulo solo tienen que ser únicos entre los registros activos. El email de un usuario eliminado sigue reservado: Django exige que el campo de acceso sea único.
- **Correos:** cada envío queda en Admin → Correos enviados. Retirarlo del admin no lo borra de la base.
- **Historial de consentimientos (`ConsentimientoAceptado`):** no se elimina nunca, ni en la cascada del usuario. Es la prueba legal de quién aceptó qué versión y cuándo.
- **Intentos de acceso (axes):** borrar un `AccessAttempt` en el admin, o con `limpiar_intentos_acceso`, es un borrado real.

La regla está en `core/soft_delete.py`. El admin usa `core/soft_delete_admin.py`. La comprobación al restaurar sale de las `UniqueConstraint` de cada modelo con la condición `deleted_at__isnull=True`: una restricción nueva queda cubierta sin escribir código.

## Tests
docker compose exec web python manage.py test



## Pendientes mios
- revisar las variables de entorno y contrastar con IA