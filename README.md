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
- Opinión del alumno (requiere sesión): http://localhost:8000/accounts/opinion/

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
- `static/js/app.js`: menú lateral, validación de formularios, carrusel, mostrar contraseña, avisos cerrables, contador de caracteres y póster del vídeo (carga el iframe de Bunny al pulsar play). Sin dependencias.
- Piezas comunes: `templates/base.html`, `templates/partials/header.html` (`dark=True` para la cabecera oscura), `partials/footer.html` (`from="papel|exhibicion|granite"`: color de la sección anterior para la cenefa), `partials/form_field.html` y `partials/error_summary.html`.
- Los formularios usan `MaquetaFormMixin` (`apps/accounts/forms.py`) para aplicar las clases de la maqueta.
- `styles.css` es el único CSS de diseño (el `app.css` provisional se retiró en la SPEC 06b). Donde la maqueta no tiene regla para un caso real (imagen real dentro de un marcador, iframe del vídeo), las plantillas usan un `style` en línea mínimo.
- Pantallas del curso: 07 Mis cursos (`templates/curso/home.html`), 08 Módulos (`modules_list.html`, incluye la 12 "Curso completado" cuando todos los módulos están aprobados) y 09 Detalle de módulo (`module_detail.html`). El vídeo muestra el póster de la maqueta y carga el reproductor de Bunny al pulsar play.

## Imágenes del curso (modo local)
`Course.image` se sube desde el admin y se guarda en `media/public/courses/` (`MEDIA_URL='/media/'`).
- Las imágenes públicas **solo se sirven con `DEBUG=True`** (`core/media.py`). Con `DEBUG=False` responden 404: en producción irán a S3 (`specs/pendientes-para-afinar.md`, punto 6).
- `media/private/` nunca tiene URL: sus PDFs solo se entregan a través de las vistas que comprueban la matrícula.
- Sin imagen, las pantallas 07 y 12 muestran los marcadores de la maqueta.

## Opiniones
Los alumnos escriben su opinión sobre el curso (20 a 600 caracteres) en `/accounts/opinion/`. No se publica nada hasta que el equipo la aprueba.
- **Moderación:** Admin → Opiniones, con las acciones "Aprobar" y "Rechazar". El texto no se puede editar. Se guarda quién la revisó y cuándo.
- **Una pendiente como máximo por usuario.** Cuando el equipo la revisa, el alumno puede enviar otra. Las anteriores se conservan.
- **Quién puede opinar:** Admin → Configuración de opiniones. El cambio se aplica al momento, sin reiniciar. Niveles:
  - Cualquier usuario registrado.
  - Matrícula activada, vigente o caducada (**por defecto**).
  - Solo matrícula vigente.
  - Curso terminado, con certificado emitido.
- **Para la Home (SPEC 05):** `Review.objects.para_home()` devuelve la última opinión aprobada de cada usuario activo, de la revisión más reciente a la más antigua. La Home aún no existe, así que las opiniones aprobadas todavía no se ven en ninguna página pública.

Las reglas están en `apps/reviews/services.py`.

## Tests
docker compose exec web python manage.py test



## Pendientes mios
- revisar las variables de entorno y contrastar con IA