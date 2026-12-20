# SPEC 09 — Ajustes del curso: certificado, publicación, borrado y maqueta de 08 y 09

> **Estado:** Implementado
> **Depende de:** SPEC 01, SPEC 02, SPEC 05, SPEC 06, SPEC 06b
> **Fecha:** 2026-12-19
> **Objetivo:** Que el certificado cuente solo los módulos publicados y se pueda volver a descargar desde Mi cuenta, que el admin proteja la publicación y el borrado de los cursos, y completar la maqueta de las pantallas 08 y 09.

---

## 1. Por qué existe esta spec

Resuelve los puntos 5, 7, 8 y 9 de `specs/pendientes-para-afinar.md`, agrupados por tratar del curso.

- **Punto 5 (bug real):** `Enrollment.all_modules_approved()` cuenta también los módulos sin publicar. Un alumno que aprobó todo lo que ve no recibe el certificado si el curso tiene un módulo sin publicar. Además, nada impide publicar un curso sin módulos.
- **Borrado:** el commit `da62022` añadió el borrado lógico a todo el proyecto (`core/soft_delete.py`, `core/soft_delete_admin.py`). Eliminar un curso lo marca con `deleted_at` y marca en cascada sus módulos, recursos, matrículas, avances y certificados. Falta proteger ese borrado: hoy se puede eliminar un curso con alumnos vigentes, y su certificado desaparece para el alumno.
- **Puntos 7 y 8:** dos piezas de la maqueta que quedaron fuera de la SPEC 06b porque están fuera de `<main>`.
- **Punto 9:** comprobación manual pendiente del vídeo sin JavaScript.

Esta spec sustituye a la primera versión de la SPEC 09 (archivo con `archivado_en`), que quedó sin implementar al llegar el borrado lógico.

El resto de pendientes se reparte así (acordado con el usuario el 2026-12-19): SPEC 10 Cuenta y seguridad (4, 15, 18), SPEC 11 Páginas públicas (2, 10, 14, 16), SPEC 12 Archivos en S3 (1, 6, 11) y SPEC 13 Correos y marca (3, 12). El punto 13 es un documento para el cliente y el 17 va en la SPEC 08.

---

## 2. Alcance

**Dentro:**

- **Certificado con módulos publicados:** `all_modules_approved()` cuenta solo los módulos publicados y no eliminados, en el total y en los aprobados.
- **Emisión automática:** al despublicar o eliminar un módulo publicado, se emite el certificado a cada matrícula vigente del curso que ya tenga aprobados todos los módulos publicados.
- **Sin certificados nuevos en cursos eliminados:** `issue_certificate_if_ready()` no emite nada si el curso está eliminado.
- **Reglas de publicación:**
  - publicar un curso exige al menos 1 módulo publicado;
  - un curso publicado no se puede quedar sin módulos publicados: no se despublica ni se elimina su último módulo publicado;
  - no se despublica un curso con matrículas vigentes.
- **Reglas de borrado y restauración del curso:**
  - no se elimina un curso con matrículas vigentes;
  - eliminar un curso lo despublica, y restaurarlo lo deja sin publicar;
  - no se restaura un curso si su slug ya lo usa otro curso activo.
- **Los certificados no entran en la cascada del borrado lógico:** siguen vivos aunque se elimine su curso o su matrícula.
- **"Mis certificados" en Mi cuenta (pantalla 06):** lista de los certificados del alumno, de cursos activos o eliminados, con su descarga.
- **Límite de descarga:** cada certificado se descarga como máximo una vez cada 24 horas, desde Mi cuenta y desde la pantalla 08.
- **Pantalla 09:** barra del curso `course-bar` con migas, botón "Módulos" e índice horizontal `module-index`.
- **Pantalla 08:** aviso "Curso completado" `sysmsg sysmsg--success` arriba de la página, con botón de cerrar.
- **Punto 9:** comprobación manual del vídeo con JavaScript desactivado, y su corrección si falla.
- README y `specs/pendientes-para-afinar.md`.

**Fuera (para specs futuras):**

- Revocar certificados. Un certificado emitido nunca se revoca.
- Comando de management para revisar matrículas y emitir certificados que falten.
- Reintentos cuando falla S3 al emitir o descargar el certificado (SPEC 12).
- Diseño propio de "Mis certificados" en la maqueta. Se arma con los componentes de la pantalla 06 y se pide a la maqueta como punto nuevo de pendientes.
- Conflicto de slug al restaurar módulos u otros registros con borrado lógico. Esta spec solo lo resuelve para el curso. Va como punto nuevo de pendientes.
- Regla de `styles.css` para que `module-index` se adapte al número de módulos. Se pide a la maqueta como punto nuevo de pendientes.
- Recordar entre visitas que el alumno cerró el aviso de la 08.
- Página pública para verificar un certificado por su código.
- Migraciones de datos para cursos ya publicados sin módulos. No hay producción. En local se revisan a mano.

---

## 3. Modelo de datos

### 3.1 `apps/enrollment/models.py` — `Certificate`

Un campo nuevo:

```python
ultima_descarga = models.DateTimeField(
    null=True,
    blank=True,
    editable=False,
    help_text='Última descarga del alumno. Hasta 24 horas después no se puede volver a descargar.',
)
```

- Constante `HORAS_ENTRE_DESCARGAS = 24`, junto a `DIAS_AVISO_CADUCIDAD`.
- Métodos nuevos:
  - `puede_descargar(ahora=None)`: `True` si `ultima_descarga` es nula o han pasado 24 horas;
  - `proxima_descarga()`: `ultima_descarga + 24 h`, o `None`.
- La primera descarga (la que emite el certificado en la pantalla 08) también cuenta.
- Solo se actualiza `ultima_descarga` cuando la descarga se entrega: respuesta con el PDF en local o redirección a la URL prefirmada de S3.
- Migración `enrollment.0006_certificate_ultima_descarga`.

### 3.2 `Certificate` fuera de la cascada

El borrado lógico de una matrícula, y por tanto el de un curso o un usuario, no marca su certificado. Un certificado solo se elimina si el admin lo elimina directamente.

- Se implementa en `core/soft_delete.py` con un atributo de clase en el modelo hijo, por ejemplo `fuera_de_cascada = True` en `Certificate`, que `_hijos_cascade()` respeta.
- La restauración de la matrícula tampoco lo toca.
- `Certificate.enrollment` y `enrollment.course` usan el gestor base (`all_objects`), así que el título del curso se sigue leyendo aunque el curso esté eliminado.

### 3.3 `apps/enrollment/models.py` — `Enrollment`

- `all_modules_approved()`: total = módulos del curso con `is_published=True` (el gestor por defecto ya excluye los eliminados); aprobados = `ModuleCompletion` vivos y aprobados de esos mismos módulos. Con 0 módulos publicados devuelve `False`, como hoy.
- `issue_certificate_if_ready()`: devuelve `None` sin emitir si el curso está eliminado (`course.deleted_at` no nulo). Si el certificado ya existe, lo devuelve como hoy.
- Función nueva `emitir_certificados_del_curso(course_id)`: si el curso no está eliminado, recorre sus matrículas vigentes sin certificado vivo y llama a `issue_certificate_if_ready()` en cada una. Si una falla, registra la excepción con `logging` y sigue con las demás.

### 3.4 `apps/catalog/models.py`

Excepción nueva:

```python
class OperacionNoPermitida(Exception):
    """Borrado o restauración que rompe una regla del curso. El mensaje se muestra en el admin."""
```

Mensajes nuevos, como constantes junto a `VIDEO_YA_PUBLICADO`:

| Constante | Texto |
| --- | --- |
| `CURSO_SIN_MODULOS` | "Un curso necesita al menos un módulo publicado para publicarse." |
| `ULTIMO_MODULO_PUBLICADO` | "Es el último módulo publicado de un curso publicado. Primero despublica el curso." |
| `CURSO_CON_MATRICULAS` | "El curso tiene {n} matrícula(s) vigente(s). No se puede despublicar ni eliminar hasta que caduquen o se desactiven." |
| `SLUG_EN_USO` | "Ya hay un curso activo con el slug «{slug}». Cámbialo antes de restaurar este." |

`Course`:

- `clean()`: no se despublica si tenía `is_published=True` guardado y tiene matrículas vigentes.
- `delete()`: si tiene matrículas vigentes, lanza `OperacionNoPermitida(CURSO_CON_MATRICULAS)` antes de llamar al borrado lógico.
- `_campos_al_eliminar()`: pone `is_published=False` y devuelve `['is_published']`.
- `restore()`: si otro curso activo usa su slug, lanza `OperacionNoPermitida(SLUG_EN_USO)` sin cambiar nada.

`Module`:

- `clean()`: no se despublica si es el último módulo publicado de un curso publicado.
- `delete()`: lo mismo, con `OperacionNoPermitida(ULTIMO_MODULO_PUBLICADO)`. La comprobación va en `delete()`, no en `_soft_delete_cascade()`, para que eliminar el curso sí arrastre todos sus módulos.
- `_despues_de_eliminar()`: si estaba publicado, programa `emitir_certificados_del_curso(course_id)` con `transaction.on_commit`.

### 3.5 Reglas

| Regla | Dónde se valida |
| --- | --- |
| Publicar un curso exige ≥ 1 módulo publicado | Formset del inline de módulos en la ficha del curso, con el valor de `is_published` enviado en el mismo formulario |
| No se despublica un curso con matrículas vigentes | `Course.clean()` |
| No se elimina un curso con matrículas vigentes | `Course.delete()` y admin |
| No se despublica ni se elimina el último módulo publicado de un curso publicado | `Module.clean()`, `Module.delete()`, formset del inline y admin |
| No se restaura un curso con el slug en uso | `Course.restore()` y acción "Restaurar seleccionados" |
| No se emiten certificados de un curso eliminado | `issue_certificate_if_ready()` |
| Un certificado se descarga como máximo cada 24 horas | Vistas de descarga (3.7) |

"Matrícula vigente" es siempre `Enrollment.objects.in_effect()`.

### 3.6 `apps/enrollment/signals.py`

- `pre_save` de `Module`: guarda en la instancia si antes estaba publicado.
- `post_save` de `Module`: si pasó de publicado a no publicado, programa `emitir_certificados_del_curso` con `transaction.on_commit`.
- El borrado lógico no emite `post_delete`: la emisión al eliminar va en `Module._despues_de_eliminar()` (3.4).

### 3.7 Descarga del certificado

- **Pantalla 08** (`CertificateDownloadView`, `/curso/<slug>/certificado/`): mismas condiciones que hoy (matrícula vigente y todos los módulos publicados aprobados), más el límite de 24 horas.
- **Mi cuenta** (vista nueva `MiCertificadoDownloadView`, `/accounts/certificados/<codigo>/`, nombre `accounts:certificate_download`):
  - requiere sesión;
  - busca un `Certificate` vivo con ese `codigo` cuya matrícula (por `all_objects`) sea del usuario; si no, 404;
  - no exige matrícula vigente ni curso activo;
  - aplica el límite de 24 horas.
- **Con el límite activo**, las dos vistas no entregan el PDF: redirigen a su pantalla (08 o Mi cuenta) con el aviso "Ya descargaste este certificado. Podrás volver a descargarlo a partir del {fecha y hora}." La fecha sale en formato largo y en hora de Bogotá.
- Las dos vistas comparten un servicio en `apps/documents/services.py` que entrega el PDF (local o URL prefirmada) y actualiza `ultima_descarga`.
- El nombre del archivo es el título del curso con `slugify`, como hoy, también con el curso eliminado.

### 3.8 Contexto nuevo de las vistas

- `ProfileView`: `certificados`, la lista de certificados vivos del usuario, del más reciente al más antiguo. De cada uno: título del curso, fecha de emisión, `puede_descargar` y `proxima_descarga`.
- `CourseModuleListView`: `certificate` (o `None`) y `puede_descargar`, para el botón de la 08.
- `ModuleDetailView`: no cambia. Ya da `sheet_items`, `course` y `course_titulo`.

---

## 4. Plan de implementación

1. **Certificado con módulos publicados.**
   - `all_modules_approved()` (3.3).
   - Tests nuevos en `apps/enrollment/tests.py`:
     - con 3 módulos publicados aprobados y 1 sin publicar pendiente, devuelve `True` y se emite el certificado;
     - un módulo sin publicar aprobado no cuenta para completar los publicados;
     - un módulo eliminado no cuenta;
     - con 0 módulos publicados devuelve `False`;
     - `certificate_ready` de la pantalla 08 es verdadero en el primer caso.
2. **Certificados fuera de la cascada y sin emisión en cursos eliminados.**
   - `core/soft_delete.py`: `_hijos_cascade()` salta los modelos con `fuera_de_cascada = True`. `Certificate` lo declara (3.2).
   - `issue_certificate_if_ready()` no emite con el curso eliminado (3.3).
   - Tests nuevos (en `apps/catalog/tests_soft_delete.py` los de cascada):
     - eliminar un curso marca sus módulos, matrículas y avances, pero no su certificado;
     - eliminar un usuario o una matrícula no marca su certificado;
     - restaurar el curso no cambia el certificado;
     - `issue_certificate_if_ready()` devuelve `None` con el curso eliminado;
     - el test existente `test_certificado_eliminado_no_cuenta_como_emitido` sigue pasando.
3. **Emisión automática al despublicar o eliminar un módulo.**
   - `emitir_certificados_del_curso` (3.3), señales (3.6) y `Module._despues_de_eliminar()` (3.4).
   - Tests nuevos (con `captureOnCommitCallbacks`):
     - un alumno vigente con todos aprobados salvo un módulo pendiente recibe el certificado al despublicar ese módulo;
     - lo mismo al eliminarlo;
     - eliminar el curso entero no emite certificados;
     - no se emite a matrículas caducadas ni desactivadas;
     - no se duplica un certificado ya emitido;
     - si `store_certificate_pdf` falla para una matrícula (mock), las demás reciben el suyo y el módulo se guarda;
     - publicar un módulo nuevo no cambia un certificado ya emitido.
4. **Reglas del modelo: publicación, borrado y restauración.**
   - `OperacionNoPermitida`, constantes y métodos de `Course` y `Module` (3.4).
   - Tests nuevos en `apps/catalog/tests.py`, uno por regla, con el caso permitido y el prohibido:
     - `Course.clean()` con matrícula vigente y con matrícula solo caducada;
     - `Course.delete()` con matrícula vigente lanza la excepción y no marca nada;
     - eliminar un curso lo deja con `is_published=False`, y restaurarlo lo deja así;
     - restaurar con el slug en uso lanza la excepción y el curso sigue eliminado;
     - `Module.clean()` y `Module.delete()` con el último módulo publicado de un curso publicado, y con un curso sin publicar (permitido).
5. **Admin del curso y del módulo.**
   - Formset del `ModuleInline` que valida, con todas las filas del envío, que un curso publicado tenga ≥ 1 módulo publicado (contando altas, bajas, cambios de `is_published` y filas marcadas para borrar). Mismo patrón que `ResourceInlineFormSet`.
   - `CourseAdmin` y `ModuleAdmin`: `get_deleted_objects()` devuelve en `protected` el motivo de cada objeto que no se puede eliminar. Así Django muestra la pantalla de "no se puede eliminar" en la ficha y en la acción masiva, sin error 500.
   - `SoftDeleteAdminMixin.restaurar_seleccionados`: captura `OperacionNoPermitida` en cada objeto, muestra su mensaje como error y sigue con los demás.
   - Tests nuevos:
     - publicar un curso sin módulos falla con `CURSO_SIN_MODULOS`;
     - publicar un curso y añadir su primer módulo publicado en el mismo envío funciona;
     - despublicar en el inline el último módulo publicado falla con `ULTIMO_MODULO_PUBLICADO`, y también marcarlo para borrar;
     - despublicar un curso con una matrícula vigente falla; con una caducada funciona;
     - eliminar un curso con una matrícula vigente, desde la ficha y con la acción masiva, no lo marca y muestra `CURSO_CON_MATRICULAS`;
     - eliminar el último módulo publicado, desde su ficha y con la acción masiva, no lo marca y muestra `ULTIMO_MODULO_PUBLICADO`;
     - restaurar un curso con el slug en uso muestra `SLUG_EN_USO` y restaura los demás seleccionados.
6. **Límite de descarga y descarga desde Mi cuenta.**
   - `ultima_descarga`, `HORAS_ENTRE_DESCARGAS`, `puede_descargar()`, `proxima_descarga()` y migración (3.1).
   - Servicio de entrega compartido en `apps/documents/services.py` (3.7).
   - `CertificateDownloadView` aplica el límite.
   - `MiCertificadoDownloadView` y su URL en `apps/accounts/urls.py` (3.7).
   - Tests nuevos:
     - la primera descarga desde la 08 entrega el PDF y fija `ultima_descarga`;
     - una segunda descarga antes de 24 horas redirige a la 08 con el aviso y la hora;
     - pasadas 24 horas (fecha manipulada) se vuelve a descargar;
     - desde Mi cuenta: el dueño descarga con la matrícula caducada y con el curso eliminado;
     - otro usuario recibe 404 con el código ajeno; un certificado eliminado da 404; sin sesión redirige al login;
     - el límite de 24 horas también se aplica en Mi cuenta, y es el mismo contador que el de la 08;
     - con S3 (mock), la redirección a la URL prefirmada también cuenta como descarga.
7. **"Mis certificados" en la pantalla 06.**
   - `ProfileView`: contexto `certificados` (3.8).
   - `templates/accounts/profile.html`: sección `card` nueva "Mis certificados", después de "Matrícula", con el mismo patrón (`card__head`, `card__title`). Solo aparece si el alumno tiene al menos un certificado. Cada fila: título del curso, "Emitido el {fecha}" y botón "Descargar" (`btn`). Con el límite activo, en lugar del botón, el texto "Podrás volver a descargarlo a partir del {fecha y hora}.".
   - Pantalla 08: el botón "Descargar certificado" se sustituye por ese mismo texto cuando el límite está activo.
   - Tests nuevos: la sección aparece con un certificado y no aparece sin ninguno; sale el certificado de un curso eliminado; el botón y el texto del límite cambian según `ultima_descarga`; lo mismo en la 08.
8. **Pantalla 09: barra del curso (punto 7).**
   - `templates/base.html`: bloque nuevo `{% block before_main %}{% endblock %}` justo antes de `<main id="main">`.
   - `templates/curso/module_detail.html`: en `before_main`, la barra de `maqueta_sumaclaridad/09-modulo.html`:
     - `course-bar` con migas `crumbs`: "{curso}" (enlace a la 08) / "Módulo {NN}";
     - botón "Módulos" (`course-bar__btn`, `data-sheet-open="modules-sheet"`), que abre la hoja que ya existe;
     - `module-index` generado en el servidor desde `sheet_items`: número, título, `module-index__done` con texto `sr-only` "Completado" si está aprobado, y `aria-current="page"` en el actual;
     - `module-index__list` con `style="grid-template-columns: repeat(N, 1fr)"`, con N = número de módulos visibles.
   - Se mantiene "Ver todos los módulos" en el paginador, como en la maqueta.
   - Tests nuevos: la 09 tiene la barra fuera de `<main>`, las migas con el enlace a la 08, un elemento del índice por módulo visible, `aria-current` solo en el actual, el check solo en los aprobados y `repeat(N, 1fr)` con el N correcto (también con 7 módulos en la vista de staff).
9. **Pantalla 08: aviso de curso completado (punto 8).**
   - `templates/curso/modules_list.html`: en `before_main`, si `certificate_ready`, el `sysmsg sysmsg--success` de `maqueta_sumaclaridad/08-modulos.html` con el icono ✓, el botón `sysmsg__close` (`data-dismiss`, `aria-label="Cerrar mensaje"`) y el texto:
     - "Completaste los {N} módulos. Tu certificado ya está disponible." con N ≥ 2;
     - "Completaste el módulo. Tu certificado ya está disponible." con N = 1.
   - N es `module_count`, en cifra, como el resto de contadores de la SPEC 06b.
   - Tests nuevos: con el curso completado el aviso aparece fuera de `<main>` con la cifra correcta, y en singular con 1 módulo; sin completar no aparece.
10. **Vídeo sin JavaScript (punto 9).**
    - Con `BUNNY_LIBRARY_ID`, `BUNNY_TOKEN_SECURITY_KEY` y un módulo con vídeo publicado y `video_ref` válido, seguir los pasos del punto 9 de pendientes.
    - Si falla, corregir `templates/curso/module_detail.html` (por ejemplo, ocultar el póster y el botón de play sin JS) y repetir.
    - **Resultado (2026-12-19):** falló. El reproductor de Bunny (`player.mediadelivery.net/embed/…`) está hecho con *web components* y carga el vídeo en HLS con JavaScript. Al desactivar JS en el navegador también se desactiva dentro de su iframe, y el reproductor no se monta. Su página tiene el fondo transparente, así que se veían el póster y el botón de play a través del iframe vacío. Ningún cambio de nuestra página lo arregla. Decisión del usuario: el vídeo necesita JS. Sin JS, el `<noscript>` ya no carga el iframe: tapa el póster y el botón con el aviso "Para ver el vídeo, activa JavaScript en tu navegador.". Test: `VideoPosterMaquetaTests.test_sin_js_avisa_en_vez_de_cargar_el_reproductor`.
11. **README y pendientes.**
    - README:
      - sección nueva "Publicar y eliminar cursos", con las reglas de 3.5;
      - en "Borrado lógico": los certificados no entran en la cascada, y el curso eliminado queda sin publicar;
      - sección nueva "Certificado": cuenta solo los módulos publicados, cuándo se emite automáticamente, descarga desde la 08 y desde Mi cuenta, y límite de 24 horas;
      - en "Diseño visual": el bloque `before_main`, el `style` en línea de `module-index` y la sección "Mis certificados" sin diseño propio en la maqueta.
    - `specs/pendientes-para-afinar.md`:
      - puntos 5, 7, 8 y 9: **Spec:** SPEC 09;
      - puntos 4, 15 y 18: SPEC 10; 2, 10, 14 y 16: SPEC 11; 1, 6 y 11: SPEC 12; 3 y 12: SPEC 13;
      - punto nuevo 19 "Diseño de «Mis certificados» en la maqueta (pantalla 06)" (origen: SPEC 09);
      - punto nuevo 20 "Regla de la maqueta para `module-index` con cualquier número de módulos" (origen: SPEC 09);
      - punto nuevo 21 "Conflicto de slug al restaurar módulos y otros registros con borrado lógico" (origen: SPEC 09).

---

## 5. Criterios de aceptación

- [x] `docker compose exec web python manage.py test` pasa sin fallos.
- [x] `makemigrations --check` no detecta cambios pendientes.
- [x] Un alumno vigente con todos los módulos publicados aprobados recibe el certificado aunque el curso tenga módulos sin publicar o eliminados pendientes.
- [x] Despublicar o eliminar un módulo emite el certificado a cada matrícula vigente del curso que queda con todos los módulos publicados aprobados.
- [x] Eliminar un curso entero no emite ningún certificado.
- [x] Un fallo al emitir un certificado no impide guardar el módulo ni emitir los de las demás matrículas, y queda en el log.
- [x] Publicar un módulo nuevo no revoca ni cambia ningún certificado emitido.
- [x] No se emite ningún certificado nuevo de un curso eliminado.
- [x] El admin no deja publicar un curso sin módulos publicados, y sí deja publicarlo añadiendo su primer módulo publicado en el mismo envío.
- [x] El admin no deja despublicar ni eliminar el último módulo publicado de un curso publicado: ni desde la ficha del curso, ni desde la del módulo, ni con la acción masiva.
- [x] El admin no deja despublicar ni eliminar un curso con matrículas vigentes, y sí con matrículas solo caducadas o desactivadas. Muestra el motivo y no da error 500.
- [x] `Course.delete()` y `Module.delete()` aplican las mismas reglas fuera del admin.
- [x] Eliminar un curso marca sus módulos, matrículas y avances, pero no sus certificados.
- [x] Un curso eliminado queda sin publicar, y restaurarlo lo deja sin publicar.
- [x] Restaurar un curso cuyo slug usa otro curso activo no lo restaura y muestra el motivo.
- [x] Mi cuenta muestra "Mis certificados" con cada certificado del alumno, también de cursos eliminados, y no muestra la sección si no tiene ninguno.
- [x] El alumno descarga su certificado desde Mi cuenta con la matrícula caducada o con el curso eliminado.
- [x] Nadie descarga el certificado de otro usuario: responde 404.
- [x] Un certificado se descarga como máximo una vez cada 24 horas, sumando la pantalla 08 y Mi cuenta. Mientras tanto, las dos pantallas muestran desde qué fecha y hora se puede volver a descargar.
- [x] La pantalla 09 muestra la barra del curso fija, con migas, botón "Módulos" que abre la hoja e índice horizontal desde 1024 px, con el módulo actual marcado y los aprobados con check.
- [x] El índice de la 09 tiene tantas columnas como módulos visibles.
- [x] Con el curso completado, la pantalla 08 muestra arriba el aviso con la cifra de módulos, y el botón de cerrar lo oculta.
- [x] Sin el curso completado, el aviso no aparece.
- [x] Con JavaScript desactivado, en un navegador real, el marco del vídeo de la 09 muestra el aviso "Para ver el vídeo, activa JavaScript en tu navegador." y tapa el póster y el botón de play. (Antes: "el vídeo se reproduce". Cambiado en el paso 10: el reproductor de Bunny necesita JS.)
- [x] El README explica las reglas de publicación y borrado, el certificado y el límite de descarga.
- [x] `specs/pendientes-para-afinar.md` tiene asignadas las specs 09 a 13 y los puntos nuevos 19, 20 y 21.

---

## 6. Decisiones

- **Sí:** el certificado cuenta solo los módulos publicados. Es lo que ve el alumno.
- **Sí:** el mínimo para publicar es 1 módulo **publicado**, no uno cualquiera. Un curso con todos sus módulos sin publicar se vería vacío.
- **Sí:** impedir que un curso publicado se quede sin módulos publicados, con un mensaje que explica qué hacer.
- **No:** despublicar el curso automáticamente al quitarle el último módulo. Los alumnos perderían el curso sin que nadie lo decidiera.
- **Sí (requisito del usuario):** no se despublica ni se elimina un curso con matrículas vigentes.
- **Sí:** "matrícula vigente" es `in_effect()`: acceso activo y sin caducar, la regla única del proyecto.
- **No:** bloquear también con matrículas caducadas. Un curso con alumnos antiguos no se podría eliminar nunca.
- **Sí:** usar el borrado lógico del commit `da62022` para eliminar cursos.
- **No:** el campo `archivado_en` y las acciones "Archivar" y "Restaurar" de la primera versión de esta spec. Duplicarían el borrado lógico.
- **Sí (requisito del usuario):** los certificados quedan vivos al eliminar su curso. El alumno los sigue descargando.
- **Sí:** los certificados quedan fuera de la cascada en todos los casos (curso, matrícula o usuario), con un atributo en el modelo. Una regla sola es más fácil de entender que una por tipo de borrado. Un usuario eliminado no puede entrar, así que su certificado vivo no se descarga.
- **No:** dejar vivas también las matrículas caducadas. Se verían en el admin apuntando a un curso eliminado.
- **Sí (requisito del usuario):** un curso eliminado no emite certificados nuevos.
- **Sí:** las reglas de borrado se comprueban en `Course.delete()` y `Module.delete()`, no solo en el admin. Protegen también el shell y el seed.
- **Sí:** la comprobación del último módulo va en `Module.delete()` y no en la cascada. Eliminar el curso debe poder arrastrar todos sus módulos.
- **Sí:** el admin muestra el motivo con `get_deleted_objects()` (lista `protected`), la pantalla estándar de Django para "no se puede eliminar". No hay error 500.
- **Sí:** eliminar un curso lo despublica, y restaurarlo lo deja sin publicar. Publicar pasa por las reglas de 3.5.
- **Sí:** restaurar un curso con el slug en uso se bloquea con mensaje.
- **No:** renombrar el slug al restaurar. Cambiaría sus URL sin que nadie lo decidiera.
- **Sí:** emisión automática al despublicar o eliminar un módulo, después del commit (`on_commit`).
- **Sí:** la emisión al eliminar va en `_despues_de_eliminar()`. El borrado lógico no emite `post_delete`.
- **Sí:** la emisión comprueba que el curso no esté eliminado. La cascada del curso elimina sus módulos antes de marcar el curso.
- **No:** emitir solo en la siguiente aprobación. El alumno sin módulos pendientes se quedaría sin certificado.
- **No:** comando de reparación en esta spec. El usuario eligió solo la emisión automática.
- **Sí:** si falla la emisión de una matrícula, se registra en el log y se sigue. Un fallo de S3 no debe impedir guardar un módulo. Los reintentos son la SPEC 12.
- **Sí:** un certificado emitido nunca se revoca, aunque después se publique un módulo nuevo.
- **Sí (requisito del usuario):** "Mis certificados" en Mi cuenta, con todos los certificados del alumno.
- **No:** descargar el certificado de un curso eliminado desde la pantalla 07. Mezclaría cursos activos y eliminados.
- **Sí (requisito del usuario):** el límite de 1 descarga se aplica a todos los certificados y a las dos pantallas, con un solo contador.
- **Sí (requisito del usuario):** el límite es de 24 horas desde la última descarga, no por día de calendario.
- **Sí:** se guarda solo la última descarga (`ultima_descarga`), no un historial. Basta para el límite.
- **Sí:** la descarga cuenta cuando se entrega el PDF o la URL prefirmada.
- **Sí:** URL propia en Mi cuenta por `codigo` del certificado, no por slug del curso. El slug de un curso eliminado se puede reutilizar.
- **Sí:** las reglas de publicación se validan con todas las filas del envío en el inline del curso, igual que la regla del vídeo de la SPEC 06b.
- **Sí:** `module-index` con `style` en línea `repeat(N, 1fr)`. `styles.css` no se edita y la maqueta no tiene regla para un número de módulos distinto de 6. Se pide a la maqueta (punto nuevo 20).
- **No:** aceptar 6 columnas fijas. Con 7 módulos el séptimo baja de fila y con 4 quedan huecos.
- **Sí:** el índice de la 09 se genera en el servidor, no con el JS de la maqueta. Los datos ya están en `sheet_items`.
- **Sí:** el aviso de la 08 se muestra siempre que el curso está completado y se cierra solo para esa visita, con el JS que ya existe. No guarda datos nuevos.
- **Sí:** el aviso usa la cifra ("6") y no la palabra ("seis") de la maqueta, como el resto de contadores de la SPEC 06b. Con 1 módulo, "Completaste el módulo.".
- **Sí:** bloque `before_main` en `base.html` para la barra y el aviso, que en la maqueta van fuera de `<main>`.
- **Sí:** el punto 9 entra como verificación manual con Bunny real.
- **Sí:** el vídeo necesita JavaScript (paso 10, decisión del usuario del 2026-12-19). Sin JS, aviso en el marco del vídeo.
- **No:** `<video>` nativo con el MP4 de Bunny para el caso sin JS. Obliga a activar "MP4 fallback", a firmar las URLs del CDN con otro sistema de tokens y deja el MP4 descargable con "Guardar vídeo", lo que choca con "Solo reproducción en línea".
- **Sí:** todo en una sola spec (decisión del usuario), aunque crece a 11 pasos.
- **No:** migración de datos para cursos publicados sin módulos. No hay producción.

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| La descarga falla en el navegador después de entregarse y el alumno pierde su descarga de las 24 horas | El aviso dice desde cuándo puede volver a descargar. El staff puede vaciar `ultima_descarga` desde la base si hace falta. Un botón para hacerlo queda fuera |
| Con S3, la URL prefirmada vive `AWS_S3_SIGNED_URL_TTL` segundos y se puede reutilizar en ese tiempo | Es corto (120 s por defecto). El límite controla cuántas URL se generan, no cuántas veces se usa cada una |
| Despublicar un módulo con muchos alumnos vigentes emite muchos certificados seguidos, con una llamada a S3 cada uno | Solo se procesan las matrículas sin certificado que quedan completas. Con el volumen previsto son pocas. Se hace después del commit |
| Falla S3 al emitir: el alumno queda completo y sin certificado | Queda en el log. El certificado se emite en el siguiente evento que lo revise. Reintentos en la SPEC 12 |
| Tocar `core/soft_delete.py` cambia el comportamiento de todos los modelos con borrado lógico | El atributo `fuera_de_cascada` es opcional y solo lo declara `Certificate`. Los tests de `tests_soft_delete.py` siguen pasando |
| `issue_certificate_if_ready()` restaura un certificado eliminado a mano si la matrícula sigue completa | Comportamiento del commit `da62022`, que se mantiene. Se documenta en el README |
| Un curso se cambia fuera del admin y se salta las reglas del formset | `Course.clean()`, `Module.clean()` y los `delete()` cubren lo que pueden |
| `bulk_create` o `update()` sobre `Module` no emiten señales | Igual que hoy. Se documenta en el docstring de las señales |
| El `style` en línea de `module-index` se queda cuando la maqueta añada la regla | Punto nuevo 20 de pendientes: al copiar el `styles.css` nuevo se quita |

---

## Lo que **no** está en esta spec

- Revocación de certificados.
- Comando para revisar matrículas y emitir certificados pendientes.
- Reintentos hacia S3.
- Diseño de "Mis certificados" en la maqueta.
- Conflicto de slug al restaurar módulos y otros registros.
- Regla adaptable de `module-index` en `styles.css`.
- Recordar entre visitas el cierre del aviso de la 08.
- Verificación pública de certificados.
- Botón del admin para reiniciar el límite de descarga.
- Migraciones de datos.

Cada uno, si llega, va en su propia spec.
