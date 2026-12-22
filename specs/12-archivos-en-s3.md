# SPEC 12 — Archivos en S3: reintentos, PDF de módulo desde el admin e imágenes administrables

> **Estado:** Implementado
> **Depende de:** SPEC 02, SPEC 05, SPEC 06b, SPEC 09
> **Fecha:** 2026-12-21
> **Objetivo:** Que los PDF de módulo y todas las imágenes de la web se suban desde el admin y se guarden en S3 (las imágenes, convertidas a WebP y con URL pública), y que cualquier guardado en S3 que falle quede en una copia local que se sirve mientras tanto y se reintenta hasta subirla.

---

## 1. Por qué existe esta spec

Resuelve los puntos 1, 6 y 11 de `specs/pendientes-para-afinar.md`. Van juntos porque comparten la capa de guardado y los reintentos (acordado con el usuario el 2026-12-21).

- **Punto 1:** si S3 falla al guardar (red, credenciales caducadas, caída del servicio), `save_private` (`apps/documents/storage.py`) lanza la excepción y no hay reintento. Un certificado que falla al guardarse no se emite.
- **Punto 6:** las cuatro imágenes administrables (`Course.image`, y `hero_imagen`, `curso_imagen` y `cierre_imagen` de `HomePage`) se guardan en `media/public/` y solo se sirven con `DEBUG=True` (`core/media.py`). En producción no se verían.
- **Punto 11:** `Resource.pdf_ref` es un campo de texto. Para publicar un PDF hay que copiarlo a mano a S3 y escribir la key en el admin, y nada comprueba que el archivo exista ni que sea un PDF.

Revisado el 2026-12-21: en `templates/` y `static/` no hay imágenes de contenido fijas. Los `url()` de `styles.css` son SVG decorativos de la maqueta y quedan fuera de la regla (punto 6).

---

## 2. Alcance

**Dentro:**

- **Reintentos hacia S3** para todo lo que se guarda de forma permanente: certificados, PDF de módulo e imágenes.
  - Si S3 falla, el archivo se guarda en una copia local (también con `DEBUG=False`) y queda registrado como subida pendiente.
  - Mientras está pendiente, se sirve desde la copia local: el alumno y el visitante no notan nada.
  - Un comando, `reintentar_subidas_s3`, lo reintenta hasta 20 veces. Si lo logra, borra la copia local.
  - El admin ve las subidas pendientes y puede reintentarlas a mano.
- **Copia temporal con marca de agua:** si S3 falla al guardarla, el PDF marcado se entrega directamente en la respuesta, sin reintento.
- **PDF de módulo desde el admin**, en el inline de recursos del módulo y en la página de `Resource`:
  - subida con validación del contenido (cabecera `%PDF-`, se abre con `pypdf`, sin contraseña, máximo 20 MB);
  - key única generada por el sistema; `pdf_ref` queda oculto;
  - estado del PDF y enlace "Ver PDF" en el admin.
- **Imágenes en S3** con `django-storages`:
  - mismo bucket que los PDF, con el prefijo `public/` de lectura pública y URL directa;
  - al subirlas, se convierten a WebP (lado mayor de 2000 px como mucho, calidad 82), y se aceptan JPG, PNG y WebP de hasta 10 MB.
- README y `specs/pendientes-para-afinar.md`.

**Fuera:**

- Programar `reintentar_subidas_s3` con cron, el volumen persistente de `media/`, la política del bucket y CloudFront en producción (SPEC 08; se anotan en el punto 17).
- Pasar a S3 las imágenes ya subidas en local: se vuelven a subir a mano desde el admin (decisión 12).
- Borrar de S3 los archivos anteriores al reemplazar un PDF o una imagen, o al borrar un recurso.
- Subida de vídeo a Bunny (punto 22, spec propia).
- Cola de tareas (Celery, RQ).
- Aviso por correo cuando se agotan los reintentos.
- Exigir archivo a un recurso PDF publicado: sigue permitido guardarlo sin archivo, como hoy.

---

## 3. Modelo de datos

### 3.1 `apps/documents/models.py` — `SubidaPendiente` (nuevo)

Un registro por cada archivo que no se pudo guardar en S3. Sirve igual para certificados, PDF de módulo e imágenes.

| Campo | Tipo | Notas |
| --- | --- | --- |
| `key` | `CharField(512, unique=True)` | La key en S3. Es también la ruta relativa de la copia local. |
| `destino` | `CharField(choices)` | `privado` (PDF: certificados y de módulo) o `publico` (imágenes). Decide la carpeta local y los parámetros de subida. |
| `content_type` | `CharField(100)` | `application/pdf` o `image/webp`. |
| `estado` | `CharField(choices, default='pendiente')` | `pendiente`, `agotada` o `subida`. |
| `intentos` | `PositiveSmallIntegerField(default=0)` | Reintentos hechos. El fallo original no cuenta. |
| `ultimo_error` | `TextField(blank=True)` | Texto de la última excepción. |
| `creada` | `DateTimeField(auto_now_add=True)` | |
| `ultimo_intento` | `DateTimeField(null=True, blank=True)` | |
| `subida_en` | `DateTimeField(null=True, blank=True)` | Cuándo se subió por fin. |

- Constante `MAX_INTENTOS = 20` en el mismo módulo.
- `ordering = ['-creada']`, `verbose_name` "subida pendiente a S3".
- Método de clase `esta_pendiente(key)`: verdadero si existe con estado `pendiente` o `agotada`.
- Las filas en estado `subida` se conservan como historial.
- Sin borrado lógico. Es un registro técnico.

**Copia local:**

| Destino | Ruta | La sirve |
| --- | --- | --- |
| `privado` | `PRIVATE_STORAGE_ROOT / key` (`media/private/…`) | Las vistas de descarga, que comprueban la matrícula. |
| `publico` | `MEDIA_ROOT / key` (`media/public/…`) | `serve_public_media` (3.6). |

Son las mismas rutas que el modo local de la SPEC 02.

**Admin (`apps/documents/admin.py`):**

- Lista con key, destino, estado, intentos, último intento y último error (recortado). Filtros por estado y destino. Búsqueda por key.
- Todos los campos son de solo lectura. No se pueden añadir.
- Solo se pueden eliminar las filas en estado `subida`. Borrar una `pendiente` o `agotada` dejaría la referencia sin archivo.
- Acción "Reintentar ahora" sobre las `pendiente` y `agotada` seleccionadas. Hace un intento en el momento:
  - si sale bien, pasa a `subida` y se borra la copia local;
  - si falla, vuelve a `pendiente` con `intentos` a 0 (un ciclo nuevo de 20) y guarda el error.

### 3.2 Guardado privado (`apps/documents/storage.py`)

Con bucket configurado:

- **`save_private(key, data, content_type)`:**
  - Intenta `put_object` como hoy.
  - Ante `botocore.exceptions.BotoCoreError` o `ClientError`, escribe la copia local, crea o actualiza (`update_or_create` por key) la `SubidaPendiente` con `destino='privado'` y estado `pendiente`, escribe un WARNING en el log y devuelve la key.
  - Si también falla la escritura local, la excepción sube como hasta ahora.
- **`read_private(key)`:** si `SubidaPendiente.esta_pendiente(key)`, lee la copia local; si no, `get_object` como hoy.
- **`subir_pendiente(subida)` (nuevo):** un intento de subida a partir de la copia local.
  - `privado`: `put_object` con `ServerSideEncryption='AES256'`.
  - `publico`: con los mismos parámetros que el almacenamiento de imágenes (3.3).
  - Si sale bien, pasa a `subida`, guarda `subida_en` y borra la copia local después de guardar el estado.
  - Si falla, guarda `ultimo_error` y relanza la excepción.
  - Si falta la copia local, pasa a `agotada` con el error "Falta la copia local.".
  - Lo usan el comando y la acción del admin.

Sin bucket (modo local, solo con `DEBUG=True`), todo sigue como en la SPEC 02. No se crean subidas pendientes.

`core/settings.py` mantiene la regla de la SPEC 02: con `DEBUG=False`, sin `AWS_S3_BUCKET` no arranca. La copia local en producción solo existe como respaldo de un fallo.

### 3.3 Imágenes públicas (`core/storages.py`)

- Dependencia nueva: `django-storages[s3]`, con la versión fijada en `requirements.txt`.
- `ImagenesPublicasStorage(S3Storage)`:
  - bucket `AWS_S3_BUCKET` y región `AWS_S3_REGION`;
  - `querystring_auth=False` (URL directa, sin firma), `default_acl=None` (la lectura pública la da la política del bucket) y `file_overwrite=False`;
  - `custom_domain = AWS_S3_CUSTOM_DOMAIN` (ajuste nuevo, vacío por defecto; ahí irá CloudFront en la SPEC 08);
  - `object_parameters = {'CacheControl': 'public, max-age=31536000'}`: un nombre nunca se reutiliza.
  - **`_save(name, content)`:** intenta `super()._save`. Ante un error de S3, escribe la copia en `MEDIA_ROOT / name`, crea la `SubidaPendiente` con `destino='publico'` y `content_type='image/webp'`, escribe un WARNING en el log y devuelve `name`.
  - **`url(name)`:** si `SubidaPendiente.esta_pendiente(name)`, devuelve `MEDIA_URL + name` (servida desde la copia local); si no, la URL de S3. Hace una consulta por imagen, sin caché (decisión 11).
- **`STORAGES['default']`** en `core/settings.py`:
  - con `AWS_S3_BUCKET`, `core.storages.ImagenesPublicasStorage`;
  - sin él, `FileSystemStorage` como hoy.
  - `staticfiles` no cambia.
- **Keys:** las de los `upload_to` actuales (`public/courses/`, `public/home/`), sin `location`. Todas empiezan por `public/`, que es el prefijo con lectura pública. Los PDF nunca usan este almacenamiento.
- Los modelos no cambian. Si `makemigrations` genera una migración por el cambio de almacenamiento, se incluye.

### 3.4 Conversión a WebP (`apps/documents/imagenes.py`)

Campo de formulario `ImagenWebPField(forms.ImageField)`. En el admin se aplica con `formfield_overrides = {models.ImageField: {'form_class': ImagenWebPField}}` en `CourseAdmin` y `HomePageAdmin`.

Al limpiar el archivo:

1. Si pesa más de 10 MB → error "La imagen supera los 10 MB.".
2. Se abre con Pillow. Si el formato no es JPEG, PNG ni WEBP → error "Sube una imagen JPG, PNG o WebP.".
3. `ImageOps.exif_transpose` para respetar la orientación de la foto.
4. Si el lado mayor supera 2000 px, se reduce con `thumbnail((2000, 2000))`. Nunca se amplía.
5. Se guarda en WEBP con calidad 82. Si la imagen tiene transparencia, se conserva. Un WebP animado se queda en su primer fotograma.
6. Se devuelve un `ContentFile` llamado `<nombre-original-en-slug>.webp`. Solo se guarda el WebP.

Solo afecta a las imágenes que se suban desde ahora.

### 3.5 PDF de módulo desde el admin (`apps/catalog/admin.py`, `apps/catalog/forms.py`)

`ResourceAdminForm` (nuevo), usado por `ResourceInline` y por `ResourceAdmin`:

- **Campo `archivo_pdf`** (`forms.FileField(required=False)`, etiqueta "Archivo PDF") en lugar de `pdf_ref`. `pdf_ref` sale de `fields` de los dos admins: el administrador no lo ve ni lo escribe.
- **Validación (`clean_archivo_pdf`, y `clean` para el tipo):**

  | Caso | Mensaje |
  | --- | --- |
  | Archivo en un recurso que no es de tipo PDF | "Solo los recursos de tipo PDF llevan archivo." |
  | Más de 20 MB | "El PDF supera los 20 MB." |
  | No empieza por `%PDF-`, o `pypdf.PdfReader` no lo abre o no tiene páginas | "El archivo no es un PDF válido." |
  | `reader.is_encrypted` | "El PDF tiene contraseña. Súbelo sin contraseña para poder ponerle la marca de agua." |

  Si hay un error, no se guarda nada.
- **Guardado** (en `save` del formulario, cuando ya se conoce el módulo):
  - key: `pdfs/<slug-curso>/<slug-modulo>/<uuid4 hex>-<nombre-original-en-slug>.pdf`;
  - `save_private(key, datos)`, que sube a S3 o deja la copia local pendiente (3.2);
  - `pdf_ref = key`.
  - Al reemplazar el PDF, el archivo anterior se conserva (decisión 9).
- **Columna de solo lectura `estado_pdf`** (en el inline y en la página de `Resource`):
  - "Sin PDF" si `pdf_ref` está vacío o empieza por `pending://`;
  - "PDF subido" en otro caso, y "PDF subido (pendiente de subir a S3)" si `SubidaPendiente.esta_pendiente(pdf_ref)`;
  - enlace "Ver PDF" a `curso:pdf_download` (el staff ya entra sin matrícula) cuando hay PDF y el recurso está guardado.
- **Valores existentes:** las keys escritas a mano y los `pending://` siguen funcionando igual. El seed no cambia.

### 3.6 Entrega de archivos

- **`serve_public_media` (`core/media.py`)** en `/media/public/<path>`:
  - con `DEBUG=True`, igual que hoy;
  - con `DEBUG=False`, sirve el archivo solo si `public/<path>` tiene una `SubidaPendiente` `pendiente` o `agotada` con `destino='publico'`; si no, 404.
- **`entregar_certificado` (`apps/documents/services.py`):** con bucket, si la key está pendiente, entrega `FileResponse` desde la copia local en lugar de la URL prefirmada. El límite de 24 horas no cambia.
- **`PdfDownloadView`:**
  - el PDF base se lee con `read_private`, que ya mira la copia local (3.2);
  - si `store_watermarked_pdf` falla con un error de S3, el PDF marcado se entrega en la propia respuesta (`_pdf_attachment`), con un WARNING en el log y sin subida pendiente;
  - `issue_watermarked_download` se parte para que la vista pueda capturar ese fallo.

### 3.7 Comando `reintentar_subidas_s3` (`apps/documents/management/commands/`)

- Sin `AWS_S3_BUCKET`: escribe "Sin bucket configurado: nada que reintentar." y termina con código 0.
- Recorre las `pendiente` por `creada`. Cada una se bloquea con `select_for_update(skip_locked=True)` dentro de su transacción, para que dos ejecuciones a la vez no la suban dos veces.
- Por cada una: `intentos += 1`, `ultimo_intento = ahora` y `subir_pendiente`.
  - Si sale bien: `subida` y copia local borrada.
  - Si falla y `intentos >= MAX_INTENTOS`: pasa a `agotada` y se escribe un ERROR en el log con la key.
  - Si falla con menos intentos: sigue en `pendiente`.
- Las `agotada` no se reintentan solas. Solo con la acción del admin.
- `--dry-run`: lista las pendientes sin subir ni cambiar nada.
- Resumen final: "Subidas: N. Fallidas: N. Agotadas: N.".
- **Código de salida 1** si algún intento falló en esta ejecución o si existe alguna `agotada`; 0 en otro caso. Mismo criterio que `avisar_caducidad`, para que la monitorización de la SPEC 08 lo detecte.
- Frecuencia prevista: cada 15 minutos (20 intentos ≈ 5 horas). La programa la SPEC 08; hasta entonces se lanza a mano.

### 3.8 Ajustes nuevos

| Ajuste | Por defecto | Notas |
| --- | --- | --- |
| `AWS_S3_CUSTOM_DOMAIN` | vacío | Dominio para las imágenes públicas (CloudFront). Vacío: URL directa del bucket. |

Se añade a `.env.example`.

---

## 4. Plan de implementación

1. **Modelo `SubidaPendiente` y admin.**
   - Modelo (3.1), migración, admin con la acción "Reintentar ahora" (de momento, solo para `privado`).
   - Tests nuevos:
     - `esta_pendiente` es verdadero con `pendiente` y `agotada`, y falso con `subida` o sin fila;
     - el admin no permite añadir, ni eliminar una `pendiente`;
     - solo los campos de la tabla, todos de solo lectura.
2. **Respaldo y reintentos de los PDF privados.**
   - `save_private`, `read_private` y `subir_pendiente` (3.2).
   - Comando `reintentar_subidas_s3` (3.7).
   - Tests nuevos, con `s3_client` simulado (`unittest.mock`):
     - si `put_object` lanza `ClientError`, el archivo queda en `media/private/<key>`, se crea la subida pendiente y `save_private` devuelve la key;
     - un certificado se emite aunque S3 falle, y se descarga desde la copia local;
     - `read_private` lee la copia local de una key pendiente;
     - el comando sube la pendiente, la marca `subida` y borra la copia local;
     - al vigésimo fallo pasa a `agotada` y el comando termina con código 1;
     - sin bucket, el comando termina con código 0 sin hacer nada;
     - `--dry-run` no cambia nada;
     - una `agotada` no se reintenta sola;
     - la acción del admin sube una `agotada`, y si falla la deja `pendiente` con 0 intentos;
     - si falta la copia local, la subida pasa a `agotada`.
3. **Entrega con S3 caído.**
   - `entregar_certificado` y `PdfDownloadView` (3.6).
   - Tests nuevos:
     - un certificado pendiente se entrega como archivo, no como redirección, y respeta el límite de 24 horas;
     - si falla la copia con marca de agua, el alumno recibe el PDF marcado en la respuesta y no se crea subida pendiente.
4. **PDF de módulo desde el admin.**
   - `ResourceAdminForm`, `estado_pdf` y `pdf_ref` fuera de `fields` en `ResourceInline` y `ResourceAdmin` (3.5).
   - Tests nuevos:
     - subir un PDF válido en la página del recurso y en el inline del módulo rellena `pdf_ref` con `pdfs/<curso>/<modulo>/<uuid>-<nombre>.pdf` y guarda el archivo;
     - se rechazan, sin guardar nada y con su mensaje, un archivo que empieza por `%PDF-` pero está dañado, un archivo que no es PDF con extensión `.pdf`, un PDF con contraseña y uno de más de 20 MB;
     - se rechaza un archivo en un recurso de tipo texto o vídeo;
     - reemplazar el PDF genera una key nueva y el archivo anterior sigue existiendo;
     - un recurso PDF publicado sin archivo se guarda;
     - `estado_pdf` muestra "Sin PDF" para `pending://`, "PDF subido" para una key escrita a mano y la marca de pendiente cuando corresponde;
     - el alumno descarga con marca de agua el PDF recién subido.
5. **Imágenes en S3 y WebP.**
   - `django-storages[s3]` en `requirements.txt`, `core/storages.py`, `STORAGES` y `AWS_S3_CUSTOM_DOMAIN` (3.3, 3.8).
   - `ImagenWebPField` y `formfield_overrides` en `CourseAdmin` y `HomePageAdmin` (3.4).
   - `serve_public_media` con las imágenes pendientes (3.6); `subir_pendiente` y la acción del admin, también para `publico`.
   - Tests nuevos:
     - una JPG de 3000 × 2000 se guarda como `.webp` de 2000 × 1333;
     - una PNG pequeña con transparencia se guarda como WebP sin ampliarse y con transparencia;
     - se rechazan un GIF, un archivo que no es imagen y uno de más de 10 MB;
     - la orientación EXIF se respeta;
     - con bucket (S3 simulado), la URL de una imagen es la de S3, sin firma;
     - si S3 falla, la imagen queda en `media/public/…`, con su subida pendiente, y su URL es `/media/public/…`;
     - con `DEBUG=False`, `/media/public/…` sirve una imagen pendiente y responde 404 para una no pendiente;
     - el comando sube una imagen pendiente con `image/webp` y borra la copia local;
     - sin bucket, las imágenes se guardan en `media/public/` como hoy.
6. **README y pendientes.**
   - README:
     - "PDFs y certificados sin S3 (modo local)" y "Imágenes del curso (modo local)" pasan a una sección "Archivos y S3": modo local, imágenes en `public/` con WebP, PDF de módulo desde el admin, subidas pendientes, el comando `reintentar_subidas_s3` (frecuencia, códigos de salida, `--dry-run`) y la acción "Reintentar ahora";
     - qué necesita el bucket: política de lectura pública solo para `public/*` y "Block Public Access" ajustado para permitirla;
     - las imágenes subidas antes de esta spec se vuelven a subir a mano;
     - la sección "Página de inicio" deja de decir que las imágenes solo se sirven con `DEBUG=True`.
   - `specs/pendientes-para-afinar.md`:
     - puntos 1, 6 y 11: resueltos en la SPEC 12, con un resumen;
     - punto 17 (SPEC 08), en "Además": programar `reintentar_subidas_s3` cada 15 minutos y vigilar su código de salida; volumen persistente para `media/` (copias locales de respaldo); política del bucket para `public/*`; `AWS_S3_CUSTOM_DOMAIN` si se usa CloudFront; que Caddy acepte peticiones de al menos 20 MB;
     - punto 22: la SPEC 12 sube a través de Django, así que no hay un patrón de subida directa que compartir.

---

## 5. Criterios de aceptación

- [x] `docker compose exec web python manage.py test` pasa sin fallos.
- [x] `makemigrations --check` no detecta cambios pendientes.
- [x] Con S3 caído, un alumno que aprueba el último módulo recibe su certificado y lo descarga.
- [x] Con S3 caído, un administrador sube un PDF de módulo o una imagen, se guarda y el admin indica que está pendiente de subir a S3.
- [x] Mientras un archivo está pendiente, el alumno descarga el PDF y el visitante ve la imagen, servidos desde la copia local.
- [x] `reintentar_subidas_s3` sube las pendientes, las marca como subidas y borra sus copias locales.
- [x] Tras 20 intentos fallidos, la subida queda "agotada", sale un ERROR en el log y el comando termina con código 1.
- [x] La acción "Reintentar ahora" del admin sube una subida pendiente o agotada.
- [x] Si falla la copia temporal con marca de agua, el alumno recibe el PDF igualmente.
- [x] En el admin, un recurso de tipo PDF tiene un campo para subir el archivo, en el inline del módulo y en su propia página, y `pdf_ref` no se ve.
- [x] Un archivo que no es un PDF válido, uno con contraseña o uno de más de 20 MB se rechaza con su mensaje, y no se guarda nada.
- [x] Cada PDF subido recibe una key única. Reemplazarlo no borra el anterior.
- [x] Los `pdf_ref` escritos a mano y los `pending://` siguen funcionando.
- [x] Las imágenes del curso y de la Home se guardan en S3 bajo `public/`, como WebP de 2000 px como mucho, y se ven con `DEBUG=False`.
- [x] Una imagen que no es JPG, PNG ni WebP, o de más de 10 MB, se rechaza con su mensaje.
- [x] Sin `AWS_S3_BUCKET` y con `DEBUG=True`, todo funciona en local como antes.
- [x] El README explica el almacenamiento, el comando, la acción del admin y la configuración del bucket.
- [x] `specs/pendientes-para-afinar.md` marca los puntos 1, 6 y 11 como resueltos y amplía los puntos 17 y 22.

---

## 6. Decisiones

1. **Sí:** una sola spec para los puntos 1, 6 y 11 (decisión del usuario). Comparten la capa de guardado y los reintentos.
2. **Sí:** reintentos con un comando programado con cron, sin cola de tareas. Es el patrón de `avisar_caducidad` y no añade Redis ni workers.
3. **Sí:** un modelo genérico `SubidaPendiente` en lugar de un estado en cada modelo. Una sola lógica para los tres tipos de archivo, y un solo sitio en el admin.
4. **Sí:** copia local en producción solo como respaldo de un fallo de S3, y se borra al subirla (decisión del usuario). La regla de la SPEC 02 sigue para el arranque: sin bucket, `DEBUG=False` no arranca.
5. **Sí:** hasta 20 reintentos y luego "agotada", con ERROR en el log y código de salida 1. Sin correo: la alerta llega con la monitorización de la SPEC 08.
6. **Sí:** las subidas del admin usan el mismo respaldo que los certificados (requisito del punto 11), en lugar de mostrar un error.
7. **Sí:** mientras un archivo está pendiente, se sirve desde la copia local. El alumno no nota la caída de S3.
8. **Sí:** la copia temporal con marca de agua no se reintenta. Si S3 falla, se entrega en la respuesta: es temporal y ya está en memoria.
9. **Sí:** keys únicas, y los archivos anteriores no se borran. Un recurso con borrado lógico puede restaurarse, y una página en caché no se rompe.
10. **Sí:** `pdf_ref` oculto en el admin (decisión del usuario), con una columna de estado y "Ver PDF". Así no se escribe a mano una key que no existe.
11. **Sí:** una consulta por imagen en `url()`, sin caché. En la pregunta al usuario se habló de cachearlo por petición, pero hay como mucho cuatro imágenes por página y la consulta va por un campo único. Cachearlo añadiría código sin una ganancia que se note.
12. **Sí:** las imágenes ya subidas en local se vuelven a subir a mano. Son como mucho cuatro.
13. **Sí:** mismo bucket, con `public/` de lectura pública y URL directa. Sin URL prefirmada, para que el navegador y un futuro CloudFront puedan cachearlas.
14. **Sí:** `django-storages` para las imágenes (decisión del usuario). Es el almacenamiento estándar para `ImageField` en S3. Los PDF privados siguen con el cliente `boto3` actual, que ya funciona y necesita cifrado y lectura propia.
15. **Sí:** convertir a WebP, con 2000 px y calidad 82 (decisión del usuario). Las fotos de la Home pesan menos sin perder calidad visible.
16. **Sí:** 20 MB como máximo y rechazo de los PDF con contraseña. A un PDF cifrado no se le puede poner la marca de agua.
17. **No:** exigir archivo a un recurso PDF publicado. Se mantiene la regla actual, y el seed no cambia.
18. **No:** borrar las imágenes anteriores al reemplazarlas. Mismo criterio que los PDF.

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| En producción, `media/` no está en un volumen persistente y un redespliegue borra las copias locales pendientes. | La SPEC 08 monta un volumen persistente (punto 17). Si falta la copia, la subida pasa a "agotada" con "Falta la copia local." y se ve en el admin. |
| Nadie programa el comando y las subidas se quedan pendientes. | Se siguen sirviendo desde la copia local. El README y el punto 17 lo piden a la SPEC 08, y el admin muestra las pendientes. |
| El bucket bloquea el acceso público ("Block Public Access") y las imágenes dan 403. | El README indica la política de `public/*` y el ajuste necesario. La SPEC 08 lo comprueba al desplegar. |
| Una política mal escrita hace públicos también los PDF. | La política solo cubre `public/*`. Los PDF nunca usan ese prefijo: el almacenamiento de imágenes solo recibe `ImageField`. |
| Dos ejecuciones del comando a la vez suben dos veces el mismo archivo. | `select_for_update(skip_locked=True)` por fila. Subir dos veces la misma key tampoco rompe nada. |
| Caddy o Gunicorn cortan la subida de un PDF de 20 MB. | Punto 17: Caddy debe aceptar peticiones de al menos 20 MB. |
| La marca de agua tarda en un PDF de 20 MB con muchas páginas. | El límite de 20 MB la acota. Si se nota, se revisa el límite. |
| Una subida falla después de `save_private` porque otra parte del formulario hace fallar la transacción. | El archivo queda huérfano en S3, con una key única que no pisa nada. Es el mismo criterio de conservar los archivos (decisión 9). |
| Una imagen ya subida a mano en local no se vuelve a subir y no se ve en producción. | El README lo indica en la sección de despliegue. |

---

## Lo que **no** está en esta spec

- Cron, volumen persistente, política del bucket, CloudFront y límite de Caddy en producción (SPEC 08, punto 17).
- Pasar a S3 las imágenes ya subidas en local.
- Borrar de S3 los archivos anteriores.
- Subida de vídeo a Bunny (punto 22).
- Cola de tareas y aviso por correo al agotarse los reintentos.
- Exigir archivo a los recursos PDF publicados.
