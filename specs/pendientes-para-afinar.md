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
- **Preguntas a resolver cuando se haga la spec:**
  - Si un módulo se publica después de emitido el certificado, ¿el certificado sigue siendo válido? (Recomendación: sí; el certificado no se revoca.)
  - Si se despublica un módulo y con eso un alumno pasa a tener todos los publicados aprobados, ¿se emite el certificado automáticamente (señal al guardar `Module`) o en la siguiente aprobación?
  - ¿Hace falta un comando de management para revisar las matrículas existentes y emitir los certificados que ya correspondan?
  - ¿Un curso sin módulos publicados sigue sin permitir certificado? (Hoy, con 0 módulos, devuelve `False`.)
  - ¿Va como spec propia o junto con otra del curso?
- **Spec:** sin asignar.
