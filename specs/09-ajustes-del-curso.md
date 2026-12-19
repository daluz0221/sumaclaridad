# SPEC 09 — Ajustes del curso: certificado, publicación, archivo y maqueta de 08 y 09

> **Estado:** Aprobado
> **Depende de:** SPEC 01, SPEC 02, SPEC 05, SPEC 06b
> **Fecha:** 2026-12-19
> **Objetivo:** Que el certificado cuente solo los módulos publicados, que el admin proteja la publicación y el borrado de los cursos, y completar la maqueta de las pantallas 08 y 09.

---

## 1. Por qué existe esta spec

Resuelve los puntos 5, 7, 8 y 9 de `specs/pendientes-para-afinar.md`, agrupados por tratar del curso.

- **Punto 5 (bug real):** `Enrollment.all_modules_approved()` cuenta también los módulos sin publicar. Un alumno que aprobó todo lo que ve no recibe el certificado si el curso tiene un módulo sin publicar. Además, nada impide publicar un curso sin módulos.
- **Riesgo detectado al revisar el punto 5:** borrar un curso en el admin borra en cascada sus módulos, aprobaciones, matrículas y certificados (`on_delete=CASCADE`). Despublicar un curso con alumnos vigentes les quita el acceso sin aviso.
- **Puntos 7 y 8:** dos piezas de la maqueta que quedaron fuera de la SPEC 06b porque están fuera de `<main>`.
- **Punto 9:** comprobación manual pendiente del vídeo sin JavaScript.

El resto de pendientes se reparte así (acordado con el usuario el 2026-12-19): SPEC 10 Cuenta y seguridad (4, 15, 18), SPEC 11 Páginas públicas (2, 10, 14, 16), SPEC 12 Archivos en S3 (1, 6, 11) y SPEC 13 Correos y marca (3, 12). El punto 13 es un documento para el cliente y el 17 va en la SPEC 08.

---

## 2. Alcance

**Dentro:**

- **Certificado:** `all_modules_approved()` cuenta solo los módulos publicados, tanto en el total como en los aprobados.
- **Emisión automática:** al despublicar o borrar un módulo, se emite el certificado a cada matrícula vigente del curso que ya tenga aprobados todos los módulos publicados.
- **Publicar un curso** exige al menos 1 módulo publicado.
- **Un curso publicado no se puede quedar sin módulos publicados:** el admin impide despublicar o borrar su último módulo publicado.
- **Despublicar un curso** está prohibido si tiene matrículas vigentes.
- **Archivar en lugar de borrar:** los cursos no se borran. "Archivar" los quita de la web y del admin por defecto, y conserva módulos, aprobaciones, matrículas y certificados. Solo se puede archivar un curso sin matrículas vigentes. Se puede restaurar.
- Las reglas de publicación se validan juntas en la ficha del curso y en su inline de módulos, y también en la ficha del módulo.
- **Pantalla 09:** barra del curso `course-bar` con migas, botón "Módulos" e índice horizontal `module-index`.
- **Pantalla 08:** aviso "Curso completado" `sysmsg sysmsg--success` arriba de la página, con botón de cerrar.
- **Punto 9:** comprobación manual del vídeo con JavaScript desactivado, y su corrección si falla.
- README y `specs/pendientes-para-afinar.md`.

**Fuera (para specs futuras):**

- Descargar el certificado con la matrícula caducada o con el curso archivado. Hoy solo se descarga con matrícula vigente y así sigue. Va como punto nuevo de pendientes.
- Lista de certificados en Mi cuenta.
- Revocar certificados. Un certificado emitido nunca se revoca.
- Comando de management para revisar matrículas y emitir certificados que falten.
- Reintentos cuando falla S3 al emitir el certificado (SPEC 12).
- Regla de `styles.css` para que `module-index` se adapte al número de módulos. Se pide a la maqueta como punto nuevo de pendientes.
- Recordar entre visitas que el alumno cerró el aviso de la 08.
- Archivar o proteger el borrado de módulos y recursos, más allá de la regla del último módulo publicado.
- Migraciones de datos para cursos ya publicados sin módulos. No hay producción. En local se revisan a mano.

---

## 3. Modelo de datos

### 3.1 `apps/catalog/models.py`

Un campo nuevo en `Course`:

```python
archivado_en = models.DateTimeField(
    null=True,
    blank=True,
    editable=False,
    help_text='Fecha en que se archivó. Un curso archivado no se ve en la web ni se puede publicar.',
)
```

- Archivado = `archivado_en` no es nulo.
- Al archivar, también se pone `is_published=False`. Así todas las consultas públicas que ya filtran por `is_published=True` lo excluyen sin cambios (Home, pantallas 07 y 08, aviso de caducidad, descargas).
- Restaurar pone `archivado_en=None` y deja el curso sin publicar. Publicarlo es una decisión aparte.
- El slug de un curso archivado sigue ocupado.

Mensajes nuevos, como constantes junto a `VIDEO_YA_PUBLICADO`:

| Constante | Texto |
| --- | --- |
| `CURSO_SIN_MODULOS` | "Un curso necesita al menos un módulo publicado para publicarse." |
| `ULTIMO_MODULO_PUBLICADO` | "Es el último módulo publicado de un curso publicado. Primero despublica el curso." |
| `CURSO_CON_MATRICULAS` | "El curso tiene {n} matrícula(s) vigente(s). No se puede despublicar ni archivar hasta que caduquen o se desactiven." |
| `CURSO_ARCHIVADO` | "El curso está archivado. Restáuralo antes de publicarlo." |

### 3.2 Reglas

| Regla | Dónde se valida |
| --- | --- |
| Publicar un curso exige ≥ 1 módulo publicado | Formset del inline de módulos en la ficha del curso, con el valor de `is_published` enviado en el mismo formulario |
| Mientras un curso está archivado, no se puede marcar como publicado. Para publicarlo, primero se restaura | `Course.clean()` |
| No se despublica un curso con matrículas vigentes (`Enrollment.objects.in_effect()`) | `Course.clean()`, comparando con el valor guardado |
| No se despublica ni se borra el último módulo publicado de un curso publicado | `Module.clean()` (ficha del módulo), formset del inline (ficha del curso) y borrado en `ModuleAdmin` |
| No se archiva un curso con matrículas vigentes | Acción "Archivar" de `CourseAdmin` |

### 3.3 Migración

`catalog.0007_course_archivado_en`: solo añade el campo. No hay migración de datos.

### 3.4 `apps/enrollment/models.py`

- `all_modules_approved()`: total = módulos del curso con `is_published=True`; aprobados = `ModuleCompletion` aprobados de esos mismos módulos. Con 0 módulos publicados devuelve `False`, como hoy.
- Función nueva `emitir_certificados_del_curso(course)`: recorre las matrículas vigentes del curso sin certificado y llama a `issue_certificate_if_ready()` en cada una. Si una falla, registra la excepción con `logging` y sigue con las demás.

### 3.5 `apps/enrollment/signals.py`

- `pre_save` de `Module`: guarda en la instancia si antes estaba publicado.
- `post_save` de `Module`: si pasó de publicado a no publicado, llama a `emitir_certificados_del_curso` con `transaction.on_commit`.
- `post_delete` de `Module`: igual, si estaba publicado.

### 3.6 Contexto nuevo de las vistas

No hace falta. `ModuleDetailView` ya da `sheet_items`, `course` y `course_titulo`. `CourseModuleListView` ya da `certificate_ready` y `module_count`.

---

## 4. Plan de implementación

1. **Certificado con módulos publicados.**
   - `all_modules_approved()` (3.4).
   - Tests nuevos en `apps/enrollment/tests.py`:
     - con 3 módulos publicados aprobados y 1 sin publicar pendiente, devuelve `True` y se emite el certificado;
     - un módulo sin publicar aprobado no cuenta para completar los publicados;
     - con 0 módulos publicados devuelve `False`;
     - `certificate_ready` de la pantalla 08 es verdadero en el primer caso.
2. **Emisión automática al despublicar o borrar un módulo.**
   - `emitir_certificados_del_curso` (3.4) y señales (3.5).
   - Tests nuevos:
     - un alumno vigente con todos aprobados salvo un módulo pendiente recibe el certificado al despublicar ese módulo;
     - lo mismo al borrarlo;
     - no se emite a matrículas caducadas ni desactivadas;
     - no se duplica un certificado ya emitido;
     - si `store_certificate_pdf` falla para una matrícula (mock), las demás reciben el suyo y el módulo se guarda;
     - publicar un módulo nuevo no cambia un certificado ya emitido.
3. **Campo `archivado_en` y reglas del modelo.**
   - Campo, constantes y migración (3.1, 3.3).
   - `Course.clean()`: un curso archivado no se puede marcar como publicado (antes hay que restaurarlo); no se despublica con matrículas vigentes.
   - `Module.clean()`: no se despublica el último módulo publicado de un curso publicado.
   - Tests nuevos en `apps/catalog/tests.py` con `full_clean()`, uno por regla, con el caso permitido y el prohibido.
4. **Admin del curso: inline, publicación y archivo.**
   - Formset del `ModuleInline` que valida, con todas las filas del envío, que un curso publicado tenga ≥ 1 módulo publicado (contando altas, bajas, cambios de `is_published` y borrados). Mismo patrón que `ResourceInlineFormSet`.
   - `CourseAdmin`: `has_delete_permission` devuelve `False`. Acciones "Archivar cursos seleccionados" y "Restaurar cursos seleccionados". Archivar salta los cursos con matrículas vigentes y muestra `CURSO_CON_MATRICULAS` por cada uno. Columna y filtro "Estado": "Activos" (por defecto), "Archivados" y "Todos". `archivado_en` de solo lectura en la ficha.
   - Tests nuevos:
     - publicar un curso sin módulos falla con `CURSO_SIN_MODULOS`;
     - publicar un curso y añadir su primer módulo publicado en el mismo envío funciona;
     - despublicar en el inline el último módulo publicado falla con `ULTIMO_MODULO_PUBLICADO`, y también marcarlo para borrar;
     - despublicar un curso con una matrícula vigente falla; con una caducada funciona;
     - la ficha del curso no tiene botón de borrar y la acción "Eliminar seleccionados" no está;
     - archivar un curso sin matrículas vigentes pone `archivado_en` y `is_published=False`, y conserva módulos, aprobaciones, matrículas y certificados;
     - archivar un curso con una matrícula vigente no lo cambia y muestra el mensaje;
     - restaurar pone `archivado_en=None` y deja el curso sin publicar;
     - la lista por defecto no muestra los archivados; el filtro "Archivados" sí.
5. **Admin del módulo y curso archivado en la web.**
   - `ModuleAdmin`: el borrado (ficha y acción masiva) rechaza el último módulo publicado de un curso publicado con `ULTIMO_MODULO_PUBLICADO`.
   - `CourseEnrollmentRequiredMixin` y `CursoHomeView`: el staff tampoco ve los cursos archivados (404 en 08, 09 y descargas; ausentes en 07).
   - `seed_suma_claridad`: si el curso está archivado, termina con un aviso y no lo cambia.
   - Tests nuevos: borrar el último módulo publicado desde su ficha y con la acción masiva falla; un staff recibe 404 en `/curso/<slug>/` de un curso archivado y no lo ve en `/curso/`; el seed no publica un curso archivado.
6. **Pantalla 09: barra del curso (punto 7).**
   - `templates/base.html`: bloque nuevo `{% block before_main %}{% endblock %}` justo antes de `<main id="main">`.
   - `templates/curso/module_detail.html`: en `before_main`, la barra de `maqueta_sumaclaridad/09-modulo.html`:
     - `course-bar` con migas `crumbs`: "{curso}" (enlace a la 08) / "Módulo {NN}";
     - botón "Módulos" (`course-bar__btn`, `data-sheet-open="modules-sheet"`), que abre la hoja que ya existe;
     - `module-index` generado en el servidor desde `sheet_items`: número, título, `module-index__done` con texto `sr-only` "Completado" si está aprobado, y `aria-current="page"` en el actual;
     - `module-index__list` con `style="grid-template-columns: repeat(N, 1fr)"`, con N = número de módulos.
   - Se mantiene "Ver todos los módulos" en el paginador, como en la maqueta.
   - Tests nuevos: la 09 tiene la barra fuera de `<main>`, las migas con el enlace a la 08, un elemento del índice por módulo visible, `aria-current` solo en el actual, el check solo en los aprobados y `repeat(N, 1fr)` con el N correcto (también con 7 módulos en la vista de staff).
7. **Pantalla 08: aviso de curso completado (punto 8).**
   - `templates/curso/modules_list.html`: en `before_main`, si `certificate_ready`, el `sysmsg sysmsg--success` de `maqueta_sumaclaridad/08-modulos.html` con el icono ✓, el botón `sysmsg__close` (`data-dismiss`, `aria-label="Cerrar mensaje"`) y el texto:
     - "Completaste los {N} módulos. Tu certificado ya está disponible." con N ≥ 2;
     - "Completaste el módulo. Tu certificado ya está disponible." con N = 1.
   - N es `module_count`, en cifra, como el resto de contadores de la SPEC 06b.
   - Tests nuevos: con el curso completado el aviso aparece fuera de `<main>` con la cifra correcta y la forma singular con 1 módulo; sin completar no aparece.
8. **Vídeo sin JavaScript (punto 9).**
   - Con `BUNNY_LIBRARY_ID`, `BUNNY_TOKEN_SECURITY_KEY` y un módulo con vídeo publicado y `video_ref` válido, seguir los pasos del punto 9 de pendientes.
   - Si falla, corregir `templates/curso/module_detail.html` (por ejemplo, ocultar el póster y el botón de play sin JS) y repetir.
9. **README y pendientes.**
   - README:
     - sección "Publicar y archivar cursos": reglas de 3.2, que los cursos no se borran sino que se archivan, y qué conserva el archivo;
     - en "Opiniones" o en una sección del curso: el certificado cuenta solo los módulos publicados y se emite solo al despublicar o borrar un módulo;
     - en "Diseño visual": el bloque `before_main` y el `style` en línea de `module-index`.
   - `specs/pendientes-para-afinar.md`:
     - puntos 5, 7, 8 y 9: **Spec:** SPEC 09;
     - puntos 4, 15 y 18: SPEC 10; 2, 10, 14 y 16: SPEC 11; 1, 6 y 11: SPEC 12; 3 y 12: SPEC 13;
     - punto nuevo 19 "Descargar el certificado con la matrícula caducada o el curso archivado" (origen: SPEC 09);
     - punto nuevo 20 "Regla de la maqueta para `module-index` con cualquier número de módulos" (origen: SPEC 09).

---

## 5. Criterios de aceptación

- [ ] `docker compose exec web python manage.py test` pasa sin fallos.
- [ ] `makemigrations --check` no detecta cambios pendientes.
- [ ] Un alumno vigente con todos los módulos publicados aprobados recibe el certificado aunque el curso tenga módulos sin publicar pendientes.
- [ ] Despublicar o borrar un módulo emite el certificado a cada matrícula vigente del curso que queda con todos los módulos publicados aprobados.
- [ ] Un fallo al emitir un certificado no impide guardar el módulo ni emitir los de las demás matrículas, y queda en el log.
- [ ] Publicar un módulo nuevo no revoca ni cambia ningún certificado emitido.
- [ ] El admin no deja publicar un curso sin módulos publicados, y sí deja publicarlo añadiendo su primer módulo publicado en el mismo envío.
- [ ] El admin no deja despublicar ni borrar el último módulo publicado de un curso publicado: ni desde la ficha del curso, ni desde la del módulo, ni con la acción masiva.
- [ ] El admin no deja despublicar ni archivar un curso con matrículas vigentes, y sí con matrículas solo caducadas o desactivadas.
- [ ] Ningún curso se puede borrar desde el admin: no hay botón ni acción de borrar.
- [ ] Archivar un curso conserva sus módulos, aprobaciones, matrículas y certificados, y lo deja sin publicar.
- [ ] Un curso archivado no aparece en la Home, ni en la 07, ni en la lista por defecto del admin, y responde 404 en `/curso/<slug>/` también para el staff.
- [ ] Un curso archivado se recupera con la acción "Restaurar", que lo devuelve a la lista normal del admin sin publicar.
- [ ] Mientras está archivado, el admin no deja marcarlo como publicado. Una vez restaurado, se publica como cualquier otro curso.
- [ ] La pantalla 09 muestra la barra del curso fija, con migas, botón "Módulos" que abre la hoja e índice horizontal desde 1024 px, con el módulo actual marcado y los aprobados con check.
- [ ] El índice de la 09 tiene tantas columnas como módulos visibles.
- [ ] Con el curso completado, la pantalla 08 muestra arriba el aviso con la cifra de módulos, y el botón de cerrar lo oculta.
- [ ] Sin el curso completado, el aviso no aparece.
- [ ] Con JavaScript desactivado, en un navegador real, el vídeo de la 09 se reproduce y tapa el póster y el botón de play.
- [ ] El README explica las reglas de publicación, el archivo de cursos y el cálculo del certificado.
- [ ] `specs/pendientes-para-afinar.md` tiene asignadas las specs 09 a 13 y los puntos nuevos 19 y 20.

---

## 6. Decisiones

- **Sí:** el certificado cuenta solo los módulos publicados. Es lo que ve el alumno.
- **Sí:** el mínimo para publicar es 1 módulo **publicado**, no uno cualquiera. Un curso con todos sus módulos sin publicar se vería vacío.
- **Sí:** impedir que un curso publicado se quede sin módulos publicados, con un mensaje que explica qué hacer.
- **No:** despublicar el curso automáticamente al quitarle el último módulo. Los alumnos perderían el curso sin que nadie lo decidiera.
- **Sí (requisito del usuario):** no se despublica un curso con matrículas vigentes.
- **Sí:** "matrícula vigente" es `in_effect()`: acceso activo y sin caducar, la regla única del proyecto.
- **No:** bloquear también con matrículas caducadas. Un curso con alumnos antiguos no se podría despublicar nunca.
- **Sí (requisito del usuario):** borrar un curso sin matrículas vigentes conserva sus matrículas caducadas y sus certificados.
- **Sí:** se implementa como archivo (`archivado_en`), no como borrado real. Conserva todo, incluidas las aprobaciones de módulo, se puede deshacer y no obliga a revisar las ~30 referencias a `enrollment.course`.
- **No:** borrado real con `Enrollment.course` nulo y copia del título. Perdería las aprobaciones y complicaría todo el código que asume un curso.
- **Sí:** quitar el permiso de borrar cursos y ofrecer las acciones "Archivar" y "Restaurar". La pantalla de confirmación de borrado de Django listaría en cascada objetos que no se borran, y confundiría.
- **Sí:** archivar también despublica. Todas las consultas públicas excluyen el curso sin cambios.
- **Sí:** restaurar deja el curso sin publicar. Publicar pasa por las reglas de 3.2.
- **Sí:** emisión automática al despublicar o borrar un módulo, después del commit (`on_commit`).
- **No:** emitir solo en la siguiente aprobación. El alumno sin módulos pendientes se quedaría sin certificado.
- **No:** comando de reparación en esta spec. El usuario eligió solo la emisión automática.
- **Sí:** si falla la emisión de una matrícula, se registra en el log y se sigue. Un fallo de S3 no debe impedir guardar un módulo. Los reintentos son la SPEC 12.
- **Sí:** un certificado emitido nunca se revoca, aunque después se publique un módulo nuevo.
- **Sí:** las reglas de publicación se validan con todas las filas del envío en el inline del curso, igual que la regla del vídeo de la SPEC 06b.
- **Sí:** la descarga del certificado no cambia: solo con matrícula vigente. Lo demás va al punto nuevo 19.
- **Sí:** `module-index` con `style` en línea `repeat(N, 1fr)`. `styles.css` no se edita y la maqueta no tiene regla para un número de módulos distinto de 6. Se pide a la maqueta (punto nuevo 20).
- **No:** aceptar 6 columnas fijas. Con 7 módulos el séptimo baja de fila y con 4 quedan huecos.
- **Sí:** el índice de la 09 se genera en el servidor, no con el JS de la maqueta. Los datos ya están en `sheet_items`.
- **Sí:** el aviso de la 08 se muestra siempre que el curso está completado y se cierra solo para esa visita, con el JS que ya existe. No guarda datos nuevos.
- **Sí:** el aviso usa la cifra ("6") y no la palabra ("seis") de la maqueta, como el resto de contadores de la SPEC 06b. Con 1 módulo, "Completaste el módulo.".
- **Sí:** bloque `before_main` en `base.html` para la barra y el aviso, que en la maqueta van fuera de `<main>`.
- **Sí:** el punto 9 entra como verificación manual con Bunny real.
- **No:** migración de datos para cursos publicados sin módulos. No hay producción.

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| Despublicar un módulo con muchos alumnos vigentes emite muchos certificados seguidos, con una llamada a S3 cada uno | Solo se procesan las matrículas sin certificado que quedan completas. Con el volumen previsto son pocas. Se hace después del commit |
| Falla S3 al emitir: el alumno queda completo y sin certificado | Queda en el log. El certificado se emite en el siguiente evento que lo revise. Reintentos en la SPEC 12 |
| Un curso se crea o se cambia fuera del admin (shell, seed) y se salta las reglas del formset | `Course.clean()` y `Module.clean()` cubren lo que pueden. El seed no toca los cursos archivados |
| El slug de un curso archivado no se puede reutilizar | Es intencionado: sus matrículas y certificados siguen apuntando a él. Se restaura en lugar de crear otro |
| `bulk_create` o `update()` sobre `Module` no emiten señales | Igual que hoy con `create_completions_for_new_module`. Se documenta en el docstring de las señales |
| El `style` en línea de `module-index` se queda cuando la maqueta añada la regla | Punto nuevo 20 de pendientes: al copiar el `styles.css` nuevo se quita |

---

## Lo que **no** está en esta spec

- Descarga del certificado con matrícula caducada o curso archivado, y lista de certificados en Mi cuenta.
- Revocación de certificados.
- Comando para revisar matrículas y emitir certificados pendientes.
- Reintentos hacia S3.
- Regla adaptable de `module-index` en `styles.css`.
- Recordar entre visitas el cierre del aviso de la 08.
- Archivo o protección del borrado de módulos y recursos, más allá del último módulo publicado.
- Migraciones de datos.

Cada uno, si llega, va en su propia spec.
