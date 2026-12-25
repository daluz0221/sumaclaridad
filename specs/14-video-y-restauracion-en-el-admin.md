# SPEC 14 — Vídeo y restauración en el admin: subida directa a Bunny y restauración sin errores 500

> **Estado:** Implementado
> **Depende de:** SPEC 06b, SPEC 09, SPEC 12, SPEC 16
> **Fecha:** 2026-12-23
> **Objetivo:** Que el administrador suba el vídeo de un módulo desde el admin sin entrar en Bunny ni copiar identificadores, y que restaurar un registro que choca con otro activo muestre el motivo en lugar de un error 500.

---

## 1. Por qué existe esta spec

Resuelve los puntos 21 y 22 de `specs/pendientes-para-afinar.md`. Van juntos porque los dos cambian la gestión del curso en el admin (reparto del 2026-12-22), y porque restaurar un recurso afecta a su vídeo en Bunny.

- **Punto 21:** el slug del módulo, la matrícula y el avance por módulo solo son únicos entre los registros activos. `Course.restore()` comprueba su slug (SPEC 09), pero los demás modelos no comprueban nada: restaurarlos puede chocar con la base de datos y dar un error 500. Tampoco se comprueba la regla de un solo vídeo publicado por módulo.
- **Punto 22:** `Resource.video_ref` es un campo de texto. Hay que subir el vídeo en el panel de Bunny, copiar su identificador y pegarlo en el admin. El contenido del cliente (SPEC 16) trae un vídeo por módulo.

Hoy `apps/media_video` solo firma la URL del reproductor. No tiene modelos ni cliente de la API de Bunny.

---

## 2. Alcance

**Dentro:**

- **Restauración con comprobación previa**, genérica para todos los modelos con borrado lógico:
  - comprueba las unicidades parciales del registro y de los que vuelven con él en cascada;
  - comprueba la regla de un solo vídeo publicado por módulo;
  - si algo choca, no se restaura nada y el admin muestra el motivo.
- **Subida de vídeo desde la página del recurso** en el admin:
  - del navegador a Bunny directamente, por TUS, con una firma que genera el servidor;
  - con barra de progreso y reintentos si se corta la conexión;
  - MP4, MOV, MKV y WebM de hasta 5 GB.
- **Estado del vídeo** en el admin (subiendo, procesando, listo o error), en la página del recurso y en la tabla de recursos del módulo.
- **Reemplazo sin corte:** el alumno sigue viendo el vídeo anterior hasta que el nuevo esté listo.
- **Borrado en Bunny** de los vídeos reemplazados y fallidos, y de los de recursos eliminados hace más de 30 días.
- **Comando `sincronizar_videos`**, que actualiza los estados y hace los borrados.
- **Aviso al alumno** cuando el módulo aún no tiene vídeo y el primero se está procesando.
- **`video_ref` oculto** en el admin.
- **Prueba con el Bunny real** antes de cerrar la spec.
- README, guía de carga del cliente y `specs/pendientes-para-afinar.md`.

**Fuera:**

- Webhook de Bunny (decisión 1).
- Cola de tareas (Celery, RQ).
- Programar `sincronizar_videos` con cron: SPEC 08, punto 17.
- Subir el vídeo desde la tabla de recursos del módulo o al crear un recurso: primero se guarda el recurso.
- Continuar una subida después de cerrar o recargar la página: se empieza de nuevo.
- Quitar el vídeo de un recurso sin reemplazarlo: se despublica o se elimina el recurso.
- Cambiar el tipo de un recurso que ya tiene vídeo: funciona como hoy, y su vídeo se conserva en Bunny.
- Restaurar un registro cuyo padre sigue eliminado: funciona como hoy.
- Subtítulos, capítulos, miniatura propia y ajustes de codificación. Se usan los de la librería de Bunny.
- Restaurar desde la ficha del registro: sigue siendo una acción del listado.
- Vídeo en inglés: el inglés está apagado.

---

## 3. Modelo de datos

### 3.1 `apps/media_video/models.py` — `Video` (nuevo)

Un registro por cada vídeo creado en Bunny desde el admin. También se crea uno cuando hay que borrar un identificador escrito a mano (3.6).

| Campo | Tipo | Notas |
| --- | --- | --- |
| `resource` | `ForeignKey(Resource, null=True, on_delete=SET_NULL, related_name='videos')` | El recurso para el que se subió. |
| `guid` | `CharField(64, unique=True)` | Identificador en Bunny. |
| `nombre_archivo` | `CharField(255, blank=True)` | Vacío si el identificador se escribió a mano. |
| `tamano` | `PositiveBigIntegerField(default=0)` | En bytes. |
| `estado` | `CharField(choices, default='subiendo')` | `subiendo`, `procesando`, `listo`, `error` o `borrado`. |
| `progreso` | `PositiveSmallIntegerField(default=0)` | Porcentaje de codificación (`encodeProgress`). |
| `ultimo_error` | `TextField(blank=True)` | Motivo del fallo del vídeo, o último error al borrarlo. |
| `subido_por` | `ForeignKey(User, null=True, on_delete=SET_NULL, related_name='+')` | |
| `creado` | `DateTimeField(auto_now_add=True)` | |
| `listo_en` | `DateTimeField(null=True, blank=True)` | |
| `borrar_desde` | `DateTimeField(null=True, blank=True, db_index=True)` | A partir de cuándo se borra en Bunny. Vacío: no se borra. |
| `borrado_en` | `DateTimeField(null=True, blank=True)` | |

- `ordering = ['-creado']`, `verbose_name` "vídeo en Bunny".
- Sin borrado lógico: es un registro técnico, como `SubidaPendiente`. Las filas `borrado` quedan como historial.
- **`Resource.video_ref` no cambia** y sigue siendo lo que ve el alumno: el vídeo listo que está en uso. Un vídeo que se sube o se procesa vive solo en `Video`.
- **Admin:** lista de solo lectura, sin añadir ni eliminar, con archivo, recurso, estado, progreso, `borrar_desde` y último error. Filtro por estado y búsqueda por `guid` y nombre de archivo.

Constantes en el mismo módulo:

| Constante | Valor |
| --- | --- |
| `VIDEO_MAX_BYTES` | 5 GB (5 × 1024³) |
| `VIDEO_EXTENSIONES` | `mp4`, `mov`, `mkv`, `webm` |
| `FIRMA_SUBIDA_TTL` | 24 horas |
| `SUBIDA_ABANDONADA` | 48 horas |
| `DIAS_RESTAURABLE` | 30 días |

### 3.2 Cliente de Bunny (`apps/media_video/bunny.py`, nuevo)

Con `urllib`, como `apps/contact/recaptcha.py`: sin dependencias nuevas y con 10 segundos de espera máxima. Un fallo de red o una respuesta inesperada lanza `ErrorBunny`; un 404, `VideoNoExiste` (subclase de `ErrorBunny`). La API key nunca aparece en el mensaje ni en el log.

| Función | Llamada |
| --- | --- |
| `crear_video(titulo)` → `guid` | `POST https://video.bunnycdn.com/library/{id}/videos` |
| `consultar_video(guid)` → `(estado, progreso)` | `GET …/videos/{guid}` |
| `borrar_video(guid)` | `DELETE …/videos/{guid}`. Un 404 cuenta como borrado. |
| `firmar_subida(guid, expira)` | Sin llamada: `SHA256(library_id + api_key + expira + guid)` en hexadecimal. |
| `esta_configurado()` | Verdadero si hay `BUNNY_LIBRARY_ID` y `BUNNY_API_KEY`. |

Las tres llamadas llevan la cabecera `AccessKey` con `BUNNY_API_KEY`.

Equivalencia del campo `status` de Bunny:

| Bunny | `Video.estado` |
| --- | --- |
| 0 (Created) | Sin cambios: `subiendo` sigue `subiendo`, y `procesando` sigue `procesando` |
| 1, 2, 3, 7, 8 (Uploaded, Processing, Transcoding, Jit…) | `procesando` |
| 4 (Finished) | `listo` |
| 5, 6 (Error, UploadFailed) | `error` |
| 404 | `error`, "El vídeo ya no existe en Bunny." |

Fuente: documentación de Bunny Stream (subida TUS, crear, consultar y borrar vídeo), consultada el 2026-12-23.

### 3.3 Subida desde la página del recurso

**Panel "Vídeo"** en `ResourceAdmin`, un campo de solo lectura (`panel_video`):

| Situación | Qué se ve |
| --- | --- |
| Recurso sin guardar | "Guarda el recurso para poder subir el vídeo." |
| El recurso guardado no es de tipo vídeo | "Solo los recursos de tipo Vídeo llevan vídeo." |
| Falta `BUNNY_LIBRARY_ID` o `BUNNY_API_KEY` | "Falta configurar Bunny (BUNNY_LIBRARY_ID y BUNNY_API_KEY)." Sin botón. |
| Listo para subir | El estado (3.4), un selector de archivo y el botón "Subir vídeo", o "Reemplazar vídeo" si ya tiene uno. |
| Subiendo | Barra con el porcentaje, "No cierres esta página hasta que termine la subida." y el botón "Cancelar". |
| Procesando | "Procesando en Bunny: 45 %. Ya puedes cerrar esta página." |

- Sin JavaScript, `<noscript>` indica que la subida lo necesita.
- La subida es independiente del botón "Guardar" del formulario.
- Al intentar cerrar la página durante la subida, el navegador pide confirmación (`beforeunload`).

**Flujo:**

1. El navegador comprueba la extensión y el tamaño, y pide la subida al servidor.
2. El servidor vuelve a comprobarlos, crea el vídeo en Bunny con el título "`<curso>` / `<módulo>` / `<recurso>`", crea el `Video` en `subiendo` y devuelve el endpoint, el `guid`, la librería, la firma y su caducidad.
3. El navegador sube el archivo a `https://video.bunnycdn.com/tusupload` con `tus-js-client`. Los reintentos ante cortes son los de la librería (`retryDelays`).
4. Al terminar, avisa al servidor y el `Video` pasa a `procesando`.
5. La página consulta el estado cada 10 segundos hasta `listo` o `error`.

Si al paso 4 no llega el aviso (página cerrada justo al terminar), el comando lo detecta por el estado de Bunny.

**Vistas**, en `ResourceAdmin.get_urls()`. Las tres son `POST` con CSRF, exigen permiso de cambio sobre el recurso y responden JSON:

| URL (bajo `/admin/catalog/resource/<id>/video/`) | Qué hace |
| --- | --- |
| `crear/` | Pasos 1 y 2. Recibe el nombre y el tamaño. |
| `<video_id>/subido/` | Paso 4. Solo sobre un `Video` de ese recurso en `subiendo`; en otro estado no cambia nada. |
| `estado/` | Consulta a Bunny los `subiendo` y `procesando` del recurso, los actualiza (3.5) y devuelve el texto del estado. |

- Un recurso eliminado o inexistente responde 404. Uno que no es de tipo vídeo, 400.
- La API key no sale nunca del servidor. La firma solo sirve para ese vídeo y caduca a las 24 horas.

**Mensajes de error:**

| Caso | Mensaje |
| --- | --- |
| Otra extensión | "Sube un vídeo MP4, MOV, MKV o WebM." |
| Más de 5 GB | "El vídeo supera los 5 GB. Expórtalo en Full HD con menos calidad." |
| Archivo vacío | "El archivo está vacío." |
| Bunny no responde al crear el vídeo | "No se pudo conectar con Bunny. Inténtalo de nuevo en unos minutos." |
| La subida se corta y se agotan los reintentos | "La subida se ha cortado. Vuelve a intentarlo." |

**Archivos:** `static/js/video_admin.js` y `static/js/vendor/tus.min.js` (`tus-js-client`, versión estable fijada, con su licencia MIT). Local, sin CDN, como las fuentes.

### 3.4 Estado en el admin

`estado_video`, columna de solo lectura en `ResourceInline` y primera línea del panel de `ResourceAdmin`:

| Situación | Texto |
| --- | --- |
| Sin `video_ref` válido (vacío o `pending://`) y sin vídeo en curso | "Sin vídeo" |
| Con `video_ref` válido | "Vídeo listo" y el enlace "Ver vídeo" (URL firmada de `build_embed_url`) |
| Último `Video` en `subiendo` | "Subiendo" |
| Último `Video` en `procesando` | "Procesando (45 %)" |
| Último `Video` en `error` | "Error: `<motivo>`. Vuelve a subirlo." |

- Si hay un vídeo en uso y otro posterior en curso o fallido, se ven los dos: "Vídeo listo · Ver vídeo · Vídeo nuevo: procesando (45 %)".
- En el inline, un enlace "Subir vídeo" o "Cambiar vídeo" lleva a la página del recurso. En una fila sin guardar: "Guarda para subir el vídeo". En una fila que no es de tipo vídeo: "—".
- `video_ref` sale de `fields` en los dos admins y de `ResourceAdminForm`, como `pdf_ref`.
- Pintar estas pantallas no llama a Bunny: leen la base de datos.

### 3.5 Cuando un vídeo queda listo (`apps/media_video/services.py`)

`actualizar_video(video)` consulta Bunny y aplica el resultado. Lo usan la vista `estado/` y el comando. Los cambios van en una transacción con el recurso y el vídeo bloqueados (`select_for_update`).

- **`listo`:**
  1. guarda `listo_en`;
  2. pone su `guid` en `Resource.video_ref`, también si el recurso está eliminado;
  3. marca para borrar el vídeo que estaba en uso y cualquier otro `Video` anterior del mismo recurso.
- **`error`:** guarda el motivo y marca el vídeo fallido para borrar. `video_ref` no se toca.
- **Fallo al consultar** (`ErrorBunny`): no cambia nada. Se reintenta en la siguiente consulta.
- Un vídeo ya marcado para borrar nunca pasa a estar en uso. Así, si se suben dos seguidos, gana el último.

**Fecha de borrado (`borrar_desde`):**

| Vídeo | Se borra |
| --- | --- |
| Fallido o abandonado | En la siguiente ejecución del comando |
| Reemplazado | Pasado `BUNNY_EMBED_TOKEN_TTL` (1 hora), para no cortar a quien tiene la página abierta |
| De un recurso eliminado | A los 30 días de eliminarlo, también si lo arrastró su módulo o su curso |

### 3.6 Comando `sincronizar_videos` (`apps/media_video/management/commands/`)

Pasos, en este orden:

1. **Estados:** `actualizar_video` sobre todos los `subiendo` y `procesando`.
2. **Abandonados:** los `subiendo` de más de 48 horas pasan a `error` con "La subida no terminó." y se marcan para borrar.
3. **Recursos eliminados** hace más de 30 días:
   - con `video_ref` válido, se vacía `video_ref` y su vídeo se marca para borrar;
   - se marcan también sus otros vídeos sin borrar.
4. **Borrados:** llama a `borrar_video` por cada `Video` con `borrar_desde` cumplido y no borrado. Si sale bien, pasa a `borrado`. Si falla, guarda el error y se reintenta en la siguiente ejecución.

- **Identificador escrito a mano** (sin fila en `Video`): al marcarlo se crea su fila, para que se borre y quede en el historial.
- **Identificador compartido:** antes de borrar, si algún recurso, activo o eliminado, sigue teniendo ese `guid` en `video_ref`, no se borra y se vacía `borrar_desde`.
- **Restauración a la vez:** el paso 3 bloquea el recurso y vuelve a comprobar que sigue eliminado.
- Dos ejecuciones a la vez no se pisan (`select_for_update(skip_locked=True)`).
- Sin `BUNNY_LIBRARY_ID` o `BUNNY_API_KEY`: escribe "Bunny sin configurar: nada que sincronizar." y termina con código 0.
- `--dry-run`: lista lo que consultaría, marcaría y borraría, sin llamar a Bunny ni cambiar nada.
- Resumen: "Listos: N. En proceso: N. Con error: N. Borrados: N. Fallos de conexión: N.".
- **Código de salida 1** si falló alguna llamada a Bunny. Un vídeo que Bunny no pudo procesar no cuenta como fallo del comando: se ve en el admin.
- Frecuencia prevista: cada 5 minutos. La programa la SPEC 08; hasta entonces se lanza a mano.

### 3.7 Lo que ve el alumno (`ModuleDetailView` y `module_detail.html`)

| Situación | Pantalla 09 |
| --- | --- |
| Hay vídeo en uso (`video_ref` válido) | El vídeo, como hoy, aunque haya otro nuevo procesándose o fallido |
| Sin vídeo en uso y con un `Video` en `procesando` | "El vídeo se está preparando. Vuelve en unos minutos." |
| Cualquier otro caso (sin vídeo, subiendo o con error) | "Este módulo todavía no tiene vídeo." |

- El aviso nuevo usa la clase `mod-empty`, como el actual. No hay diseño nuevo.
- Publicar un recurso de vídeo sin vídeo listo sigue permitido.
- La página del alumno nunca llama a la API de Bunny.

### 3.8 Restauración (`core/soft_delete.py`)

- **`OperacionNoPermitida`** pasa de `apps/catalog/models.py` a `core/soft_delete.py`. `apps.catalog.models` la sigue exportando.
- **`restore()`**, dentro de su transacción y antes de cambiar nada:
  1. reúne el registro y los hijos que volverían en la misma cascada;
  2. pide los conflictos a cada uno con `conflictos_al_restaurar()`;
  3. si hay alguno, lanza `OperacionNoPermitida` con todos los motivos y no restaura nada.
- **`conflictos_al_restaurar()`** genérico: por cada `UniqueConstraint` del modelo con la condición `deleted_at__isnull=True`, busca otro registro activo con los mismos valores.
  - Mensaje por defecto: "«`<registro>`» no se puede restaurar: ya hay otro activo con igual `<campos>` («`<otro>`»)."
  - Cada modelo puede cambiar el mensaje o añadir comprobaciones.
- **`Course`:** conserva el mensaje `SLUG_EN_USO`. Desaparece su `restore()` propio.
- **`Module`:** "Ya hay un módulo activo con el slug «`<slug>`» en este curso. Cámbialo antes de restaurar «`<título>`»."
- **`Resource`:** añade la regla de la SPEC 06b. Si es un vídeo publicado y su módulo ya tiene otro activo y publicado, usa el mensaje `VIDEO_YA_PUBLICADO`.
- **`Enrollment` y `ModuleCompletion`:** la comprobación genérica, sin código propio. Sus campos llevan `verbose_name` en español (usuario, curso, matrícula, módulo) para que el mensaje se lea bien: «ya hay otro activo con igual usuario y curso». Lleva una migración que no cambia la base de datos (decisión 20).
- **Acción "Restaurar seleccionados"** (`core/soft_delete_admin.py`):
  - muestra el motivo y sigue con los demás registros elegidos, como hoy con el curso;
  - si aun así la base de datos rechaza el cambio (otra persona creó el registro a la vez), captura `IntegrityError` y muestra "`<registro>`: no se puede restaurar porque choca con otro registro activo.".
- **`seed_suma_claridad`:** si un recurso eliminado no se puede restaurar por la regla del vídeo, lo indica y lo salta, sin crear otro.

**Aviso al eliminar:** la pantalla de confirmación de `Course`, `Module` y `Resource` añade "N vídeo(s) se borrarán de Bunny dentro de 30 días. Hasta entonces puedes restaurarlos." cuando lo que se elimina, con su cascada, tiene vídeos.

Restaurar pasados los 30 días funciona, pero el recurso vuelve sin vídeo ("Sin vídeo") y hay que subirlo de nuevo.

### 3.9 Ajustes

No hay variables nuevas. `BUNNY_API_KEY` ya existe en `core/settings.py` y `.env.example`, y ahora se usa. Se actualiza su comentario en `.env.example`: es la API key de la librería de Stream, no la de la cuenta.

---

## 4. Plan de implementación

1. **Restauración con comprobación previa.**
   - `core/soft_delete.py`, `core/soft_delete_admin.py`, `Course`, `Module`, `Resource` y el seed (3.8, sin el aviso al eliminar).
   - Tests nuevos:
     - restaurar un módulo con el slug en uso muestra el motivo en el admin, no un 500, y restaura los demás elegidos;
     - lo mismo con una matrícula y con un avance por módulo repetidos;
     - si choca un hijo de la cascada, no se restaura ni el padre ni ningún hijo, y el mensaje nombra al hijo;
     - restaurar un vídeo publicado en un módulo que ya tiene otro publicado muestra `VIDEO_YA_PUBLICADO`; sin publicar, se restaura;
     - un `IntegrityError` al restaurar se muestra como mensaje;
     - el seed avisa y no crea un segundo vídeo publicado;
     - los tests de restauración del curso (SPEC 09) siguen pasando.
2. **Modelo `Video`, cliente de Bunny y servicio.**
   - `models.py`, migración, admin de solo lectura, `bunny.py` y `actualizar_video` (3.1, 3.2, 3.5).
   - `verbose_name` en español en `Enrollment` y `ModuleCompletion`, con su migración (3.8).
   - Tests nuevos, con `urlopen` simulado:
     - la firma de subida coincide con un valor calculado a mano;
     - cada `status` de Bunny da el estado de la tabla, y un 404 al borrar cuenta como borrado;
     - la API key no aparece en el texto de `ErrorBunny`;
     - al quedar listo, `video_ref` cambia y el anterior queda marcado para dentro de una hora;
     - si falla, `video_ref` no cambia y el fallido queda marcado;
     - con dos subidas seguidas, gana la última aunque la primera termine después;
     - un fallo de conexión no cambia nada;
     - en el admin de `Video` no se puede añadir, cambiar ni eliminar.
3. **Comando `sincronizar_videos` y aviso al eliminar.**
   - Comando (3.6) y aviso en la confirmación (3.8).
   - Tests nuevos:
     - actualiza los que están en proceso;
     - una subida de más de 48 horas pasa a error y se borra;
     - el vídeo de un recurso eliminado hace 29 días se conserva y el de hace 31 se borra, también si se eliminó con su módulo o su curso;
     - un recurso restaurado antes de los 30 días conserva su vídeo;
     - un identificador escrito a mano se borra y queda en el historial;
     - un identificador que usa otro recurso no se borra;
     - un fallo al borrar se reintenta en la siguiente ejecución y el comando termina con código 1;
     - `--dry-run` no llama a Bunny ni cambia nada;
     - sin configuración termina con código 0;
     - la confirmación de eliminar muestra el aviso con el número de vídeos, y no lo muestra si no hay.
4. **Subida desde el admin.**
   - Vistas, panel, `estado_video`, `video_ref` fuera de los formularios, `video_admin.js` y `tus.min.js` (3.3, 3.4).
   - Tests nuevos:
     - `crear/` devuelve la firma y crea el `Video`, y la respuesta no contiene la API key;
     - se rechazan, con su mensaje y sin llamar a Bunny, otra extensión, un archivo vacío y uno de más de 5 GB;
     - si Bunny falla al crear, se muestra el mensaje y no queda ningún `Video`;
     - un usuario sin permiso, un alumno y una petición sin CSRF se rechazan;
     - un recurso eliminado responde 404 y uno de tipo PDF, 400;
     - `subido/` no acepta el vídeo de otro recurso;
     - cada situación del panel y de `estado_video` muestra su texto;
     - `video_ref` no aparece en la página del recurso ni en el inline, y guardar el formulario no lo cambia;
     - los tests actuales que envían `video_ref` se adaptan.
   - Revisión en el navegador del panel, con Bunny simulado o real.
   - Si `BUNNY_API_KEY` ya está en el `.env`, se prueba aquí una subida corta para detectar pronto un problema de conexión con Bunny.
5. **Pantalla del alumno.**
   - `ModuleDetailView` y `module_detail.html` (3.7).
   - Tests nuevos: cada fila de la tabla de 3.7, y que la página no llama a Bunny.
6. **README, guía de carga y pendientes.**
   - README:
     - sección nueva "Vídeo": subida, límites, estados, reemplazo, borrado a los 30 días y comando `sincronizar_videos` (frecuencia, `--dry-run`, código de salida);
     - "Borrado lógico": qué pasa cuando una restauración choca.
   - `documentos/cliente/guia-de-carga.md`: el dato 3.5 se sube en la página del recurso, y se quita la nota sobre copiar el identificador.
   - `.env.example`: comentario de `BUNNY_API_KEY` (3.9).
   - `specs/pendientes-para-afinar.md`:
     - puntos 21 y 22 resueltos en la SPEC 14, y la fila de la SPEC 14 fuera de "Specs por escribir";
     - punto 17 (SPEC 08): programar `sincronizar_videos` cada 5 minutos y vigilar su código de salida, y fijar `BUNNY_API_KEY`.
7. **Prueba con el Bunny real.** Obligatoria para cerrar la spec.
   - El usuario pone `BUNNY_API_KEY` en su `.env`. No se escribe en el chat ni en el repositorio.
   - Con un vídeo corto de prueba, en un recurso de prueba:
     1. subirlo desde el admin y ver el progreso, el procesado y "Vídeo listo";
     2. verlo como alumno en la pantalla 09;
     3. cortar la red durante una subida y comprobar que continúa al volver;
     4. reemplazarlo y comprobar que el alumno ve el anterior hasta que el nuevo está listo;
     5. adelantar `borrar_desde`, lanzar el comando y comprobar en el panel de Bunny que el anterior ya no está;
     6. eliminar el recurso, simular los 31 días en la base de datos, lanzar el comando y comprobar el borrado.
   - El resultado se anota en este paso.
   - **Resultado (2026-12-24):**
     - Prueba 1: el vídeo real (514 MB) se subió desde el admin sin errores de CORS y quedó en "Vídeo listo".
     - Prueba 2: el alumno lo reproduce en el ordenador y en un teléfono Android real, con los controles.
     - La librería de Bunny solo muestra el reproductor en sus dominios permitidos (403 en los demás). Hay que añadir el de producción antes de publicar; anotado en el README.
     - Fallo encontrado y corregido: "Ver vídeo" del admin daba 403, porque Django manda `Referrer-Policy: same-origin`. El enlace lleva ahora su propio `referrerpolicy`, con test.
     - El modo móvil de las herramientas de Chrome encoge cualquier iframe. No sirve para revisar el reproductor: se comprueba en un teléfono.
     - Prueba 3: con la red cortada a mitad de una subida de 1,25 GB, continuó al volver y terminó bien.
     - Prueba 4: al quedar listo, el alumno vio el vídeo nuevo al recargar. El anterior quedó programado para borrarse una hora después. Que el alumno siga viendo el anterior durante el procesado está comprobado solo con tests automáticos.
     - Prueba 5: con `borrar_desde` adelantado, el comando borró de Bunny solo el vídeo reemplazado. Una segunda ejecución no borró nada.
     - Prueba 6: con el recurso eliminado hace 0 y 29 días, la simulación no borra nada; a los 31 días, solo su vídeo. El usuario ya lo había borrado a mano en el panel, así que el comando real comprobó el caso "ya no existe en Bunny": lo dio por borrado, sin errores, y vació `video_ref`. El borrado real en Bunny es el de la prueba 5.

---

## 5. Criterios de aceptación

- [x] `docker compose exec web python manage.py test` pasa sin fallos.
- [x] `makemigrations --check` no detecta cambios pendientes.
- [x] Restaurar un módulo, una matrícula o un avance que choca con otro activo muestra el motivo en el admin, sin error 500.
- [x] Si choca un hijo de la cascada, no se restaura nada.
- [x] Restaurar un vídeo publicado no deja dos vídeos publicados en el módulo.
- [x] Desde la página de un recurso de vídeo se sube un archivo a Bunny con barra de progreso, sin que el archivo pase por Django.
- [x] Se rechazan con su mensaje los archivos de otro formato y los de más de 5 GB.
- [x] La API key de Bunny no aparece en ninguna respuesta, en el HTML ni en los logs.
- [x] El admin muestra el estado del vídeo en la página del recurso y en la tabla del módulo, y `video_ref` no se ve.
- [x] Cuando el vídeo queda listo, el alumno lo ve sin que nadie edite el recurso.
- [x] Al reemplazar un vídeo, el alumno ve el anterior hasta que el nuevo está listo. Si el nuevo falla, el anterior se queda.
- [x] Sin vídeo en uso y con uno procesándose, el alumno ve "El vídeo se está preparando. Vuelve en unos minutos.".
- [x] `sincronizar_videos` borra en Bunny los vídeos reemplazados, fallidos y abandonados, y los de recursos eliminados hace más de 30 días.
- [x] Un recurso restaurado antes de 30 días conserva su vídeo.
- [x] No se borra en Bunny un vídeo que usa otro recurso.
- [x] La confirmación de eliminar avisa de los vídeos que se borrarán de Bunny.
- [x] Los identificadores escritos a mano y los `pending://` siguen funcionando.
- [x] Sin `BUNNY_API_KEY`, el admin funciona y el panel indica qué falta.
- [x] La prueba con el Bunny real está hecha y anotada en el paso 7.
- [x] README, guía de carga y `specs/pendientes-para-afinar.md` están actualizados.

---

## 6. Decisiones

1. **Sí:** consultar el estado a Bunny desde el admin y con un comando (decisión del usuario). Funciona en local y sigue el patrón de `avisar_caducidad` y `reintentar_subidas_s3`. **No** webhook: no llega a localhost y necesita configuración en el panel de Bunny.
2. **Sí:** subida directa del navegador a Bunny. Un vídeo de varios GB no cabe en una petición normal de Django, y así no hace falta una cola de tareas.
3. **Sí:** publicar un recurso con el vídeo sin terminar está permitido, y el alumno ve un aviso (decisión del usuario). Nadie tiene que volver más tarde a publicar.
4. **Sí:** los vídeos reemplazados y los de recursos eliminados se borran en Bunny (decisión del usuario). Es un criterio distinto del de los PDF e imágenes de la SPEC 12, que se conservan.
5. **Sí:** 30 días de margen para los recursos eliminados (decisión del usuario). El borrado en Bunny no se puede deshacer, y eliminar un curso arrastra todos sus vídeos.
6. **Sí:** el vídeo anterior sigue en uso hasta que el nuevo esté listo (decisión del usuario).
7. **Sí:** una hora de margen antes de borrar el reemplazado. Es lo que dura la URL firmada: pasado ese tiempo, nadie puede empezar a verlo desde una página ya abierta.
8. **Sí:** todos los borrados los hace el comando. Hay un solo sitio que borra, y un fallo de Bunny se reintenta solo.
9. **Sí:** subir solo desde la página del recurso guardado (decisión del usuario). En la tabla del módulo, las filas nuevas todavía no existen.
10. **Sí:** `video_ref` oculto (decisión del usuario), como `pdf_ref` en la SPEC 12. Ya no se puede pegar un identificador a mano.
11. **Sí:** modelo `Video` aparte, en lugar de más campos en `Resource`. Hacen falta dos vídeos a la vez durante un reemplazo, y un registro de lo que queda por borrar.
12. **Sí:** 5 GB como máximo. El usuario pidió una recomendación para vídeos Full HD de 25 a 30 minutos: pesan 2 o 3 GB en una exportación normal (8-12 Mbps) y unos 4,5 GB en una muy pesada (20 Mbps).
13. **Sí:** MP4, MOV, MKV y WebM. Al cliente se le pide MP4 (SPEC 16); los demás cubren exportaciones habituales y Bunny los acepta.
14. **Sí:** `tus-js-client` como archivo local. Es la librería que recomienda Bunny para el navegador, y escribir el protocolo a mano no aporta nada.
15. **Sí:** comprobación genérica al restaurar, a partir de las `UniqueConstraint` del modelo. Una restricción nueva queda cubierta sin escribir código.
16. **Sí:** si un hijo choca, no se restaura nada (decisión del usuario). Un curso restaurado a medias puede pasar desapercibido.
17. **Sí:** la regla de un solo vídeo publicado se comprueba también al restaurar (decisión del usuario).
18. **Sí:** prueba con Bunny real como último paso obligatorio (decisión del usuario).
19. **No:** continuar una subida tras cerrar la página. Obliga a guardar el estado en el navegador y a pedir el mismo archivo otra vez.
20. **Sí:** `verbose_name` en español en los campos de `Enrollment` y `ModuleCompletion` (decisión del usuario, 2026-12-24, al revisar el paso 1). El mensaje de restauración mostraba «user y course». También cambian las etiquetas de esos campos en el admin.

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| Nadie programa el comando: los vídeos subidos con la página cerrada no pasan a "listo" y nada se borra. | Abrir la página del recurso también actualiza su estado. El README y el punto 17 lo piden a la SPEC 08. |
| La documentación de Bunny no detalla el CORS de la subida TUS. | Bunny recomienda `tus-js-client` en el navegador, así que se espera que funcione. Se prueba en el paso 4 si ya está la clave y, si no, en el paso 7. |
| Un vídeo se borra en Bunny por error y no se puede recuperar. | 30 días de margen, aviso al eliminar, comprobación de que ningún otro recurso lo usa y los originales en la carpeta de Drive del cliente. |
| La base de datos se restaura desde una copia antigua y `video_ref` apunta a un vídeo ya borrado. | El alumno vería el error del reproductor. Se vuelve a subir el vídeo original. |
| La conexión del administrador es lenta y la subida dura más de 24 horas. | A 2 Mbps, 5 GB tardan unas 6 horas. Si la firma caduca, se vuelve a subir. |
| Bunny crea el vídeo, pero la respuesta no llega o falla el guardado local. | Queda un vídeo vacío en Bunny que la plataforma no conoce. No ocupa espacio y se puede borrar a mano en su panel. |
| Un archivo con extensión de vídeo no lo es. | Django no ve el contenido. Bunny lo rechaza al procesarlo, el estado pasa a "Error" y se borra. |
| El alumno está viendo el vídeo anterior cuando se borra. | Una hora de margen (decisión 7). Si aun así se corta, recargar la página muestra el nuevo. |
| La misma librería de Bunny se usa en local y en producción. | El comando solo borra vídeos que conoce su propia base de datos. Si se copia la base de datos de producción a local, no hay que lanzar allí el comando con la clave real. El README lo advierte y recomienda una librería por entorno. |

---

## Lo que **no** está en esta spec

- Webhook de Bunny y cola de tareas.
- Programar `sincronizar_videos` en producción (SPEC 08, punto 17).
- Subir vídeos desde la tabla del módulo o continuar una subida tras cerrar la página.
- Quitar un vídeo sin reemplazarlo.
- Subtítulos, capítulos, miniaturas y ajustes de codificación.
- Restaurar un registro cuyo padre sigue eliminado.
- Borrar de S3 los PDF e imágenes anteriores (se conservan, SPEC 12).
