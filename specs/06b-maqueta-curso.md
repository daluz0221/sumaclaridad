# SPEC 06b — Maqueta: pantallas del curso

> **Estado:** Implementado
> **Depende de:** SPEC 01, SPEC 02, SPEC 06
> **Fecha:** 2026-12-15
> **Objetivo:** Aplicar la maqueta a las pantallas del curso (07 Mis cursos, 08 Módulos, 09 Detalle de módulo y 12 Curso completado) y retirar `static/css/app.css`.

---

## 1. Por qué existe esta spec

La SPEC 06 dejó la base visual y las pantallas de cuenta con el diseño de la maqueta.
Las tres plantillas de `templates/curso/` heredan esa base, pero siguen cargando el `app.css` provisional.
La plataforma mezcla hoy dos estilos.
Esta spec cierra la integración de la maqueta en la parte privada del curso.

La 12 (Curso completado) no es una página propia en la maqueta: es el estado "todos completados" de la 08 (`08-modulos.html?estado=todos`).
Aquí se trata igual.

La maqueta genera con JS la lista de módulos, el progreso, la hoja de módulos y el paginador.
En Django se renderizan en el servidor con datos reales, como ya se hizo con la cabecera y el pie en la SPEC 06.

Versión de la maqueta usada como referencia: la misma de la SPEC 06 (commit `dea1c8d` de `maqueta_sumaclaridad/`).

---

## 2. Alcance

**Dentro:**

- Campo `Course.image` opcional, guardado en local en `media/public/courses/` y servido solo con `DEBUG=True`.
- Regla "un solo vídeo publicado por módulo", validada en el admin (formulario individual e inline).
- Pantallas:
  - 07 Mis cursos: tarjeta `course-card` por curso y estado vacío;
  - 08 Módulos: `course-hero`, progreso, `module-list` con insignias y bloque `cert-locked`;
  - 12 Curso completado: sección `finale` con el `ticket` del certificado dentro de la 08;
  - 09 Detalle de módulo: `mod-head`, introducción, vídeo, texto de apoyo, PDF, paginador y hoja de módulos.
- Vídeo con póster y botón de play de la maqueta: al pulsar, el JS sustituye el póster por el iframe firmado de Bunny.
- Estado del módulo para el alumno: "Completado" si está aprobado; "Pendiente" si está pendiente o rechazado.
- Vista de staff: insignia "No publicado" en 08 y 09 y nota "Vista de staff" en 09.
- Contadores dinámicos ("3 de 6 módulos completados", "Ver todos los módulos").
- El certificado no disponible redirige a la 08 con un aviso, en vez de dar 403.
- Borrar `static/css/app.css`.
- README y comprobación de `specs/pendientes-para-afinar.md` (punto 6: imágenes administrables y en S3).
- Verificación visual con Claude in Chrome a 390, 768 y 1280 px.

**Fuera (para specs futuras):**

- Subir `Course.image` (y cualquier imagen de la web) a S3, servirla en producción y verificar que todas las imágenes son administrables (`specs/pendientes-para-afinar.md`, punto 6).
- Imágenes distintas para la tarjeta y la portada final (hoy una sola, `Course.image`).
- Insignia propia para "Rechazado".
- Reproductor propio con progreso, tiempo o controles (lo simulado de la maqueta).
- 10 Opinión y "Tu opinión" (SPEC 03).
- 01 Home pública, incluida la variante `home` de `module-list` (SPEC 05).
- 11 Legales, FAQ y ámbito legal (SPEC 05).
- Corregir la regla del certificado para que solo cuente los módulos publicados (`specs/pendientes-para-afinar.md`, punto 5).
- Páginas 404/500 personalizadas (`specs/pendientes-para-afinar.md`, punto 2).
- Barra del curso (`course-bar` + `module-index`) de la 09 y aviso de curso completado de la 08: están fuera de `<main>` en la maqueta y se detectaron en el paso 9 (`specs/pendientes-para-afinar.md`, puntos 7 y 8).
- Lo simulado de la maqueta: barra "Estado de maqueta", presets, `data-completed`, chip "Maqueta · embed…", `pending-tag` y `skeleton`.

---

## 3. Modelo de datos

Único cambio de esquema:

```python
# apps/catalog/models.py
class Course(...):
    image = models.ImageField(
        upload_to='public/courses/',
        blank=True,
        help_text='Imagen de la tarjeta del curso y de la portada de curso completado.',
    )
# Migración: apps/catalog/migrations/0005_course_image.py (sin pérdida de datos)
```

Ajustes nuevos (`core/settings.py`):

```python
MEDIA_URL = '/media/'
# MEDIA_ROOT ya existe (BASE_DIR / 'media').
# core/urls.py sirve MEDIA_URL solo con DEBUG=True, y solo bajo media/public/.
# media/private/ nunca se sirve por URL.
```

Regla de validación (`apps/catalog/models.py` → `Resource.clean()` y `apps/catalog/admin.py` → formset de `ResourceInline`):

```python
# Un módulo puede tener varios Resource(tipo='video'), pero solo uno con is_published=True.
# Error al publicar un segundo vídeo en el mismo módulo:
"Este módulo ya tiene un vídeo publicado («{titulo}»). Desactívalo primero si quieres publicar este."
```

Contexto nuevo de las vistas (`apps/enrollment/views.py`):

```python
# CursoHomeView → cada elemento de 'courses'
{'course', 'titulo', 'descripcion', 'image_url', 'module_count', 'enrollment'}

# CourseModuleListView
{
    'module_items': [{'module', 'titulo', 'num': '03', 'completado': bool, 'no_publicado': bool}],
    'completed_count': 3,
    'module_count': 6,          # módulos visibles para el usuario
    'missing_count': 3,
    'certificate_ready': bool,  # sin cambios
    'course_image_url': str | None,
}

# ModuleDetailView
{
    'num': '03',
    'completado': bool,
    'no_publicado': bool,
    'video_item': {'titulo', 'embed_url'} | None,   # el vídeo publicado; staff sin vídeo publicado → el primero por order
    'texto_items': [...],                             # sin cambios
    'pdf_items': [...],                               # sin cambios
    'prev_item': {'module', 'titulo', 'num'} | None,
    'next_item': {'module', 'titulo', 'num'} | None,
    'sheet_items': [{'module', 'titulo', 'num', 'completado', 'actual': bool}],
}
```

Convenciones:

- Número de módulo con dos cifras a partir de `Module.order` (`3` → `03`).
- "Completado" = `ModuleCompletion.estado == 'aprobado'`. `pendiente` y `rechazado` se muestran como "Pendiente".
- El staff sin matrícula ve todos los módulos como "Pendiente".
- Fechas con el formato de la SPEC 06: `|date:"j M Y"|lower` → `2 abr 2027`.
- Clases CSS y estructura HTML de la maqueta. Donde la maqueta no tiene regla para un caso real (imagen dentro de `.ph`, iframe dentro de `video__frame`), se usa un `style` en línea mínimo. `static/css/styles.css` no se toca.

---

## 4. Plan de implementación

Cada paso deja la app funcional y los tests en verde.

1. **Imagen del curso.**
   - Añadir `Course.image` y crear la migración `0005_course_image.py`.
   - `MEDIA_URL = '/media/'` en `core/settings.py`.
   - En `core/urls.py`, servir solo `media/public/` con `DEBUG=True`.
   - Añadir `image` a `CourseAdmin`.
   - Tests nuevos:
     - una imagen subida se guarda bajo `public/courses/`;
     - con `DEBUG=True`, `/media/public/...` responde 200;
     - `/media/private/...` responde 404.
2. **Un solo vídeo publicado por módulo.**
   - `Resource.clean()` rechaza publicar un vídeo si el módulo ya tiene otro publicado (excluyendo el propio recurso).
   - `ResourceInline` usa un formset cuyo `clean()` aplica la misma regla entre las filas del formulario, incluidas las nuevas que aún no están guardadas.
   - Mensaje: "Este módulo ya tiene un vídeo publicado («{titulo}»). Desactívalo primero si quieres publicar este."
   - Tests nuevos:
     - un segundo vídeo no publicado se guarda;
     - publicar un segundo vídeo da el error con el título del actual;
     - dos vídeos publicados nuevos en el mismo inline dan error;
     - desactivar el actual y publicar el otro funciona.
3. **Contexto de las vistas.**
   - Añadir a `CursoHomeView`, `CourseModuleListView` y `ModuleDetailView` las claves de la sección 3.
   - Las plantillas actuales no cambian todavía.
   - Tests nuevos:
     - un módulo `aprobado` da `completado=True`, y uno `rechazado`, `False`;
     - `completed_count`, `module_count` y `missing_count` correctos;
     - `prev_item` es `None` en el primer módulo y `next_item` es `None` en el último;
     - `video_item` es el vídeo publicado aunque haya otro no publicado con menor `order`;
     - el staff ve `no_publicado=True` en un módulo sin publicar.
4. **07 Mis cursos.**
   - `templates/curso/home.html` según la pantalla 07:
     - `page-hero` oscuro con "Mis cursos", `tear` hacia papel;
     - una `course-card` por curso: imagen o marcador `.ph` "Imagen pendiente del cliente", eyebrow "{N} módulos · Vídeo, texto y PDF", título, descripción, `access-line` con `badge--vigente` y "Acceso hasta el {fecha}", botón "Ver módulos";
     - estado vacío `empty` "Sin cursos" con botón "Ir a mi cuenta" (`/accounts/profile/#matricula`).
   - El staff sin matrícula no ve la línea de acceso.
   - Quitar `app.css` de esta plantilla.
   - Tests nuevos: aparece `course-card` con "Ver módulos"; sin cursos aparece "Sin cursos"; con imagen aparece su URL; sin imagen aparece "Imagen pendiente del cliente".
5. **08 Módulos y 12 Curso completado.**
   - `templates/curso/modules_list.html` según la pantalla 08:
     - `band--dark` con `crumbs` "Mis cursos › {curso}", `course-hero` con el título (última palabra en `w600`), descripción, `access-line` y `progress` "{n} de {total} módulos completados" con `role="progressbar"`;
     - `module-list` con un `module-row` por módulo: número, título, "Módulo {NN}", texto fijo "Introducción, vídeo, texto de apoyo y PDF.", insignia y `circle-arrow`;
     - nota "El estado «Completado» lo marca el equipo del curso.";
     - si falta algún módulo: `cert-locked` con "Falta 1 módulo…" / "Faltan {n} módulos por aprobación del equipo." y el botón deshabilitado;
     - si `certificate_ready`: sección `finale finale--granite` con "{curso} · {total} de {total}", "Curso completado", `ticket` con `user.name` y el curso, y el botón "Descargar certificado" hacia `curso:certificate_download`. `finale__media` usa `Course.image` como fondo si existe; si no, el degradado de la maqueta y la etiqueta "Fotografía pendiente del cliente".
   - Insignias: `badge--completado`, `badge--pendiente` y, solo para staff, `badge--no-publicado`.
   - `CertificateDownloadView`: si el certificado no está disponible, redirige a `curso:module_list` con el mensaje de aviso "El certificado aún no está disponible." en vez de 403.
   - Quitar `app.css` de esta plantilla.
   - Tests nuevos:
     - con 3 de 6 aprobados aparecen "3 de 6 módulos completados" y "Faltan 3 módulos";
     - un rechazado muestra "Pendiente";
     - con todos aprobados aparecen "Curso completado", el nombre del alumno y el enlace de descarga, y no aparece `cert-locked`;
     - el certificado no disponible redirige (302) a la 08 y el aviso aparece;
     - el staff ve "No publicado" y el alumno no.
6. **09 Detalle de módulo: estructura y contenido.**
   - `templates/curso/module_detail.html` según la pantalla 09:
     - `sysmsg--success` "El equipo marcó este módulo como completado." si está aprobado;
     - `mod-head` con número, título, insignia, nota para el alumno ("El equipo del curso marca el módulo como completado; no tienes que hacer nada aquí.") o nota de staff;
     - sección "Introducción" con `lead`;
     - sección "Texto de apoyo": un solo `div.prose` con los textos en orden; cada uno con su título en `<h3>` y su cuerpo con `|linebreaks`;
     - sección "Documentos PDF": `pdf-list` con un `pdf-row` por PDF, botón "Descargar" con `aria-label` y la `note` de la marca de agua; un PDF sin configurar muestra la fila sin botón y "Aún no disponible";
     - estados vacíos `mod-empty`: "Este módulo todavía no tiene vídeo." y "Este módulo todavía no tiene documentos PDF.".
     - La sección "Vídeo" muestra de momento el iframe dentro de `video__frame` (el póster llega en el paso 7).
   - Paginador `pager` con anterior y siguiente ("{NN} · {título}"), ocultos en los extremos.
   - Hoja `sheet sheet--modules` (id `modules-sheet`) renderizada en el servidor, con `status-dot` por módulo, el actual marcado con `aria-current="page"` y "Estás aquí". El botón "Ver todos los módulos" la abre con el JS de la SPEC 06.
   - `<title>` "{NN} · {título} · Suma Claridad".
   - Quitar `app.css` de esta plantilla.
   - Tests nuevos:
     - aprobado muestra el `sysmsg` y "Completado";
     - pendiente muestra "Pendiente" y la nota del alumno;
     - dos textos aparecen como dos `<h3>` dentro de un solo `prose`;
     - el primer módulo no tiene enlace "Anterior";
     - la hoja contiene todos los módulos y marca el actual con `aria-current`.
7. **09 Vídeo con póster y play.**
   - `figure.video` con `video__frame`, `video__poster` y el botón `video__play` (`data-video-play`, `aria-label="Reproducir vídeo"`). El `embed_url` va en `data-embed-src`.
   - `figcaption` con "{título} · Vídeo del módulo" y "Solo reproducción en línea".
   - En `static/js/app.js`: al pulsar el botón, se crea el iframe (`allow="autoplay; encrypted-media; picture-in-picture; fullscreen"`, `allowfullscreen`, `title`), se quita el póster y el foco pasa al iframe.
   - `<noscript>` con el iframe directo, para que el vídeo funcione sin JS.
   - Sin `video_ref` válido (vacío o `pending://`), se muestra `mod-empty` en lugar del vídeo.
   - Tests nuevos: aparecen `data-video-play` y `data-embed-src` con la URL firmada; el iframe solo aparece dentro de `<noscript>`; un vídeo `pending://` muestra "Este módulo todavía no tiene vídeo.".
8. **Retirar `app.css`, README y pendientes.**
   - Borrar `static/css/app.css`.
   - Test nuevo: ninguna página de `/curso/` ni de `/accounts/` contiene `app.css`.
   - README: quitar la línea "Las pantallas del curso… todavía cargan `static/css/app.css`". Añadir `Course.image`, `MEDIA_URL` y que las imágenes públicas solo se sirven con `DEBUG=True`.
   - Comprobar que `specs/pendientes-para-afinar.md` tiene el punto 6, "Todas las imágenes de la web, administrables y en S3". Se anotó durante el paso 1, a petición del usuario (2026-12-15). Si `Course.image` o `MEDIA_URL` cambian durante la implementación, actualizar su "Situación actual".
9. **Verificación visual.**
   - Con Claude in Chrome, capturar 07, 08 (con algunos módulos completados), 08 con todos completados (12) y 09 (pendiente, completado y sin recursos), y su equivalente en la maqueta, a 390, 768 y 1280 px.
   - Comprobar a mano: el botón de play carga el vídeo; "Ver todos los módulos" abre la hoja, Escape la cierra y el foco vuelve al botón.
   - Corregir en las plantillas las diferencias de estructura o clases. `static/css/styles.css` no se toca.

---

## 5. Criterios de aceptación

- [x] `docker compose exec web python manage.py test` pasa sin fallos.
- [x] `makemigrations --check` no detecta cambios pendientes y existe `apps/catalog/migrations/0005_course_image.py`.
- [x] `static/css/app.css` no existe y ninguna página renderizada lo referencia.
- [x] `static/css/styles.css` sigue siendo idéntico byte a byte a `maqueta_sumaclaridad/css/styles.css`.
- [x] Con `DEBUG=True`, una imagen subida en `Course.image` se ve en la tarjeta de 07 y como fondo en la portada de 12.
- [x] Sin imagen, 07 muestra "Imagen pendiente del cliente" y 12 muestra "Fotografía pendiente del cliente".
- [x] `/media/private/...` responde 404.
- [x] En el admin, publicar un segundo vídeo en un módulo muestra "Este módulo ya tiene un vídeo publicado («…»). Desactívalo primero si quieres publicar este." y no guarda. Lo mismo desde el inline del módulo.
- [x] Un segundo vídeo sin publicar se guarda sin error.
- [x] 07 muestra una `course-card` por curso vigente con "Ver módulos". Sin cursos muestra "Sin cursos" y "Ir a mi cuenta".
- [x] 08 muestra "{n} de {total} módulos completados" con los números reales y una fila por módulo con su insignia.
- [x] Un módulo rechazado aparece como "Pendiente" en 08 y 09.
- [x] Con módulos sin aprobar, 08 muestra `cert-locked` con el botón deshabilitado y "Faltan {n} módulos por aprobación del equipo." ("Falta 1 módulo…" si queda uno).
- [x] Con todos los módulos aprobados, 08 muestra "Curso completado", el nombre del alumno y "Descargar certificado", que descarga el PDF.
- [x] `/curso/<curso>/certificado/` sin certificado disponible redirige a la 08 con "El certificado aún no está disponible.".
- [x] 09 aprobado muestra el aviso "El equipo marcó este módulo como completado." y la insignia "Completado".
- [x] En 09, el vídeo muestra póster y play; al pulsar play se carga el reproductor de Bunny en el mismo lugar.
- [x] Con JS desactivado, el vídeo de 09 se puede reproducir. Comprobado solo con test automático (el iframe va dentro de `<noscript>`); la comprobación en navegador queda en `specs/pendientes-para-afinar.md`, punto 9.
- [x] En 09, varios textos aparecen en un solo bloque "Texto de apoyo", cada uno con su título como subtítulo.
- [x] En 09, el paginador no muestra "Anterior" en el primer módulo ni "Siguiente" en el último.
- [x] A 390 px, "Ver todos los módulos" abre la hoja con el módulo actual marcado; Escape la cierra y el foco vuelve al botón.
- [x] El staff ve "No publicado" en los módulos sin publicar (08 y 09) y la nota "Vista de staff" en 09. El alumno nunca los ve.
- [x] Ningún texto de 07, 08 o 09 dice "seis" ni "6" fijos: los contadores salen de los datos.
- [x] Las capturas de Django y de la maqueta de 07, 08, 12 y 09 a 390, 768 y 1280 px no tienen diferencias de estructura (mismo orden de bloques, mismos componentes). Solo varían los textos de ejemplo y lo simulado. Excepto la barra del curso de la 09 y el aviso de curso completado de la 08 (pendientes, puntos 7 y 8).
- [x] `specs/pendientes-para-afinar.md` tiene el punto 6, "Todas las imágenes de la web, administrables y en S3", y su "Situación actual" coincide con lo implementado.
- [x] El README ya no dice que las pantallas del curso cargan `app.css`.

---

## 6. Decisiones

- **Sí:** 12 como estado de la 08 (sección `finale`), igual que en la maqueta. No hay URL nueva.
- **Sí:** lista de módulos, progreso, paginador y hoja renderizados en el servidor. En la maqueta los genera JS con datos simulados.
- **Sí:** vídeo con póster y play que carga el iframe de Bunny al pulsar. Respeta el diseño de la maqueta.
- **No:** iframe visible desde el principio. Es más simple, pero pierde el póster de la maqueta.
- **No:** reproductor propio con controles, tiempo y anillo de progreso. Bunny ya trae sus controles; lo de la maqueta es simulado.
- **Sí:** `<noscript>` con el iframe. El vídeo sigue funcionando sin JS.
- **Sí:** un solo vídeo *publicado* por módulo, pero se permiten varios guardados. El cliente puede preparar un vídeo nuevo y cambiarlo cuando quiera.
- **Sí:** para cambiar de vídeo, primero se desactiva el actual. El admin lo explica en el error.
- **No:** `UniqueConstraint` en la base de datos. La regla vive en la validación del admin: no necesita migración ni falla con datos existentes.
- **Sí:** el formset del inline también valida. `Resource.clean()` no ve las filas nuevas sin guardar del mismo formulario.
- **Sí:** varios textos en un solo `prose`, cada uno con su título como `<h3>`. Sigue el "Subtítulo de ejemplo" de la maqueta.
- **Sí:** `|linebreaks` (párrafos `<p>`) en lugar de `|linebreaksbr`. Los textos son varios párrafos.
- **Sí:** "Rechazado" se muestra como "Pendiente". Para el alumno significa "aún no aprobado", y no hace falta CSS nuevo.
- **Sí:** `Course.image` en esta spec, con marcadores de la maqueta si está vacía.
- **Sí:** un solo campo de imagen para la tarjeta y la portada final.
- **No:** dos campos (`image` y `finale_image`). Se añadirán si el cliente entrega fotos distintas.
- **Sí:** imágenes en `media/public/courses/`, servidas solo con `DEBUG=True`. Mismo criterio que el modo local de los PDF (SPEC 02). S3 queda en pendientes (punto 6).
- **Sí:** solo `media/public/` se sirve por URL. `media/private/` sigue pasando por las vistas que comprueban la matrícula.
- **Sí:** `style` en línea mínimo para la imagen en `.ph`, en `finale__media` y para el iframe en `video__frame`. `styles.css` no se edita en Django.
- **Sí:** vista de staff con "No publicado" en 08 y 09. El staff ya ve lo no publicado; ahora lo distingue.
- **Sí:** el staff sin vídeo publicado ve el primero por `order`. Así puede revisar un vídeo antes de publicarlo.
- **Sí:** contadores con cifras ("3 de 6", "Ver todos los módulos"). Funcionan con cualquier número de módulos.
- **No:** números en palabras ("seis"). Añade un filtro y casos raros sin aportar nada.
- **Sí:** el certificado no disponible redirige a la 08 con un aviso. Resuelve el riesgo de la SPEC 06 (403 neutro para el certificado).
- **Sí:** borrar `static/css/app.css`. `styles.css` queda como único CSS de diseño.
- **Sí:** texto fijo "Introducción, vídeo, texto de apoyo y PDF." en cada fila de la 08, como en la maqueta. `Module` no tiene un resumen propio.
- **Sí:** verificación visual con Claude in Chrome a 390, 768 y 1280 px, además de los tests.
- **No:** añadir en esta spec la barra del curso de la 09 ni el aviso de curso completado de la 08. Se detectaron en la verificación visual (paso 9), porque en la maqueta están fuera de `<main>`. Decisión del usuario (2026-12-15): anotarlos en pendientes (puntos 7 y 8). El criterio de las capturas se da por cumplido sin esos dos elementos.

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| La URL firmada de Bunny caduca (`BUNNY_EMBED_TOKEN_TTL`, 3600 s) si el alumno deja la página abierta antes de pulsar play | Bunny muestra un error de token y recargar la página genera otra firma. Si ocurre a menudo, se anota en pendientes una firma bajo demanda |
| El progreso cuenta los módulos visibles, pero `all_modules_approved()` cuenta todos los del curso (también los no publicados). Un módulo sin publicar puede bloquear el certificado aunque el alumno vea "6 de 6" | Esta spec no cambia la regla de negocio. La corrección ya está anotada en `specs/pendientes-para-afinar.md`, punto 5 |
| Ya existen módulos con dos vídeos publicados | La validación solo actúa al guardar. La vista muestra el primero por `order`. Revisar en el admin tras desplegar |
| Las imágenes no se sirven con `DEBUG=False` | Hoy producción ya exige S3 (SPEC 02). Las imágenes en S3 quedan en pendientes, punto 6, antes del go-live |
| El iframe de Bunny no rellena `video__frame` sin una regla CSS | `style` en línea (`position:absolute; inset:0; width:100%; height:100%; border:0`). Se comprueba en el paso 9 |
| El vídeo de 09 con JS desactivado no se comprobó en un navegador real (solo con test) | Anotado en `specs/pendientes-para-afinar.md`, punto 9, con los pasos para comprobarlo |
| El autoplay al pulsar play lo bloquea algún navegador | El iframe carga igualmente; el alumno pulsa play en el reproductor de Bunny |

---

## Lo que **no** está en esta spec

- Imágenes públicas en S3 (pendientes, punto 6).
- Una segunda imagen para la portada final.
- Insignia "Rechazado".
- Reproductor propio con controles.
- Opiniones (SPEC 03).
- Home pública, legales, FAQ y ámbito legal (SPEC 05).
- Corrección de la regla del certificado (pendientes, punto 5).
- Páginas 404/500 personalizadas.

Cada uno, cuando llegue, va en su propia spec.
