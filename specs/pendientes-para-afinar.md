# Pendientes para afinar

Ideas y mejoras detectadas que aún no tienen spec.
Cada punto indica de dónde salió. Cuando uno se convierta en spec, se marca con el número de la spec.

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
- **Spec:** sin asignar.

## 2. Páginas de error 404 y 500 personalizadas

- **Origen:** SPEC 02 (paso 7, `PdfDownloadView` responde 404 ante un `pdf_ref` inválido).
- **Fecha:** 2026-12-14
- **Situación actual:** con `DEBUG=False` Django muestra sus páginas genéricas de 404 y 500, sin el diseño de la plataforma.
- **Lo que se quiere:** plantillas `templates/404.html` y `templates/500.html` con el diseño del cliente y en español.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿También 403 (hoy `accounts/access_denied.html`) y 400 pasan al mismo estilo?
  - ¿Va junto con la aplicación de la maqueta (SPEC 06) o en una spec propia?
  - ¿La 500 debe ser HTML estático sin contexto (no puede depender de la base de datos)?
- **Spec:** sin asignar.

## 3. Maquetación de los correos

- **Origen:** SPEC 06 (maqueta base y cuenta).
- **Fecha:** 2026-12-14
- **Situación actual:** el único correo existente (`templates/accounts/password_reset_email.html` + `password_reset_subject.txt`) es texto plano sin diseño. El backend de correo es de consola.
- **Correos previstos por el plan:** recuperación de contraseña, bienvenida, copia del formulario de contacto, aviso de reseña recibida y aviso de caducidad a −15 días.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Diseña el cliente una maqueta de correo, o se deriva de `maqueta_sumaclaridad/` (colores, marca, tipografía con fuentes de respaldo)?
  - ¿HTML + versión de texto plano en cada correo?
  - ¿Plantilla base común (`templates/emails/base.html`) con cabecera y pie de marca?
  - ¿Estilos en línea a mano o con una herramienta (por ejemplo `premailer`)?
  - ¿Se prueba en clientes reales (Gmail, Outlook, Apple Mail) antes del go-live?
  - ¿Va junto con la integración de Resend/SES o en una spec propia?
- **Spec:** sin asignar.

## 4. Registro con la sesión iniciada

- **Origen:** SPEC 06 (paso 8, verificación visual).
- **Fecha:** 2026-12-14
- **Situación actual:** con la sesión iniciada, `/accounts/register/` sigue mostrando el formulario de registro (con la cabecera de usuario). En cambio, `/accounts/login/` ya redirige al perfil.
- **Lo que se quiere:** decidir qué ve un usuario autenticado que entra en el registro.
- **Preguntas a resolver cuando se haga la spec:**
  - ¿Redirige al perfil, igual que el login, o muestra un aviso "Ya tienes una cuenta" con enlace a Mi cuenta?
  - ¿Se aplica lo mismo a recuperar contraseña con la sesión iniciada?
  - ¿Va junto con la Home pública (SPEC 05) o en una spec propia?
- **Spec:** sin asignar.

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
- **Spec:** sin asignar.

## 6. Todas las imágenes de la web, administrables y en S3

- **Origen:** SPEC 06b (campo `Course.image`) y decisión del usuario.
- **Fecha:** 2026-12-15
- **Requisito confirmado por el usuario (2026-12-15):** todas las imágenes de la web deben ser administrables. Se cargan desde el admin y se guardan en S3. Ninguna imagen de contenido va fija en `static/` ni en las plantillas.
- **Situación actual tras SPEC 06b:**
  - La única imagen administrable es `Course.image` (tarjeta de 07 y portada de 12). Se guarda en `media/public/courses/` y Django solo la sirve con `DEBUG=True` (`core/media.py`). En producción no se vería.
  - En `static/` y `templates/` no hay archivos de imagen fijos (revisado el 2026-12-15). La única etiqueta `<img>` es la de `Course.image` en `templates/curso/home.html`; en la portada de 12 la misma imagen va como fondo de `finale__media`. Los `url()` de `static/css/styles.css` son SVG decorativos incrustados en el CSS (cenefas e iconos), no imágenes de contenido.
  - Las pantallas que aún no existen (01 Home, About, legales) usan marcadores "Fotografía pendiente del cliente" en la maqueta.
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
- **Spec:** sin asignar.
