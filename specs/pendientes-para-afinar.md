# Pendientes para afinar

Ideas y mejoras detectadas que aún no tienen spec.
Cada punto indica de dónde salió. Cuando uno se convierta en spec, se marca con el número de la spec.

**Specs por escribir** (reparto del 2026-12-22):

| Spec | Puntos | Depende de |
| --- | --- | --- |
| SPEC 08 — Producción | 17 | Cuentas y servidor |
| SPEC 15 — Ajustes con la maqueta | 16, 19, 20, 23 y 24 | El diseño de la maqueta |
| SPEC 16b — Borradores de los textos legales | 25 | Los datos de la sección 7 de la solicitud de contenido (SPEC 16) |

---

## 1. Reintentos hacia S3 cuando falle el guardado

- **Origen:** SPEC 02 (D3, respaldo local de almacenamiento).
- **Fecha:** 2026-12-14
- **Situación actual tras SPEC 02:** el respaldo local solo se activa cuando `AWS_S3_BUCKET` está vacío y `DEBUG=True`. Si S3 está configurado pero falla en tiempo de ejecución (red, credenciales caducadas, caída del servicio), el guardado lanza un error y no hay reintento.
- **Lo que se quiere:** un sistema que, si S3 falla y el PDF (certificado u otro) se guarda en local, reintente más tarde subirlo a S3 y, al lograrlo, actualice la referencia y borre la copia local.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Cómo se ejecutan los reintentos: comando de management con cron, o una cola (Celery/RQ)?
  - ¿Cuántos reintentos y con qué espera entre uno y otro?
  - ¿Dónde se registra el estado pendiente: un campo en `Certificate`, o un modelo nuevo de "subidas pendientes"?
  - ¿Se avisa al admin si se agotan los reintentos?
  - ¿Debe permitirse el guardado local en producción solo para este caso, a pesar de la regla `DEBUG=True` de SPEC 02?
- **Spec:** SPEC 12 (archivos en S3). Resuelto: si S3 falla, el certificado, el PDF de módulo o la imagen se guarda en una copia local (también con `DEBUG=False`) con una `SubidaPendiente` (modelo genérico de `apps/documents`), y mientras tanto se sirve desde ella. El comando `reintentar_subidas_s3` (cron, sin cola) lo reintenta hasta 20 veces; al lograrlo borra la copia local, y al agotarse queda "agotada", con ERROR en el log y código de salida 1, sin correo. El admin ve las subidas y tiene la acción "Reintentar ahora". La copia temporal con marca de agua no se reintenta: si falla, se entrega en la respuesta.

## 2. Páginas de error 404 y 500 personalizadas

- **Origen:** SPEC 02 (paso 7, `PdfDownloadView` responde 404 ante un `pdf_ref` inválido).
- **Fecha:** 2026-12-14
- **Situación actual:** con `DEBUG=False` Django muestra sus páginas genéricas de 404 y 500, sin el diseño de la plataforma.
- **Lo que se quiere:** plantillas `templates/404.html` y `templates/500.html` con el diseño del cliente y en español.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿También 403 (hoy `accounts/access_denied.html`) y 400 pasan al mismo estilo?
  - ¿Va junto con la aplicación de la maqueta (SPEC 06) o en una spec propia?
  - ¿La 500 debe ser HTML estático sin contexto (no puede depender de la base de datos)?
- **Spec:** SPEC 11 (paso 7). Resuelto: 400, 403, 404 y 500 en español con el aspecto de la pantalla 05, y una página propia para el fallo CSRF ("La página ha caducado"). La 500 y la del fallo CSRF son HTML completo, sin base de datos ni petición. `access_denied.html` sigue para la matrícula.

## 3. Maquetación de los correos

- **Origen:** SPEC 06 (maqueta base y cuenta).
- **Fecha:** 2026-12-14
- **Situación actual:** hay dos correos, los dos en texto plano sin diseño:
  - recuperación de contraseña (`templates/accounts/password_reset_email.html` + `password_reset_subject.txt`);
  - aviso de caducidad a −15 días, desde la SPEC 04 (`templates/notifications/aviso_caducidad_email.txt` + `aviso_caducidad_subject.txt`).
- El backend de correo es de consola.
- **Correos previstos por el plan:** recuperación de contraseña, bienvenida, copia del formulario de contacto, aviso de reseña recibida y aviso de caducidad a −15 días.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Diseña el cliente una maqueta de correo, o se deriva de `maqueta_sumaclaridad/` (colores, marca, tipografía con fuentes de respaldo)?
  - ¿HTML + versión de texto plano en cada correo?
  - ¿Plantilla base común (`templates/emails/base.html`) con cabecera y pie de marca?
  - ¿Estilos en línea a mano o con una herramienta (por ejemplo `premailer`)?
  - ¿Se prueba en clientes reales (Gmail, Outlook, Apple Mail) antes del go-live?
  - ¿Va junto con la integración de Resend/SES o en una spec propia?
- **Spec:** SPEC 13 (correos y marca). Resuelto: los correos de recuperar contraseña, aviso de caducidad, copia del contacto y bienvenida (nuevo) salen en HTML y texto plano, con una base común derivada de la maqueta y estilos en línea a mano (`templates/emails/`). Todos usan un único servicio (`apps/notifications/correos.py`) y una interfaz de motor (`MotorCorreo`) para integrar el proveedor. Vista previa para el staff en `/admin/correos/` y correo de verificación en cada arranque (`verificar_correo`). El aviso de reseña recibida queda fuera: si hace falta, va en otra spec. El proveedor real y la prueba en Gmail, Outlook y Apple Mail van en la SPEC 08 (punto 17).

## 4. Registro con la sesión iniciada

- **Origen:** SPEC 06 (paso 8, verificación visual).
- **Fecha:** 2026-12-14
- **Situación actual:** con la sesión iniciada, `/accounts/register/` sigue mostrando el formulario de registro (con la cabecera de usuario). En cambio, `/accounts/login/` ya redirige al perfil.
- **Lo que se quiere:** decidir qué ve un usuario autenticado que entra en el registro.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Redirige al perfil, igual que el login, o muestra un aviso "Ya tienes una cuenta" con enlace a Mi cuenta?
  - ¿Se aplica lo mismo a recuperar contraseña con la sesión iniciada?
  - ¿Va junto con la Home pública (SPEC 05) o en una spec propia?
- **Spec:** SPEC 10 (paso 1). Resuelto: el registro con la sesión iniciada redirige a Mi cuenta. Recuperar contraseña sigue accesible, porque Mi cuenta no tiene "cambiar contraseña".

## 5. El certificado exige aprobar también los módulos no publicados

- **Origen:** SPEC 06b (riesgo detectado al diseñar el progreso de la pantalla 08).
- **Fecha:** 2026-12-15
- **Situación actual:** `Enrollment.all_modules_approved()` (`apps/enrollment/models.py`) compara los `ModuleCompletion` aprobados con `self.course.modules.count()`, que incluye los módulos con `is_published=False`. `issue_certificate_if_ready()` y `certificate_ready` (en `CourseModuleListView`) dependen de ese método. Un alumno que aprobó todos los módulos que puede ver no recibe el certificado si el curso tiene algún módulo sin publicar, y no tiene forma de saber por qué.
- **Lo que se quiere:** corregir el comportamiento para que el certificado se entregue al aprobar todos los módulos **publicados**. Los módulos sin publicar no cuentan.
- **Requisito añadido por el usuario (2026-12-15): un curso sin módulos no se puede publicar.** Debe tener como mínimo 1 módulo para poder publicarse y mostrarse en Mis cursos (pantalla 07).
  - **Situación actual:** nada lo impide. Un curso publicado sin módulos aparece en 07 con "0 módulos" y su pantalla 08 muestra "0 de 0" con el certificado bloqueado, porque `all_modules_approved()` devuelve `False` con 0 módulos.
  - **Lo que se quiere:** validarlo en el admin al marcar `Course.is_published`, con un mensaje claro (por ejemplo: "Un curso necesita al menos un módulo para publicarse."). Así el caso de 0 módulos deja de llegar al alumno y el certificado nunca queda bloqueado por esa razón.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿El mínimo es 1 módulo **publicado** o 1 módulo cualquiera? (Recomendación: publicado. Es coherente con contar solo los módulos publicados para el certificado y con lo que ve el alumno.)
  - ¿Qué pasa si un curso ya publicado se queda sin módulos (se borra o se despublica el último)? Opciones: (a) impedir esa acción mientras el curso esté publicado, (b) despublicar el curso automáticamente y avisar al admin.
  - ¿Se valida también en el inline de módulos del curso (mismo formulario que `is_published`), igual que la regla del vídeo de la SPEC 06b?
  - ¿Qué se hace con los cursos ya publicados sin módulos al desplegar: se revisan a mano o se despublican con una migración de datos?
  - Si un módulo se publica después de emitido el certificado, ¿el certificado sigue siendo válido? (Recomendación: sí; el certificado no se revoca.)
  - Si se despublica un módulo y con eso un alumno pasa a tener todos los publicados aprobados, ¿se emite el certificado automáticamente (señal al guardar `Module`) o en la siguiente aprobación?
  - ¿Hace falta un comando de management para revisar las matrículas existentes y emitir los certificados que ya correspondan?
  - ¿Va como spec propia o junto con otra del curso?
- **Spec:** SPEC 09.

## 6. Todas las imágenes de la web, administrables y en S3

- **Origen:** SPEC 06b (campo `Course.image`), SPEC 05 (imágenes de `HomePage`) y decisión del usuario.
- **Fecha:** 2026-12-15
- **Requisito confirmado por el usuario (2026-12-15):** todas las imágenes de la web deben ser administrables. Se cargan desde el admin y se guardan en S3. Ninguna imagen de contenido va fija en `static/` ni en las plantillas.
- **Situación actual tras SPEC 06b:**
  - La única imagen administrable es `Course.image` (tarjeta de 07 y portada de 12). Se guarda en `media/public/courses/` y Django solo la sirve con `DEBUG=True` (`core/media.py`). En producción no se vería.
  - **Desde la SPEC 05** hay tres más, en `HomePage` (`apps/pages/models.py`): `hero_imagen` (foto de portada), `curso_imagen` (arco de "Para quién es") y `cierre_imagen` (foto de cierre). Se suben en Admin → Página de inicio, se guardan en `media/public/home/` y tienen la misma limitación: con `DEBUG=False` no se ven.
  - En `static/` y `templates/` no hay archivos de imagen fijos (revisado el 2026-12-15). La única etiqueta `<img>` es la de `Course.image` en `templates/curso/home.html`; en la portada de 12 la misma imagen va como fondo de `finale__media`. Los `url()` de `static/css/styles.css` son SVG decorativos incrustados en el CSS (cenefas e iconos), no imágenes de contenido.
  - Sin foto, la Home (pantalla 01) muestra el fondo de la maqueta sin rótulo. Las pantallas que aún no existen (legales) usan marcadores "Fotografía pendiente del cliente" en la maqueta.
- **Lo que se quiere:**
  1. **Verificar** que todas las imágenes de la web son administrables y se guardan en S3: buscar en `templates/`, `static/` y en cada `ImageField`/`FileField` de imagen de los modelos.
  2. **Si ya está listo:** solo avisar, sin cambios.
  3. **Si no está listo:** hacer los cambios necesarios:
     - convertir cada imagen fija de contenido en un campo de imagen editable desde el admin;
     - guardar las imágenes en S3 y servirlas en producción;
     - mantener el marcador de la maqueta cuando el campo está vacío.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Mismo bucket que los PDF con un prefijo público (`public/`), o un bucket aparte?
  - ¿URL pública directa, CloudFront o URL prefirmada?
  - ¿`django-storages` o el cliente `boto3` actual?
  - ¿Se redimensiona o se convierte a WebP al subir? ¿Límite de tamaño?
  - ¿Los SVG decorativos del CSS, iconos y logotipo quedan fuera de la regla? (Recomendación: sí. Son diseño, no contenido, y viven en la maqueta.)
  - ¿Cómo se pasan a S3 las imágenes subidas en local antes del go-live: se vuelven a subir a mano o con un comando?
  - ¿Va junto con la SPEC 08 (producción) o en una spec propia antes del go-live?
- **Spec:** SPEC 12 (archivos en S3). Resuelto: revisado el 2026-12-21, no hay imágenes de contenido fijas en `templates/` ni `static/` (los SVG del CSS quedan fuera). Las cuatro imágenes (`Course.image` y las tres de `HomePage`) se guardan con `django-storages` en el mismo bucket, bajo `public/`, con URL directa sin firma (`AWS_S3_CUSTOM_DOMAIN` para CloudFront). Al subirlas se convierten a WebP (2000 px como mucho, calidad 82; JPG, PNG y WebP de hasta 10 MB). Usan los mismos reintentos que los PDF. Las subidas antes de la SPEC 12 se vuelven a subir a mano.

## 7. Barra del curso en el detalle de módulo (pantalla 09)

- **Origen:** SPEC 06b (paso 9, verificación visual).
- **Fecha:** 2026-12-15
- **Situación actual:** `templates/curso/module_detail.html` no tiene la barra `course-bar` de `maqueta_sumaclaridad/09-modulo.html`. En la maqueta está fuera de `<main>`, entre la cabecera y el contenido, y no se incluyó en la SPEC 06b. Hoy en la 09 se llega a los demás módulos con el paginador y con el botón "Ver todos los módulos".
- **Lo que se quiere:** añadir la barra de la maqueta:
  - `course-bar`, fija al hacer scroll;
  - migas `crumbs`: "{curso}" (enlace a la 08) / "Módulo {NN}";
  - botón "Módulos" (`course-bar__btn`, `data-sheet-open="modules-sheet"`) que abre la misma hoja de módulos;
  - índice horizontal `module-index` (visible desde 1024 px) con cada módulo, su número, su título, el check `module-index__done` si está completado y `aria-current="page"` en el actual.
- **Datos:** ya existen en `ModuleDetailView` (`sheet_items`: módulo, título, número, completado y actual). No hace falta cambiar la vista.
- **Preguntas a resolver cuando se haga la spec:**
  - `.module-index__list` usa `grid-template-columns: repeat(6, 1fr)` en `styles.css`. Con más o menos de 6 módulos (por ejemplo, 7 en la vista de staff), ¿se acepta que parta en dos filas, o se pide a la maqueta una regla que se adapte al número de módulos? (`styles.css` no se edita en Django.)
  - ¿Se mantiene "Ver todos los módulos" en el paginador, además del botón "Módulos" de la barra, como en la maqueta?
- **Spec:** SPEC 09.

## 8. Aviso de curso completado en la pantalla 08

- **Origen:** SPEC 06b (paso 9, verificación visual).
- **Fecha:** 2026-12-15
- **Situación actual:** con todos los módulos aprobados, `templates/curso/modules_list.html` muestra la sección "Curso completado" (pantalla 12), pero no el aviso que la maqueta pone arriba de la página. En `maqueta_sumaclaridad/08-modulos.html` está fuera de `<main>` (estado `todos`) y no se incluyó en la SPEC 06b.
- **Lo que se quiere:** mostrar el aviso de la maqueta cuando `certificate_ready` es verdadero:
  - `sysmsg sysmsg--success` con el icono ✓ y el texto "Completaste los {N} módulos. Tu certificado ya está disponible." (cifra dinámica, como el resto de contadores de la SPEC 06b);
  - botón de cerrar `sysmsg__close` con `data-dismiss` y `aria-label="Cerrar mensaje"` (el comportamiento ya existe en `static/js/app.js`).
- **Preguntas a resolver cuando se haga la spec:**
  - ¿El aviso se muestra siempre que el curso está completado, o solo la primera vez (habría que guardar que el alumno ya lo vio o lo cerró)?
  - ¿Cerrar el aviso es solo para esa visita (JS) o se recuerda entre visitas?
  - ¿Va junto con el punto 7 en una spec "ajustes de maqueta del curso"?
- **Spec:** SPEC 09.

## 9. Comprobar en un navegador el vídeo de la 09 con JavaScript desactivado

- **Origen:** SPEC 06b (verificación de los criterios de aceptación, criterio "Con JS desactivado, el vídeo de 09 se puede reproducir").
- **Fecha:** 2026-12-15
- **Tipo:** pendiente de comprobación (no de desarrollo).
- **Situación actual:** el criterio solo está comprobado con un test automático (`VideoPosterMaquetaTests.test_el_iframe_solo_esta_dentro_de_noscript`): el único iframe de Bunny está dentro de `<noscript>`, después del póster y del botón de play, con `position:absolute; inset:0`. No se pudo comprobar en un navegador real: la extensión Claude in Chrome se desconectó y Chrome headless no genera capturas ni vuelca el DOM con JavaScript desactivado.
- **Cómo comprobarlo:**
  1. Arrancar la app (`docker compose up`) con `BUNNY_LIBRARY_ID` y `BUNNY_TOKEN_SECURITY_KEY` configurados, y un módulo con un vídeo publicado con `video_ref` válido.
  2. En Chrome: DevTools → Ctrl+Shift+P → "Disable JavaScript".
  3. Abrir la pantalla 09 de ese módulo con un alumno con matrícula vigente.
  4. **Se espera:** el reproductor de Bunny ocupa el marco del vídeo (tapa el póster y el botón de play) y el vídeo se reproduce.
- **Si falla:** corregir en `templates/curso/module_detail.html` (por ejemplo, ocultar el póster y el botón sin JS) y volver a comprobar.
- **Resultado (2026-12-19, SPEC 09 paso 10):** comprobado en Chrome con Bunny real. Con JS el vídeo se reproduce. Sin JS no: el reproductor de Bunny también necesita JS dentro de su iframe. Decisión del usuario: el vídeo necesita JS, y sin JS el marco muestra "Para ver el vídeo, activa JavaScript en tu navegador." en lugar del iframe.
- **Spec:** SPEC 09 (paso 10). Resuelto.

## 10. Formulario de contacto

- **Origen:** SPEC 03 (la SPEC 01 lo planteaba junto con las reseñas; el usuario decidió separarlo).
- **Fecha:** 2026-12-16
- **Situación actual:** la app `apps/contact` existe, pero está vacía. No hay formulario, ni enlace de WhatsApp o de correo en la plataforma.
- **Falta el diseño:** `maqueta_sumaclaridad/` no tiene pantalla de contacto, ni formulario, ni enlace de WhatsApp o de correo, y el brief de diseño tampoco lo menciona. La maqueta es la fuente de la verdad, así que hay que resolverlo antes de implementar.
- **Lo que se quiere (según la SPEC 01):**
  - formulario de contacto;
  - enlace `wa.me` a WhatsApp;
  - copia de cada mensaje al correo del negocio, por el backend de consola mientras no haya proveedor de correo real;
  - reCAPTCHA en el formulario (decidido en la SPEC 10: el reCAPTCHA se descartó para el registro y se usa en los formularios de contacto).
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Quién diseña la pantalla: se añade a la maqueta, o se deriva de sus componentes (tarjeta, campos, avisos)?
  - ¿Es una página propia, una sección de la Home (SPEC 05) o solo enlaces en el pie?
  - ¿Qué campos tiene y cuáles son obligatorios? ¿Se rellenan solos con la sesión iniciada?
  - ¿Los mensajes se guardan en la base de datos y se ven en el admin, o solo se envían por correo?
  - ¿Qué número de WhatsApp y qué correo del negocio se usan, y dónde se configuran: variables de entorno o admin?
  - ¿reCAPTCHA v2 (casilla) o v3 (invisible)? ¿Lleva además un límite de envíos por IP, como el registro (`apps/accounts/limites.py`, SPEC 10)?
  - ¿Hace falta la casilla de consentimiento de datos, como en el registro?
- **Spec:** SPEC 11 (pasos 3 a 6). Resuelto: página propia `/contacto/` con nombre, correo, mensaje y casilla de consentimiento obligatorios (rellenos con la sesión iniciada), y página de gracias. Mensajes guardados en el admin, donde solo se marca "atendido", con copia al correo del negocio. WhatsApp y correo en Admin → Datos de contacto. reCAPTCHA v3 con código propio y 5 mensajes por hora por IP. Pantallas derivadas de los componentes de la maqueta (punto 24).

## 11. Subir los PDF de módulo desde el admin

- **Origen:** revisión del código y decisión del usuario.
- **Fecha:** 2026-12-17
- **Requisito confirmado por el usuario (2026-12-17):** los PDF de módulo se suben desde el admin. Al subirlos se valida que el archivo sea realmente un PDF, se guarda en S3 o en local según el entorno y se aplican las normas de reintentos. Las imágenes siguen las mismas normas de guardado y reintentos (punto 6).
- **Situación actual:**
  - `Resource.pdf_ref` (`apps/catalog/models.py`) es un campo de texto. El admin solo permite escribir la key, no subir el archivo.
  - Para publicar un PDF hay que copiarlo a mano a S3 (o a `media/private/<pdf_ref>` en local) y escribir la misma ruta en el admin.
  - Nada comprueba que el archivo exista ni que sea un PDF. Si falta o está dañado, el error aparece cuando el alumno lo descarga.
- **Lo que se quiere:**
  1. **Subida:** un campo de archivo para los recursos de tipo PDF, tanto en el inline de recursos del módulo como en la página de `Resource`.
  2. **Validación:** comprobar el contenido del archivo, no solo la extensión ni el tipo que envía el navegador: debe empezar por `%PDF-` y poder abrirse con `pypdf` (ya es dependencia). Si no es válido, no se guarda nada y el admin muestra un mensaje claro (por ejemplo: "El archivo no es un PDF válido.").
  3. **Guardado:** en S3 si `AWS_S3_BUCKET` está configurado; en `media/private/` si está vacío y `DEBUG=True` (misma regla de la SPEC 02, con `save_private` de `apps/documents/storage.py`). El PDF base nunca tiene URL pública.
  4. **Referencia:** `pdf_ref` se rellena solo con la key generada. El administrador no la escribe.
  5. **Reintentos:** si S3 falla al guardar, se aplica el sistema del punto 1: copia local, reintento posterior, actualización de la referencia y borrado de la copia local.
- **Depende de:** punto 1 (reintentos hacia S3). Comparte decisiones con el punto 6 (imágenes en S3).
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Van los puntos 1, 6 y 11 en una sola spec de "archivos administrables y S3"? (Recomendación: sí, o el punto 1 primero, porque los otros dos usan sus reintentos.)
  - ¿Qué ve el alumno mientras el PDF está pendiente de subir a S3: la descarga desde la copia local o "Aún no disponible"?
  - ¿Tamaño máximo del archivo?
  - ¿Se rechazan los PDF con contraseña? (Recomendación: sí, porque no se les puede poner la marca de agua.)
  - ¿Qué forma tiene la key: `pdfs/<curso>/<modulo>/<nombre>.pdf`, como en la ayuda actual del campo, o con un identificador único para no sobrescribir archivos?
  - Al reemplazar un PDF o borrar el recurso, ¿se borra el archivo anterior o se conserva?
  - ¿`pdf_ref` queda visible como solo lectura o se oculta? ¿Qué pasa con los valores `pending://` y las keys ya escritas a mano?
- **Spec:** SPEC 12 (archivos en S3). Resuelto: campo "Archivo PDF" en el inline del módulo y en la página del recurso, solo para recursos de tipo PDF. Se valida el contenido (`%PDF-`, `pypdf`, sin contraseña, 20 MB como mucho) y, si falla, no se guarda nada. Key única `pdfs/<curso>/<modulo>/<uuid>-<nombre>.pdf`; al reemplazarlo, el anterior se conserva. `pdf_ref` queda oculto, con una columna de estado y "Ver PDF". Mientras está pendiente de subir a S3, el alumno descarga desde la copia local. Las keys escritas a mano y los `pending://` siguen funcionando.

## 12. Retirar el nombre anterior del curso ("Jefes a Punto")

- **Origen:** SPEC 05 (revisión del usuario al definir el curso de ejemplo).
- **Fecha:** 2026-12-17
- **Requisito confirmado por el usuario (2026-12-17):** el nombre "Jefes a Punto" va a desaparecer. El curso se llama "Suma Claridad".
- **Ya cubierto por la SPEC 05:** el comando `seed_jefes_a_punto` pasa a ser `seed_suma_claridad`.
- **Situación actual, lo que queda:**
  - **Visible para el alumno:** el asunto del correo de recuperación, "Restablecer clave — Jefes a Punto" (`templates/accounts/password_reset_subject.txt`), y el remitente por defecto `no-reply@jefesapunto.com` (`core/settings.py`, `.env.example` y cada `.env`).
  - **Visible en el admin:** la ayuda de `Resource.pdf_ref`, que pone de ejemplo `pdfs/jefes-a-punto/…` (`apps/catalog/models.py`). Cambiarla genera una migración.
  - **Interno:** el título del `README.md`, el nombre y el usuario de la base de datos (`jefesapunto` en `.env.example` y en cada `.env`) y los datos de los tests de `accounts`, `catalog`, `documents` y `enrollment`.
  - **Datos:** los cursos ya creados con el slug `jefes-a-punto` en cada base de datos.
- **Lo que se quiere:** que el nombre anterior no aparezca en la plataforma ni en el código. Las migraciones antiguas y las specs cerradas no se tocan: son historial.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Cuál es el dominio definitivo para el remitente de los correos?
  - ¿Se renombra la base de datos local? Con el volumen de Docker ya creado, cambiar `POSTGRES_DB` o `POSTGRES_USER` en `.env` no la renombra: hay que recrearla o migrarla a mano. (Recomendación: usar el nombre nuevo solo en producción, que se crea desde cero.)
  - Al cambiar el slug de un curso cambian sus URL (`/curso/<slug>/`). ¿Hace falta redirigir las anteriores? (Recomendación: no, si se hace antes del go-live.)
  - ¿Va junto con la maquetación de los correos (punto 3) o como un cambio pequeño aparte, antes?
- **Spec:** SPEC 13 (correos y marca). Resuelto: el nombre anterior ya no está en el asunto, el remitente por defecto (`Suma Claridad <no-reply@sumaclaridad.com>`), `.env.example`, el README, la ayuda de `pdf_ref` ni los tests. La base de datos local no se renombra: el nombre nuevo solo va en `.env.example`. Los cursos con el slug `jefes-a-punto` se cambian a mano desde el admin, sin redirecciones. El dominio definitivo ya está decidido (2026-12-22): fijarlo en `DEFAULT_FROM_EMAIL` y `SITE_URL` va en la SPEC 08 (punto 17).

## 13. PDF para pedir al cliente los datos del curso

- **Origen:** SPEC 05 (paso 2, curso de ejemplo) y petición del usuario.
- **Fecha:** 2026-12-17
- **Tipo:** documento para el cliente (no es desarrollo de la plataforma).
- **Requisito confirmado por el usuario (2026-12-17):** crear un archivo PDF para pedirle al cliente todos los datos necesarios en el seed. Debe incluir todo lo que hay que pedirle.
- **Situación actual:** `seed_suma_claridad` (`apps/catalog/management/commands/seed_suma_claridad.py`) crea el curso con textos `STUB` y con referencias `pending://` en el vídeo y los PDF. El contenido real no ha llegado.
- **Lo que se quiere:** un PDF en español, sin términos técnicos, que el cliente pueda seguir como lista. Cada dato lleva una explicación, un ejemplo, su límite y si es obligatorio.
- **Datos del seed (imprescindibles):**
  - **Curso:** título (hasta 255 caracteres), descripción e imagen. El comando aún no carga la imagen; hoy se sube desde el admin.
  - **Módulos:** cuántos son y en qué orden. De cada uno: título (hasta 255), introducción y resumen público de una frase para la Home (hasta 160). El comando aún no rellena el resumen.
  - **Recursos de cada módulo:**
    - un vídeo, con su título (máximo aproximado de 25 minutos, Full HD);
    - un texto de apoyo, con su título;
    - los PDF, cada uno con su título.
- **Otros datos que dependen del cliente (para pedirlos en el mismo envío):**
  - **Página de inicio:** revisar los textos actuales, los datos de portada y del curso, los pasos (máximo 4 por lista) y las preguntas frecuentes. Foto de portada, imagen de "Para quién es" con su descripción y foto de cierre.
  - **Textos legales:** privacidad, términos y consentimiento, para LATAM y España (SPEC 05b). Se cargan en Admin → Textos legales: cada texto, en secciones con título y cuerpo, y con su fecha de vigencia. El consentimiento debe explicar que la página de inicio publica el nombre, la inicial y el cargo de quien deja una opinión.
  - **Correos y contacto:** WhatsApp (punto 10). El dominio, el remitente y el correo del negocio no se piden: ya se tienen (2026-12-22).
- **Preguntas a resolver cuando se haga:**
  - ¿El PDF es solo para leer o tiene campos rellenables? (Recomendación: PDF como lista y un documento editable aparte para los textos largos.)
  - ¿Cómo entrega el cliente los vídeos, los PDF y las fotos: carpeta compartida u otro medio? ¿Con qué nombres de archivo?
  - ¿Qué formato y qué tamaño mínimo se piden para cada foto?
  - ¿Se piden también los textos en inglés? (Recomendación: no. El inglés está apagado.)
  - ¿Hay fecha límite de entrega y una persona de contacto?
  - ¿El contenido real se escribe en el seed o se carga desde el admin? El seed sobrescribe los textos del curso, de sus módulos y de sus recursos cada vez que se ejecuta. (Recomendación de la SPEC 01: cargarlo desde el admin.)
  - ¿El PDF se guarda en el repo o fuera de él?
- **Spec:** SPEC 16. Resuelto: los documentos están en `documentos/cliente/` y se generan con `generar.py`. Respuestas a las preguntas:
  - **Formato:** un PDF como lista y un Word con los mismos números para responder.
  - **Entrega:** carpeta compartida de Google Drive, con la estructura y los nombres de archivo que indica el PDF.
  - **Fotos:** JPG o PNG de hasta 10 MB, con un mínimo y una orientación distintos para cada una.
  - **Inglés:** no se pide.
  - **Fecha límite y contacto:** son parámetros opcionales del script. El enlace de la carpeta es el único necesario para enviar.
  - **Carga:** desde el admin, con `guia-de-carga.md`. El seed no cambia.
  - **Repositorio:** solo los modelos, sin datos personales. Los que se envían quedan en `envio/`, que git ignora.
  - **Textos de la página de inicio:** se piden desde cero.
  - **Textos legales:** solo se piden los datos. Los borradores los redactamos nosotros en la SPEC 16b.

## 14. Página de preguntas frecuentes

- **Origen:** SPEC 05 (paso 7, preguntas frecuentes de la Home) y decisión del usuario.
- **Fecha:** 2026-12-17
- **Requisito confirmado por el usuario (2026-12-17):** crear una página propia de preguntas frecuentes. Cada pregunta tiene dos casillas en el admin: "Activa" y "Mostrar en home".
- **Situación actual:** las dos casillas ya existen en `FaqItem` (`apps/pages/models.py`). La Home muestra solo las preguntas que tienen las dos. Una pregunta activa sin "Mostrar en home" todavía no se ve en ningún sitio, porque la página no existe.
- **Lo que se quiere (propuesta, por confirmar):** una página pública con todas las preguntas activas, tengan o no "Mostrar en home", en su orden y con el mismo acordeón de la Home.
- **Falta el diseño:** `maqueta_sumaclaridad/` no tiene pantalla de preguntas frecuentes, solo la sección de la Home.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Quién diseña la pantalla: se añade a la maqueta, o se deriva de la sección de la Home?
  - ¿Qué dirección tiene: `/preguntas-frecuentes/` o `/faqs/`?
  - ¿Los enlaces del menú lámina y del pie pasan de `/#faq` a la página nueva?
  - ¿La sección de la Home lleva un enlace "Ver todas las preguntas"?
  - ¿Las preguntas se agrupan por temas?
  - ¿Se siguen editando dentro de "Página de inicio" en el admin, o pasan a una pantalla propia?
- **Spec:** SPEC 11 (pasos 1 y 2). Resuelto: `/preguntas-frecuentes/` con todas las activas y el acordeón de la Home; el pie y el menú lámina enlazan a ella; "Ver todas las preguntas" en la Home solo si hay activas fuera de ella. Sin temas, y se siguen editando en "Página de inicio". Además, el acordeón se abre con suavidad y tiene altura fija (`static/js/faq.js`).

## 15. Volver a aceptar el consentimiento cuando cambia de versión

- **Origen:** SPEC 05b (decisiones y riesgos).
- **Fecha:** 2026-12-18
- **Situación actual:** al registrarse, cada usuario guarda el ámbito y la versión del consentimiento que aceptó (`User.consent_scope`, `User.consent_version`). Cuando el admin publica una versión nueva (cambia "vigente desde"), nadie vuelve a pedírselo a los usuarios registrados. Los usuarios anteriores a la SPEC 05b no tienen ámbito ni versión.
- **Lo que se quiere (por confirmar):** que un usuario con una versión anterior, o sin versión, acepte la vigente antes de seguir usando la plataforma.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Bloquea el acceso al curso hasta aceptar, o es solo un aviso?
  - ¿Se pide en cada versión nueva, o solo cuando el admin marca el cambio como relevante?
  - ¿Qué pasa si el usuario no acepta: se desactiva la cuenta, se le ofrece borrarla?
  - ¿Hace falta guardar el texto exacto de cada versión (instantáneas), o basta con la fecha?
- **Spec:** SPEC 10 (pasos 7 a 10). Resuelto: pantalla `/accounts/consentimiento/` y middleware que bloquea lo privado hasta aceptar cuando "vigente desde" es posterior a la versión del alumno; historial `ConsentimientoAceptado`; `correo_contacto` en cada texto legal para quien no esté de acuerdo. Sin instantáneas del texto: basta con el ámbito y la fecha.

## 16. Regla de la maqueta para la pestaña actual como enlace (`.tab[aria-current]`)

- **Origen:** SPEC 05b (paso 4, pestañas de la pantalla 11).
- **Fecha:** 2026-12-18
- **Situación actual:** en `maqueta_sumaclaridad/11-legal.html` las pestañas de documento y de ámbito son botones, y la actual se marca con `aria-pressed="true"`. En Django son enlaces, porque cada combinación tiene su URL, y la actual lleva `aria-current="page"` (`aria-pressed` no es válido en un enlace). `styles.css` solo marca `.tab[aria-pressed="true"]` y no se edita, así que `templates/pages/legal.html` pone a la pestaña actual un `style` en línea con los mismos colores (`background: var(--tinta); color: var(--blanco)`).
- **Lo que se quiere:** que la maqueta añada la regla `.tab[aria-current="page"]` con el mismo aspecto que `.tab[aria-pressed="true"]`. Al copiar el `styles.css` nuevo, se quita el `style` en línea de la plantilla.
- **Spec:** SPEC 15 (ajustes con la maqueta), por escribir. Salió de la SPEC 11 (decisión 6): la regla es de la maqueta, y el `style` en línea funciona mientras tanto.

## 17. Programar `avisar_caducidad` una vez al día

- **Origen:** SPEC 04 (aviso de caducidad a −15 días).
- **Fecha:** 2026-12-19
- **Situación actual:** el comando `avisar_caducidad` existe y es idempotente, pero nadie lo ejecuta. Si no se programa, los alumnos pierden el acceso sin aviso.
- **Lo que se quiere:** ejecutarlo de forma automática una vez al día en producción, y detectar cuándo termina con código de salida 1 (algún envío falló).
- **Además:**
  - fijar `SITE_URL` con el dominio real. Sin él, los enlaces del correo apuntan a `localhost`;
  - programar también `limpiar_intentos_acceso` una vez al día (SPEC 10: borra los intentos de login fallidos de más de 30 días);
  - fijar `AXES_IPWARE_PROXY_COUNT=1` detrás de Caddy y comprobarlo al desplegar (SPEC 10). Sin él, todos los alumnos comparten la IP del proxy en los límites de recuperación de contraseña y registro;
  - programar `reintentar_subidas_s3` cada 15 minutos (SPEC 12) y vigilar su código de salida: 1 si algún intento falló o hay alguna subida agotada;
  - montar `media/` en un volumen persistente (SPEC 12): guarda las copias locales de respaldo mientras S3 falla, y un redespliegue las borraría;
  - política del bucket con lectura pública solo para `public/*`, y "Block Public Access" ajustado para permitirla (SPEC 12). Comprobar al desplegar que una imagen se ve y que un PDF no;
  - fijar `AWS_S3_CUSTOM_DOMAIN` si las imágenes se sirven con CloudFront (SPEC 12);
  - que Caddy acepte peticiones de al menos 20 MB, para subir los PDF de módulo desde el admin (SPEC 12);
  - integrar el proveedor de correo (SPEC 13) con un motor propio que herede de `MotorCorreo` (`apps/notifications/motores.py`) o por SMTP con `MotorDjango`, siempre con un tiempo de espera máximo: la bienvenida se envía durante el registro;
  - configurar SPF y DKIM del dominio de los correos (SPEC 13);
  - fijar `DEFAULT_FROM_EMAIL` con el dominio definitivo, que ya está decidido (2026-12-22), y `CORREO_LUFEP_VALIDACION` (SPEC 13);
  - comprobar tras cada despliegue que llega el correo de verificación (SPEC 13);
  - enviar los cuatro correos a Gmail, Outlook y Apple Mail y revisar cómo se ven (SPEC 13);
  - programar `sincronizar_videos` cada 5 minutos (SPEC 14) y vigilar su código de salida: 1 si falló alguna llamada a Bunny. Sin él, no se borra nada en Bunny y los vídeos subidos no pasan a "listo" solos;
  - fijar `BUNNY_API_KEY` con la clave de una librería de Bunny propia de producción (SPEC 14);
  - añadir el dominio de producción a los dominios permitidos de esa librería y activar 1080p en su codificación antes de subir los vídeos (SPEC 14). Sin el dominio, los alumnos ven un error 403 en lugar del vídeo.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Dónde corre: cron del servidor, un servicio cron en Docker o el planificador del proveedor de hosting?
  - ¿A qué hora? (Recomendación: por la mañana, en hora de Bogotá.)
  - ¿Quién se entera si falla, y cómo?
- **Spec:** SPEC 08 (producción).

## 18. Protección contra fuerza bruta en el login y reCAPTCHA en el registro

- **Origen:** revisión del estado del proyecto antes de producción.
- **Fecha:** 2026-12-19
- **Situación actual:**
  - **Login** (`UserLoginView`, `apps/accounts/views.py`): no hay límite de intentos. Se pueden probar contraseñas sin fin contra cualquier correo.
  - **Registro** (`RegisterView`, `apps/accounts/views.py`): no hay reCAPTCHA ni otra protección contra bots. Se pueden crear cuentas falsas en masa.
  - **Recuperación de contraseña** (`UserPasswordResetView`): tampoco tiene límite, y cada petición envía un correo.
- **Lo que se quiere:**
  - bloquear o frenar los intentos de login fallidos repetidos, por usuario y por IP;
  - reCAPTCHA en el formulario de registro (va con la spec de integraciones externas, porque necesita una cuenta de Google).
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Librería (`django-axes`, `django-ratelimit`) o implementación propia con la caché de Django?
  - ¿Cuántos intentos fallidos y durante cuánto tiempo se bloquea? ¿Por usuario, por IP o por la combinación?
  - ¿Cómo se desbloquea: solo con el tiempo, desde el admin, o con la recuperación de contraseña?
  - ¿Qué ve el usuario bloqueado? El mensaje no debe revelar si el correo existe.
  - ¿El login del admin (`/admin/`) lleva la misma protección?
  - ¿reCAPTCHA v2 (casilla) o v3 (invisible, por puntuación)? ¿Cómo encaja visualmente en la maqueta?
  - ¿Se aplica también a la recuperación de contraseña y al futuro formulario de contacto (punto 10)?
  - En producción, detrás de Caddy, ¿de dónde se toma la IP real del cliente (`X-Forwarded-For`)?
  - ¿Qué caché se usa en producción para los contadores (hoy no hay `CACHES` configurado; la de memoria local no se comparte entre procesos de Gunicorn)?
- **Spec:** SPEC 10 (pasos 2 a 6). Resuelto: `django-axes` bloquea correo + IP tras 5 fallos durante 30 minutos, en el login y en el admin; límites de envío en recuperar contraseña y registro con `DatabaseCache`. El reCAPTCHA del registro queda **descartado** (decisión del usuario): lo sustituye el límite de 5 cuentas por hora por IP. El reCAPTCHA va en el formulario de contacto (punto 10).

## 19. Diseño de «Mis certificados» en la maqueta (pantalla 06)

- **Origen:** SPEC 09.
- **Fecha:** 2026-12-19
- **Situación actual:** la sección "Mis certificados" de Mi cuenta (`templates/accounts/profile.html`) no tiene diseño propio en la maqueta. Se armó con los componentes de la pantalla 06 (`card`, `card__head`, `card__title`, `btn`): una fila por certificado con el título del curso, "Emitido el {fecha}" y el botón "Descargar", o el texto del límite de 24 horas.
- **Lo que se quiere:** que la maqueta (`maqueta_sumaclaridad/06-perfil.html` y `css/styles.css`) dibuje la sección: la lista de certificados, el estado con el límite activo y el certificado de un curso eliminado. Después se copia `styles.css` y se ajusta la plantilla.
- **Spec:** SPEC 15 (ajustes con la maqueta), por escribir. Espera el diseño de la maqueta.

## 20. Regla de la maqueta para `module-index` con cualquier número de módulos

- **Origen:** SPEC 09.
- **Fecha:** 2026-12-19
- **Situación actual:** `styles.css` fija `.module-index__list { grid-template-columns: repeat(6, 1fr); }`. La pantalla 09 lo corrige con un `style` en línea, `repeat(N, 1fr)`, con N = módulos visibles (`templates/curso/module_detail.html`).
- **Lo que se quiere:** una regla de la maqueta que se adapte al número de módulos (por ejemplo, `grid-auto-flow: column; grid-auto-columns: 1fr`), y qué pasa con muchos módulos (¿se parte en dos filas, hay scroll horizontal?). Con la regla, se quita el `style` en línea.
- **Spec:** SPEC 15 (ajustes con la maqueta), por escribir. Espera el diseño de la maqueta.

## 21. Conflicto de slug al restaurar módulos y otros registros con borrado lógico

- **Origen:** SPEC 09.
- **Fecha:** 2026-12-19
- **Situación actual:** el slug del curso y el del módulo solo son únicos entre los registros activos. La SPEC 09 resolvió el caso del curso: `Course.restore()` lanza `OperacionNoPermitida(SLUG_EN_USO)` si otro curso activo usa su slug. Para el módulo, y para cualquier otro modelo con una unicidad parcial, no hay comprobación: restaurarlo puede chocar con la restricción de la base de datos y dar error 500 en el admin.
- **Lo que se quiere:** que la restauración compruebe cada unicidad parcial antes de restaurar, también la de los registros que vuelven en la misma cascada, y que el admin muestre el motivo como en el curso.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Una comprobación genérica en `core/soft_delete.py`, a partir de las `UniqueConstraint` con condición de cada modelo, o una por modelo?
  - Si un hijo de la cascada choca, ¿no se restaura nada o se restaura todo menos ese hijo?
- **Spec:** SPEC 14 (vídeo y restauración en el admin). Resuelto: comprobación genérica en `core/soft_delete.py`, a partir de las `UniqueConstraint` de cada modelo, para el registro y lo que vuelve con él en cascada. Si algo choca, no se restaura nada y el admin muestra el motivo. También se comprueba la regla de un solo vídeo publicado por módulo.

## 22. Subir el vídeo desde el admin y procesarlo en Bunny

- **Origen:** petición del usuario.
- **Fecha:** 2026-12-19
- **Requisito del usuario:** el vídeo de un recurso se sube desde el admin, y por detrás se hace todo el proceso de carga en Bunny Stream.
- **Situación actual:**
  - `Resource.video_ref` (`apps/catalog/models.py`) es un campo de texto. El vídeo se sube a mano en el panel de Bunny y se copia su identificador en el admin.
  - `apps/media_video/services.py` solo genera la URL firmada del reproductor (`BUNNY_LIBRARY_ID`, `BUNNY_TOKEN_SECURITY_KEY`). No hay cliente de la API de Bunny Stream.
  - No hay cola de tareas (Celer y, RQ o similar) en el proyecto.
- **Lo que haría falta:**
  1. **Crear el vídeo** en Bunny Stream con su API. Necesita la API key de la librería, que es distinta de la clave de firma que se usa hoy.
  2. **Subir el archivo** sin pasar por una petición normal de Django: un vídeo puede pesar cientos de MB y se cortaría por tiempo o por límite de tamaño (Django, Gunicorn y Caddy). Lo habitual es que el navegador suba directo a Bunny por TUS, con una firma generada en el servidor.
  3. **Seguir el estado** de la codificación en Bunny (subiendo, procesando, listo, error), con un webhook o consultando la API, y mostrarlo en el admin.
  4. **Rellenar `video_ref`** solo, con el identificador del vídeo en Bunny.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Subida directa desde el navegador con webhook, sin cola de tareas, o se añade una cola?
  - ¿Qué ve el alumno si el módulo está publicado y su vídeo aún se procesa o falló? ¿Se impide publicar un recurso de vídeo que no esté listo?
  - Al reemplazar el vídeo o eliminar el recurso (borrado lógico), ¿se borra el vídeo en Bunny o se conserva?
  - ¿Tamaño y formatos máximos?
  - ¿`video_ref` queda visible como solo lectura? ¿Qué pasa con los valores `pending://` y los identificadores ya escritos a mano?
  - ¿Comparte patrón de subida directa con los PDF y las imágenes de la SPEC 12? Respuesta de la SPEC 12: no. Los PDF (hasta 20 MB) y las imágenes (hasta 10 MB) se suben a través de Django, así que no hay un patrón de subida directa que compartir.
- **Spec:** SPEC 14 (vídeo y restauración en el admin). Resuelto: subida directa del navegador a Bunny por TUS desde la página del recurso, con una firma del servidor, sin webhook ni cola de tareas (MP4, MOV, MKV y WebM de hasta 5 GB). El estado se consulta desde el admin y con el comando `sincronizar_videos`. Se puede publicar un recurso con el vídeo sin terminar, y el alumno ve un aviso. Al reemplazarlo, el anterior sigue hasta que el nuevo está listo. Los reemplazados, los fallidos y los de recursos eliminados hace más de 30 días se borran en Bunny. `video_ref` queda oculto; los identificadores escritos a mano y los `pending://` siguen funcionando. Va aparte de la SPEC 12 porque Bunny tiene otra API, otras credenciales y otro flujo.

## 23. Diseño de la pantalla «Acepta el consentimiento vigente» en la maqueta

- **Origen:** SPEC 10.
- **Fecha:** 2026-12-20
- **Situación actual:** la pantalla `/accounts/consentimiento/` (`templates/accounts/consentimiento.html`) no tiene diseño propio en la maqueta. Se armó con los componentes de las pantallas 02 y 03 (`page-hero on-dark`, `auth`, `field`, `check`, `btn--primary`, `note--box`, `link-btn`): título, fecha de la versión, enlace al texto, casilla obligatoria, botón "Aceptar", "Cerrar sesión" y la frase del correo de contacto.
- **Lo que se quiere:** que la maqueta dibuje la pantalla, con el estado de error de la casilla y con y sin la frase del correo de contacto. Después se copia `styles.css` y se ajusta la plantilla.
- **Spec:** SPEC 15 (ajustes con la maqueta), por escribir. Espera el diseño de la maqueta.

## 24. Diseño de las pantallas de contacto, preguntas frecuentes y error en la maqueta, y acordeón suave y de altura fija

- **Origen:** SPEC 11.
- **Fecha:** 2026-12-21
- **Situación actual:** la maqueta no tiene estas pantallas. Se armaron con sus componentes, sin editar `styles.css`:
  - **Contacto** (`templates/contact/contacto.html`): cabecera `page-hero on-dark` y formulario `auth` de las pantallas 02 a 04, contador de caracteres de las opiniones, tarjeta `card` "¿Prefieres WhatsApp?" y el texto legal de reCAPTCHA bajo el botón.
  - **Gracias** (`templates/contact/contacto_enviado.html`): cabecera y botón "Volver al inicio". Un `<style>` propio de la página pega el pie abajo y centra el botón en vertical.
  - **Preguntas frecuentes** (`templates/pages/preguntas_frecuentes.html`): cabecera de la pantalla 11, el acordeón de la Home y "¿No encuentras tu respuesta?".
  - **Errores** 400, 403, 403 (CSRF), 404 y 500: estructura de la pantalla 05 (`denied finale on-dark`).
  - **Acordeón** de preguntas frecuentes (Home y página propia): `static/js/faq.js` anima la apertura y el cierre y fija la altura de la lista con estilos en línea, y sustituye el cierre de `data-single` de `app.js` por `data-faq-suave`.
  - Algunos márgenes van con `style` en línea.
- **Lo que se quiere:** que la maqueta dibuje estas pantallas (con los estados de error del formulario, con y sin WhatsApp, y sin preguntas) e incorpore el acordeón suave y de altura fija en `styles.css` y `app.js`. Después se copian los archivos, se ajustan las plantillas y se retiran `faq.js`, el `<style>` de la página de gracias y los `style` en línea.
- **Al copiar `app.js`:** revisar que el acordeón siga funcionando con `faq.js` mientras exista (depende del atributo `data-single`).
- **Spec:** SPEC 15 (ajustes con la maqueta), por escribir. Espera el diseño de la maqueta.

## 25. Mencionar reCAPTCHA y los mensajes de contacto en los textos de privacidad

- **Origen:** SPEC 11.
- **Fecha:** 2026-12-21
- **Tipo:** redacción de textos legales (no es desarrollo de la plataforma).
- **Situación actual:** el formulario de contacto usa reCAPTCHA v3 de Google, que recibe la IP y datos del navegador del visitante, y guarda los mensajes (nombre, correo, texto) en la base de datos, con copia al correo del negocio. Los textos de privacidad de LATAM y España no lo mencionan.
- **Lo que se quiere:** añadir a la política de privacidad (y, si procede, al consentimiento) de los dos ámbitos:
  - el uso de reCAPTCHA de Google en el formulario de contacto, con enlace a su política de privacidad y sus términos;
  - qué datos guarda cada mensaje, para qué y durante cuánto tiempo, y cómo pedir su eliminación.
- **Al publicar el cambio:** si afecta al consentimiento, cambiar su "vigente desde" hace que los alumnos lo vuelvan a aceptar (SPEC 10).
- **Spec:** SPEC 16b (borradores de los textos legales), por escribir. Los borradores los redactamos nosotros y los valida el abogado del cliente. Espera los datos de la sección 7 de la solicitud de contenido (SPEC 16).

## 26. Firma y logotipo en el certificado

- **Origen:** SPEC 16.
- **Fecha:** 2026-12-23
- **Situación actual:** el certificado no muestra firma ni logotipo. La solicitud de contenido pide al cliente el nombre y el cargo de quien firma, la imagen de la firma y el logotipo (sección 6, datos opcionales).
- **Lo que se quiere:** añadirlos al diseño del certificado cuando el cliente los entregue.
- **Spec:** sin asignar. Espera los archivos del cliente.

## 27. Relanzar `seed_suma_claridad` puede quitar un vídeo real o dejar dos publicados

- **Origen:** SPEC 14 (paso 2 y revisión final).
- **Fecha:** 2026-12-24
- **Situación actual:** el comando busca el vídeo de ejemplo de cada módulo por su orden (1) y lo crea o lo actualiza con `update_or_create`. Solo toca el curso `suma-claridad`. Hay dos casos, reproducidos en local sin guardar cambios:
  - **Quita el vídeo real:** si se subió un vídeo a la fila de ejemplo, relanzar el comando cambia su `video_ref` por `pending://…` y el alumno deja de verlo. El archivo sigue en Bunny. También sobrescribe los títulos y los demás campos de las filas de ejemplo.
  - **Deja dos vídeos publicados:** si el módulo tiene un vídeo publicado en otro orden y no hay ninguno en el orden 1, crea el de ejemplo ya publicado. Pasa igual si el de ejemplo se eliminó sin publicar. La SPEC 14 solo evita el caso de restaurar uno publicado.
- **Mientras tanto:** no relanzar el comando en un curso `suma-claridad` que ya tenga contenido real.
- **Lo que se quiere:** que el comando no cambie contenido que ya existe y no deje dos vídeos publicados en un módulo.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿El comando solo crea lo que falta (`get_or_create`), o se niega a tocar un curso con contenido real?
- **Spec:** sin asignar. Conviene resolverlo antes de lanzar el comando en producción (SPEC 08).

## 28. Estados del vídeo en el admin tras cancelar una subida o borrar un vídeo fallido

- **Origen:** SPEC 14 (paso 4).
- **Fecha:** 2026-12-24
- **Situación actual:** son detalles del panel del recurso y de la tabla del módulo. No afectan al alumno.
  - **Subida cancelada:** al cancelar se ve "Subida cancelada.", pero al recargar la página el estado vuelve a "Subiendo". Sigue así hasta que `sincronizar_videos` la da por abandonada, pasadas 48 horas.
  - **Vídeo fallido:** el motivo del error se sigue viendo después de que el comando borre el vídeo de Bunny. Es a propósito, porque el comando los borra pronto y el motivo se perdería, pero no desaparece hasta que se sube otro vídeo.
- **Lo que se quiere:** que una subida cancelada se vea como cancelada también al recargar.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Cancelar avisa al servidor para marcar el vídeo y borrarlo antes de Bunny, o basta con acortar las 48 horas?
  - ¿El motivo de un fallo debe poder descartarse, o se deja como está?
- **Spec:** sin asignar.
