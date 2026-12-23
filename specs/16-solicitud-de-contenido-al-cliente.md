# SPEC 16 — Solicitud de contenido al cliente: lista en PDF y plantilla en Word

> **Estado:** Aprobado
> **Depende de:** SPEC 05, SPEC 05b, SPEC 09, SPEC 11, SPEC 12, SPEC 13
> **Fecha:** 2026-12-22
> **Objetivo:** Generar un PDF y un Word, en español y sin términos técnicos, con los que el cliente entregue de una vez todo el contenido y los datos que la plataforma necesita de él.

---

## 1. Por qué existe esta spec

Resuelve el punto 13 de `specs/pendientes-para-afinar.md`.

- El contenido real no ha llegado. `seed_suma_claridad` crea el curso con textos `STUB` y referencias `pending://`.
- Los textos de la página de inicio los escribimos nosotros. El cliente no los ha revisado.
- Faltan datos que solo tiene el cliente: WhatsApp, datos legales y firma del certificado.
- El dominio y el correo empresarial de la web ya están decididos (confirmado por el usuario, 2026-12-22): no se piden.
- La respuesta del cliente es lo que más puede retrasar la salida a producción. Por eso se pide todo en un solo envío.

El punto 25 (reCAPTCHA y mensajes de contacto en los textos de privacidad) pasa a la SPEC 16b, porque los borradores legales los redactamos nosotros (decisión del usuario). Esta spec solo pide los datos que hacen falta para redactarlos.

---

## 2. Alcance

**Dentro:**

- **PDF** (`solicitud-de-contenido.pdf`): la lista de todo lo que se pide. Cada dato lleva número, explicación, ejemplo, límite y si es obligatorio.
- **Word** (`plantilla-de-contenido.docx`): los mismos datos, con los mismos números y un hueco para escribir cada respuesta.
- **Script** que genera los dos documentos desde un único inventario de datos.
- **Todos los textos visibles que se editan desde el admin** (decisión del usuario), salvo los legales y los textos en inglés.
- **Datos para los textos legales**, que usará la SPEC 16b.
- **Datos del certificado:** quién lo firma, su cargo, la firma y el logotipo. Solo se recogen.
- **Estructura de la carpeta de Google Drive** y nombres de archivo.
- **Guía de carga** interna: a qué pantalla del admin va cada respuesta.
- Test que avisa si aparece en el admin un texto que el inventario no pide.
- README y `specs/pendientes-para-afinar.md`.

**Fuera:**

- Pedir el dominio, el remitente de los correos y el correo del negocio: ya se tienen.
- Configurar el dominio y el remitente en producción: SPEC 08.
- Redactar los seis borradores legales: SPEC 16b.
- Cargar en la plataforma el contenido que entregue el cliente. Se hace desde el admin, con la guía de carga.
- Cambiar `seed_suma_claridad`.
- Cambiar el diseño del certificado para añadir firma o logotipo.
- Pedir los diseños que faltan en la maqueta (SPEC 15).
- Textos en inglés: el inglés está apagado.
- Crear la carpeta de Google Drive y enviar los documentos. Lo hace el usuario.
- Textos fijos en las plantillas (botones, menús, avisos): no se editan desde el admin.

---

## 3. Modelo de datos

Esta spec no cambia la base de datos ni añade migraciones.

### 3.1 Archivos (`documentos/cliente/`, carpeta nueva)

```
documentos/
├── __init__.py
└── cliente/
    ├── __init__.py
    ├── contenido.py                  inventario de lo que se pide
    ├── generar.py                    crea el PDF y el Word
    ├── requirements.txt              python-docx, con versión fija
    ├── tests.py                      inventario frente a los modelos
    ├── guia-de-carga.md              uso interno: dónde va cada respuesta
    ├── solicitud-de-contenido.pdf    modelo, sin datos personales
    ├── plantilla-de-contenido.docx   modelo, sin datos personales
    └── envio/                        documentos para enviar (ignorado por git)
```

- `.gitignore`: se añaden `!documentos/cliente/*.pdf` (hoy se ignora `*.pdf`) y `documentos/cliente/envio/`.
- Los `__init__.py` permiten que `manage.py test` encuentre `tests.py`.
- `contenido.py` y `tests.py` no importan `python-docx`. Los tests pasan sin instalarlo.

### 3.2 Inventario (`contenido.py`)

```python
@dataclass(frozen=True)
class Dato:
    numero: str              # '3.2'. El mismo en el PDF, en el Word y en la guía
    nombre: str              # 'Texto de la portada'
    explicacion: str         # Qué es y dónde se ve, sin términos técnicos
    ejemplo: str
    obligatorio: bool
    campo: str = ''          # 'pages.HomePage.hero_texto_es'. Vacío si no va al admin
    limite: str = ''         # Solo si no sale del modelo: 'Hasta 10 MB'
    largo: bool = False      # Hueco grande en el Word


@dataclass(frozen=True)
class Seccion:
    numero: int
    titulo: str
    introduccion: str
    datos: tuple[Dato, ...]
    repetible: bool = False  # Ficha que el cliente copia (módulo, pregunta…)
```

- **`SECCIONES`**: tupla con las secciones de 3.3, en su orden.
- **`limite_de(dato)`**: si `campo` apunta a un campo con `max_length`, devuelve "Máximo N caracteres" leyendo el modelo. Si no, devuelve `dato.limite`. Así el límite no se escribe dos veces.
- **`EXCLUIDOS`**: campos de texto del admin que no se piden, cada uno con su motivo.

### 3.3 Qué se pide

**1. Confirmaciones rápidas** (lo que más bloquea)

- Número de módulos y su orden. Hoy se cuenta con un curso y unos 3 módulos, sin confirmar.
- Persona que aprueba los textos. La persona que hace la revisión legal no se pide: ya se sabe quién es (decisión del usuario, 2026-12-22).

**2. Curso**

- Título, descripción y foto.

**3. Módulos** (una ficha modelo, que se copia por cada módulo)

- Título, introducción y resumen de una frase para la página de inicio.
- Un vídeo y su título. Uno por módulo: la plataforma no publica más.
- Un texto de apoyo y su título.
- Los PDF, cada uno con su título.

**4. Página de inicio** (desde cero, sin mostrar los textos actuales; decisión del usuario)

| Bloque | Datos |
| --- | --- |
| Portada | Título en dos partes, texto, foto y hasta 4 datos (etiqueta y valor). |
| Para quién es | Antetítulo, título, texto, foto con su descripción, frase destacada y hasta 4 datos (valor y texto). |
| Cómo funciona | Título, texto y hasta 4 pasos (título, texto y pie). |
| Módulos | Título, texto, resumen común, nota para quien no ha entrado y nota para quien no tiene matrícula. |
| Opiniones | Antetítulo y título. |
| Preguntas frecuentes | Antetítulo, título y las preguntas con su respuesta (ficha modelo), indicando cuáles salen en la página de inicio. |
| Cierre | Título en dos partes y foto. |

**5. Contacto**

- Número de WhatsApp con prefijo de país y texto inicial del mensaje.
- El correo del negocio (`DatosContacto.correo_destino`) no se pide: va en `EXCLUIDOS`, con el motivo "ya lo tenemos".

**6. Certificado**

- Nombre y cargo de quien firma, imagen de la firma y logotipo.
- Se avisa de que hoy el certificado no los muestra, y de que añadirlos es un cambio aparte.

**7. Datos para los textos legales**

- Nombre o razón social, identificación fiscal, domicilio y representante legal del responsable. Si LATAM y España tienen responsables distintos, los de cada uno.
- Correo para temas de privacidad, uno para LATAM y otro para España (pueden ser el mismo).
- Países donde se vende el curso.
- Precio, forma de pago y política de devoluciones. El pago se hace fuera de la plataforma.
- Edad mínima para registrarse.
- Cuánto tiempo se conservan los datos de los alumnos y los mensajes de contacto.
- Ley y tribunales aplicables, si su abogado ya los tiene definidos.
- Se explica que nosotros enviaremos los borradores y que su abogado tiene que validarlos.

### 3.4 Límites de los archivos

| Archivo | Requisito |
| --- | --- |
| Foto de portada y foto de cierre | Horizontal, al menos 2000 px de ancho. Llevan un velo oscuro y texto encima: mejor sin texto propio. |
| Foto de "Para quién es" | Vertical, al menos 1200 × 1500 px. |
| Foto del curso | Horizontal, al menos 1600 × 1000 px, con lo importante en el centro: en algunas pantallas se recorta. |
| Todas las fotos | JPG o PNG de hasta 10 MB, con derecho a usarlas y con permiso de las personas que aparezcan. |
| Vídeo | MP4, Full HD (1920 × 1080), de unos 25 minutos como mucho. |
| PDF de módulo | Hasta 20 MB y sin contraseña: la plataforma les añade una marca de agua con los datos del alumno. |
| Firma y logotipo | PNG con fondo transparente. |

### 3.5 Carpeta de Google Drive

La crea el usuario, compartida solo con las personas que tengan que usarla: contiene datos personales y contenido de pago.

```
Suma Claridad — Contenido
├── 00-documento/         plantilla-de-contenido.docx, rellenada
├── 01-curso/             curso.jpg
├── 02-modulos/
│   └── modulo-01/        modulo-01-video.mp4 · modulo-01-pdf-01.pdf · modulo-01-pdf-02.pdf
├── 03-inicio/            inicio-portada.jpg · inicio-para-quien-es.jpg · inicio-cierre.jpg
└── 04-certificado/       certificado-firma.png · certificado-logo.png
```

Los nombres no llevan tildes ni espacios. El título de cada vídeo y de cada PDF va en el Word.

### 3.6 Generación (`generar.py`)

```sh
docker compose exec web pip install -r documentos/cliente/requirements.txt

# Modelo, sin datos personales: actualiza los dos documentos del repositorio
docker compose exec web python documentos/cliente/generar.py

# Para enviar: los deja en documentos/cliente/envio/
docker compose exec web python documentos/cliente/generar.py \
  --enlace-drive "https://…"
```

- **Parámetros:** para enviar basta con `--enlace-drive` (decisión del usuario, 2026-12-23). Con él se pueden añadir `--fecha-limite`, `--contacto-nombre` y `--contacto-correo`; los que no se indican no aparecen. Sin el enlace, cualquiera de los otros termina con error. La fecha tiene formato `AAAA-MM-DD` y no puede ser pasada.
- **Sin parámetros:** la primera página no muestra la fecha límite, el contacto ni el enlace (decisión del usuario, 2026-12-22).
- **Los datos personales no van al repositorio.** Los documentos con parámetros solo se escriben en `envio/`.
- **Si falta `python-docx`:** termina con error y muestra el comando para instalarlo.
- El script carga Django (`core.settings`) solo para leer los límites de los modelos. No consulta la base de datos.
- No imprime el enlace ni el correo por pantalla: solo la ruta de los archivos creados.

### 3.7 Aspecto

- **PDF** con `reportlab`, en A4: portada, instrucciones, secciones y resumen final. Usa los colores de la marca (`#2C3328`, `#97D45C`, `#F7F4EE`, `#1A1A1A`) y Helvetica, que cubre el español. Lleva número de página.
- **Primera página:** qué es el documento y los pasos (leer el PDF, rellenar el Word, enviar todo). Con el enlace, el último paso pide subir todo a la carpeta compartida y se muestra el enlace, junto con la fecha límite y el contacto si se indican.
- **Cada dato:** una casilla vacía, el número, el nombre, "Obligatorio" u "Opcional", la explicación, el ejemplo y el límite.
- **Resumen final:** una página con los datos obligatorios, para comprobar que no falta nada.
- **Word:** una tabla por dato, con su número, nombre y límite, y una celda vacía debajo. Las fichas repetibles indican "Copia esta ficha por cada módulo" (o pregunta).
- **Lenguaje:** no aparecen términos como slug, seed, S3, admin, Bunny o backend. Un test lo comprueba.

### 3.8 Guía de carga (`guia-de-carga.md`)

Documento interno, no se envía. Una tabla con el número del dato, la pantalla del admin y el campo. Además recuerda que:

- en la página de inicio, la cantidad de módulos se escribe con `{modulos}` y `[con uno|con varios]`, no con un número fijo;
- el slug del curso se mantiene como `suma-claridad`;
- `seed_suma_claridad` no se vuelve a ejecutar después de cargar el contenido real, porque sobrescribe los textos;
- el vídeo se sube a Bunny y se copia su identificador, hasta que exista la SPEC 14;
- el correo empresarial se escribe en Admin → Datos de contacto, como correo del negocio;
- el dominio y el remitente no dependen del cliente y van en las variables de entorno (SPEC 08);
- los datos legales van en la SPEC 16b, y los del certificado se guardan hasta que haya una spec para usarlos.

---

## 4. Plan de implementación

1. **Inventario.**
   - Carpeta `documentos/cliente/` con `contenido.py` (3.2) y todos los datos de 3.3 y 3.4, y `tests.py`.
   - Tests:
     - cada `campo` existe en su modelo;
     - los números no se repiten y siguen el orden de las secciones;
     - cada dato tiene explicación y ejemplo;
     - todo campo de texto terminado en `_es` de los modelos registrados en el admin, y todos los campos de `DatosContacto`, están en el inventario o en `EXCLUIDOS`;
     - `limite_de` devuelve el `max_length` del modelo;
     - ningún texto del inventario usa los términos prohibidos de 3.7.
2. **PDF.**
   - `generar.py` con los parámetros (3.6) y la creación del PDF (3.7). Excepciones en `.gitignore`.
   - Tests de los parámetros: sin ninguno, solo con el enlace y con los cuatro es válido; sin el enlace, da error; una fecha pasada o mal escrita da error; con parámetros, la ruta de salida es `envio/`.
   - Comprobación manual: abrir el PDF y revisar todas sus páginas.
3. **Word.**
   - `requirements.txt` con `python-docx` y la creación del Word (3.7).
   - Comprobación manual: abrirlo, rellenar un dato, copiar la ficha de módulo y guardar.
4. **Modelos en el repositorio y guía de carga.**
   - Generar los dos documentos sin parámetros y dejarlos en `documentos/cliente/`.
   - `guia-de-carga.md` (3.8). Test: contiene el número de cada dato del inventario.
5. **README y pendientes.**
   - README: sección "Contenido del cliente" con la finalidad de los documentos, los comandos de 3.6, la carpeta de Drive, la guía de carga y que los documentos con datos personales no van al repositorio. En la sección "Correos", quitar que el dominio está pendiente de confirmar.
   - `specs/pendientes-para-afinar.md`:
     - punto 13: resuelto en la SPEC 16, con las respuestas a sus preguntas y sin el dominio ni el correo, que ya se tienen;
     - puntos 12 y 17: el dominio ya no está pendiente del cliente. Fijarlo en `DEFAULT_FROM_EMAIL` y `SITE_URL` sigue en la SPEC 08;
     - punto 25: pasa a la SPEC 16b;
     - tabla "Specs por escribir": se quita la SPEC 16 y se añade la "SPEC 16b — Borradores de los textos legales", que depende de los datos de la sección 7 del documento;
     - punto nuevo, sin spec: añadir firma y logotipo al certificado, cuando el cliente los entregue.

---

## 5. Criterios de aceptación

- [ ] `docker compose exec web python manage.py test` pasa sin fallos y sin tener `python-docx` instalado.
- [ ] `makemigrations --check` no detecta cambios pendientes.
- [ ] El script crea un PDF y un Word que se abren sin errores.
- [ ] El PDF y el Word contienen los mismos datos, con los mismos números.
- [ ] Cada dato del PDF muestra explicación, ejemplo, si es obligatorio y, cuando lo tiene, su límite.
- [ ] Los límites de caracteres coinciden con los de los modelos.
- [ ] Los documentos piden todos los textos en español que se editan desde el admin, salvo los que figuran en `EXCLUIDOS` con su motivo.
- [ ] El Word trae una sola ficha de módulo, con la indicación de copiarla.
- [ ] El documento pide confirmar el número de módulos.
- [ ] El documento no pide el dominio, el remitente ni el correo del negocio.
- [ ] Los documentos no muestran los textos actuales de la página de inicio.
- [ ] Los documentos no usan los términos técnicos de 3.7.
- [ ] El documento incluye la estructura de la carpeta y los nombres de archivo de 3.5.
- [ ] Con el enlace, los documentos quedan en `documentos/cliente/envio/` con él, y con la fecha y el contacto si se indican.
- [ ] Con otros parámetros pero sin el enlace, el script termina con error e indica que falta.
- [ ] `git status` no muestra los archivos de `envio/`.
- [ ] Los dos documentos modelo están en el repositorio y no contienen datos personales ni enlaces de Drive.
- [ ] `requirements.txt` de la web no incluye `python-docx`.
- [ ] `guia-de-carga.md` indica el destino de cada dato del inventario.
- [ ] El README explica cómo generar los documentos.
- [ ] `specs/pendientes-para-afinar.md` marca el punto 13 como resuelto y asigna el 25 a la SPEC 16b.

---

## 6. Decisiones

1. **Sí:** PDF como lista y Word para responder (decisión del usuario). Escribir textos largos en un PDF rellenable es incómodo, y algunos visores no guardan bien lo escrito.
2. **Sí:** script y documentos en el repositorio (decisión del usuario). Se regeneran cuando algo cambia y queda historial.
3. **Sí:** en el repositorio solo van los modelos sin datos personales. El contacto y el enlace de Drive son parámetros, y sus documentos quedan en `envio/`, que git ignora. Un enlace compartido en el repositorio daría acceso al contenido de pago.
4. **Sí:** carpeta compartida de Google Drive (decisión del usuario). Los vídeos no caben en un correo, y la carpeta muestra qué falta.
5. **Sí:** la spec termina con los documentos listos para enviar (decisión del usuario). No queda abierta a la espera del cliente.
6. **Sí:** el contenido real se carga desde el admin, como recomienda la SPEC 01. El seed sobrescribe los textos cada vez que se ejecuta.
7. **Sí:** una sola ficha de módulo, para copiar (decisión del usuario). El cliente ha reducido los módulos y la cantidad no está confirmada.
8. **Sí:** pedir desde cero los textos de la página de inicio (decisión del usuario). Los actuales siguen publicados hasta que lleguen los nuevos.
9. **Sí:** pedir todos los textos visibles que se editan desde el admin (decisión del usuario). Un test compara el inventario con los modelos, para no olvidar ninguno.
10. **Sí:** los borradores legales los redactamos nosotros, con revisión del abogado del cliente, en la SPEC 16b (decisión del usuario). Necesitan datos que aún no tenemos y retrasarían este envío. Cambia lo previsto en la SPEC 05b, que los dejaba en manos del cliente.
11. **Sí:** mínimos distintos para cada foto (decisión del usuario). Cada hueco del diseño tiene una proporción diferente.
12. **Sí:** recoger los datos del certificado (decisión del usuario). **No** cambiar el certificado en esta spec.
13. **Sí:** fecha límite, contacto y enlace como parámetros (decisión del usuario). La spec no espera a que estén decididos. Solo el enlace es necesario para enviar (decisión del usuario, 2026-12-23).
14. **Sí:** `python-docx` en un `requirements.txt` aparte (decisión del usuario). La web no lo necesita.
15. **No:** pedir los diseños que faltan en la maqueta. El usuario no los incluyó en este envío: van en la SPEC 15.
16. **No:** pedir textos en inglés. El inglés está apagado (SPEC 02).
17. **No:** ámbito legal de USA. Va con el inglés (SPEC 05b).
18. **No:** pedir el dominio ni el correo empresarial de la web (decisión del usuario, 2026-12-22). Ya se tienen. No se escriben en esta spec: el dominio va en las variables de entorno y el correo, en el admin.
19. **Sí:** los límites de caracteres se leen de los modelos. Escritos a mano, quedarían desfasados con el primer cambio.

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| El cliente ve un documento largo y no lo termina. | La sección 1 reúne lo que más bloquea, cada dato indica si es obligatorio y hay un resumen final de una página. |
| El cliente escribe textos más largos que el límite. | El límite está junto a cada hueco del Word. El admin rechaza los que se pasan. |
| Las fotos llegan pequeñas o con otra orientación. | Mínimo y orientación por foto, con el motivo. |
| El cliente envía fotos sin derechos de uso. | El documento pide confirmarlo. |
| El enlace de Drive se comparte de más. | Carpeta con acceso por persona, y enlace fuera del repositorio. |
| El cliente responde por partes. | La carpeta y los números permiten ver qué falta. La carga se puede hacer por secciones. |
| El Word se ve distinto en Google Docs o LibreOffice. | Solo tablas y texto, sin campos de formulario ni macros. |

---

## Lo que **no** está en esta spec

- Borradores de los textos legales (SPEC 16b).
- Cargar el contenido en la plataforma o ampliar el seed.
- Firma y logotipo en el certificado.
- Diseños que faltan en la maqueta (SPEC 15).
- Textos en inglés y ámbito legal de USA.
- Crear la carpeta de Drive y enviar los documentos.
