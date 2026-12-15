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
