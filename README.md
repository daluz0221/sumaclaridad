# Jefes a Punto — Suma Claridad

## Requisitos
- Docker Desktop
- Git

## Arranque local
cp .env.example .env
docker compose up --build

# En otra terminal, crear superusuario:
docker compose exec web python manage.py createsuperuser

## URLs
- App: http://localhost:8000 — redirige según la sesión:
  - sin sesión → login
  - staff o matrícula vigente → `/curso/`
  - con sesión sin matrícula vigente → `/accounts/profile/`
- Admin: http://localhost:8000/admin
- Registro: http://localhost:8000/accounts/register/
- Curso (requiere matrícula activa): http://localhost:8000/curso/

## Idioma
La interfaz y el contenido se muestran solo en español.
La base del inglés está lista (campos `*_en`, `User.prefer_language`), pero apagada:
- `ENGLISH_ENABLED=False` (por defecto): todo en español, también el certificado.
- `ENGLISH_ENABLED=True`: el contenido respeta el idioma preferido del alumno (editable solo desde el admin).

El idioma se decide en un único punto: `apps/catalog/i18n.py` → `get_content_language(user)`.

## PDFs y certificados sin S3 (modo local)
Si `AWS_S3_BUCKET` está vacío, los PDFs privados se guardan en `media/private/` (ignorado por git):
- Certificados: `media/private/certificates/<id_matricula>/<codigo>.pdf`.
- PDFs de módulo: copiar el PDF base a `media/private/<pdf_ref>` (mismo valor que `Resource.pdf_ref`).
- La descarga pasa por la vista, que comprueba la matrícula. El PDF con marca de agua no se guarda.

El modo local **solo funciona con `DEBUG=True`**.
Con `DEBUG=False` y sin `AWS_S3_BUCKET`, Django no arranca (`ImproperlyConfigured`).

## Diseño visual: la maqueta es la fuente de la verdad
El diseño de la plataforma sale de `maqueta_sumaclaridad/` (HTML, CSS y JS estáticos). Ante cualquier duda visual, manda la maqueta.
- `static/css/styles.css` es una **copia byte a byte** de `maqueta_sumaclaridad/css/styles.css`. No se edita en Django: si cambia la maqueta, se vuelve a copiar.
- Fuentes locales (sin Google Fonts): Bodoni Moda y Poppins en `static/fonts/` (woff2, subconjuntos latin y latin-ext, con sus licencias OFL). Se declaran en `static/css/fonts.css`.
- `static/js/app.js`: menú lateral, validación de formularios, carrusel, mostrar contraseña y avisos cerrables. Sin dependencias.
- Piezas comunes: `templates/base.html`, `templates/partials/header.html` (`dark=True` para la cabecera oscura), `partials/footer.html` (`from="papel|exhibicion"`), `partials/form_field.html` y `partials/error_summary.html`.
- Los formularios usan `MaquetaFormMixin` (`apps/accounts/forms.py`) para aplicar las clases de la maqueta.
- Las pantallas del curso (07, 08, 09 y 12) todavía cargan `static/css/app.css`; pasarán a la maqueta en la SPEC 06b.

## Tests
docker compose exec web python manage.py test



## Pendientes mios
- revisar las variables de entorno y contrastar con IA