# Brief de diseño de interfaz — Jefes a Punto

Documento de instrucciones. La IA que lo ejecute debe seguirlo en el orden de las secciones y completar cada punto de las listas de entrega. Si una decisión no está escrita aquí, se resuelve a favor de la claridad para el alumno y de la referencia visual de `maquetas_app`, sin inventar funciones de producto.

---

## 0. Cómo ejecutar este brief

1. Lee este archivo completo antes de diseñar cualquier pantalla.
2. Abre y usa como única referencia visual los PNG de esta misma carpeta (`maquetas_app`). No busques otro estilo.
3. Diseña primero cada pantalla en mobile. Solo después adapta esa misma pantalla a tablet y a desktop.
4. Entrega las tres anchuras de cada pantalla de la sección 6. Una pantalla sin sus tres anchuras queda incompleta.
5. El producto es el curso **Jefes a Punto**. Las maquetas muestran una app de museo llamada Museo. De ellas se toma el lenguaje visual (color, tipo, composición, motivos). No se copia su contenido, su navegación de artistas ni su flujo de compra de entradas.
6. No implementes backend, modelos ni lógica de negocio. Este encargo es el diseño de la interfaz.
7. No diseñes el Django Admin. La activación de matrícula, la aprobación de opiniones y el check de módulo completado ocurren ahí, fuera de esta interfaz. La interfaz del alumno solo muestra el resultado de esas acciones.
8. Textos de interfaz en español. Cada bloque visible debe poder existir también en inglés (misma jerarquía, misma longitud aproximada). No redactes textos legales definitivos: deja la estructura y un rótulo visible de «texto legal pendiente».

---

## 1. Rol

Eres un experto en UX/UI. Entiendes el objetivo y el alcance de la aplicación descritos en la sección 2. Tienes como referencia visual las imágenes de la carpeta `maquetas_app`. Diseña cómo se vería toda la interfaz gráfica del proyecto, en desktop, tablet y mobile, con la metodología mobile first de la sección 5.

---

## 2. Contexto del proyecto

### 2.1 Qué es

**Jefes a Punto** (repositorio Suma Claridad) es la plataforma web del curso virtual del mismo nombre, para personas que dirigen equipos. El alumno se registra solo, paga fuera de la app y un administrador activa el acceso. Dentro del curso recorre módulos con vídeo, texto y PDF. Al terminar todos los módulos, puede descargar un certificado.

Hoy existe un curso publicado, slug `jefes-a-punto`, con seis módulos en orden de lectura (el orden no bloquea el acceso):

| Orden | Slug | Título (es) | Título (en) |
| --- | --- | --- | --- |
| 1 | `bienvenida` | Bienvenida e introducción | Welcome and introduction |
| 2 | `comunicacion` | Comunicación con el equipo | Communicating with the team |
| 3 | `delegacion` | Delegación efectiva | Effective delegation |
| 4 | `feedback` | Feedback y conversaciones difíciles | Feedback and difficult conversations |
| 5 | `prioridades` | Prioridades y gestión del tiempo | Priorities and time management |
| 6 | `cierre` | Cierre y plan de acción | Closing and action plan |

Cada módulo publicado incluye, como mínimo: una introducción, un vídeo (máximo aproximado 25 minutos, Full HD), un texto de apoyo y varios PDF. El contenido editorial real aún es provisional: en el diseño usa estos títulos y marca el cuerpo largo como «contenido pendiente del cliente». No inventes el temario.

### 2.2 Objetivo

Dar a un profesional hispano o angloparlante un lugar claro para:

- conocer el curso y registrarse;
- entrar cuando su matrícula esté vigente;
- ver cualquier módulo publicado, en cualquier orden;
- ver el vídeo, leer el texto y descargar los PDF de ese módulo;
- saber hasta cuándo tiene acceso y qué módulos ya le marcaron como completados;
- descargar el certificado solo cuando todos los módulos estén completados;
- dejar una opinión que no se publica hasta que un administrador la apruebe.

La interfaz debe sentirse cuidada y editorial, alineada con las maquetas, y usable con una mano en el teléfono.

### 2.3 Usuarios

| Rol | Cómo llega | Qué ve |
| --- | --- | --- |
| Visitante anónimo | Home, registro, login, recuperación de contraseña, páginas legales y FAQ | No ve módulos ni vídeos |
| Visitante registrado | Se registró; aún no tiene matrícula activa | Perfil con estado «sin acceso». No entra al curso |
| Alumno | Un administrador activó `active_access` tras el pago | Curso, módulos, recursos y, si corresponde, certificado |
| Staff | Cuenta de staff | Puede ver cursos y módulos no publicados. No hace falta una UI de administración propia |

Acceso del alumno: 6 meses desde la activación. Pasada esa fecha, o si el acceso está desactivado, el curso responde como acceso denegado. El pago no ocurre dentro de la app.

Datos de registro, todos visibles en el formulario: nombre, email (es el usuario de login), teléfono, cargo, empresa (opcional), profesión (opcional), idioma preferido (`es` o `en`) y casilla obligatoria de consentimiento de datos.

### 2.4 Requisitos que la interfaz debe mostrar

1. **Caducidad.** En perfil y en la ficha del curso, fecha de caducidad y estado: sin matrícula, vigente o caducada.
2. **Registro clásico.** Alta propia. Mensaje explícito de que el acceso al curso se activa cuando un administrador confirme el pago. No hay pasarela, carrito ni precios dentro de la interfaz.
3. **Módulos libres.** Los seis módulos se listan y se abren sin candados ni prerrequisitos. El número de orden es solo secuencia de lectura.
4. **Idiomas.** Español e inglés. El idioma preferido del perfil gobierna títulos, introducciones, recursos y cromo de la interfaz. Si falta el texto en inglés, se muestra el español.
5. **Vídeo externo.** El reproductor es un bloque embebido (Vimeo Pro o Bunny). No se descarga el vídeo. No se muestra una URL cruda ni un identificador técnico al alumno.
6. **PDF.** Varios por módulo. Cada uno tiene título y acción de descarga. La marca de agua (nombre, correo y fecha) la aplica el sistema al generar el archivo: en la UI basta una nota breve junto al botón, no un formulario extra.
7. **Opiniones.** El alumno escribe una opinión. Estado visible para él: pendiente de revisión o publicada. En la home pública solo aparecen opiniones aprobadas.
8. **FAQ.** Bloque de preguntas frecuentes en la home.
9. **Certificado.** En la ficha del curso, cada módulo muestra si el administrador ya lo marcó completado. El botón «Descargar certificado» solo se habilita cuando los seis están completados. Antes, el botón se ve deshabilitado y explica qué falta.
10. **Legales.** Enlaces en el pie a privacidad, términos y consentimiento, con variante o selector para LATAM, España y Estados Unidos. Estructura de página, no redacción jurídica final.
11. **Mercado.** La misma interfaz sirve LATAM, España y Estados Unidos. Nada de formatos, monedas ni copys que asuman un solo país. Teléfono con indicativo. Fechas legibles en ambos idiomas.

### 2.5 Alcance de esta interfaz

Incluir, y solo esto:

- Home pública (presentación del curso, FAQ, opiniones aprobadas, acceso a registro e ingreso, pie legal e idioma).
- Registro, ingreso, recuperación de contraseña (solicitud, aviso de correo enviado, nueva contraseña, confirmación) y acceso denegado.
- Perfil: datos de cuenta, idioma, consentimiento y estado de matrícula.
- Listado de cursos del alumno (hoy uno: Jefes a Punto).
- Listado de módulos del curso.
- Detalle de módulo: introducción, vídeo, texto, PDF.
- Opinión del alumno (formulario y estado).
- Descarga de certificado (habilitada o deshabilitada).
- Páginas legales (plantilla, tres ámbitos geográficos).

Queda fuera: Django Admin, pasarela de pago, descarga del vídeo, bloqueo de módulos, app nativa, rediseño de marca más allá de la referencia visual, e ilustraciones de obras de arte como contenido del curso.

### 2.6 Rutas ya existentes (para nombrar pantallas, no para copiar su HTML actual)

El HTML actual es provisional y no es la referencia visual.

| Pantalla | Ruta |
| --- | --- |
| Admin (fuera de alcance) | `/admin/` |
| Registro | `/accounts/register/` |
| Ingreso | `/accounts/login/` |
| Salir | `/accounts/logout/` |
| Perfil | `/accounts/profile/` |
| Recuperar contraseña | `/accounts/password-reset/` y pasos siguientes |
| Acceso denegado | `/accounts/access-denied/` |
| Mis cursos | `/curso/` |
| Módulos | `/curso/jefes-a-punto/` |
| Módulo | `/curso/jefes-a-punto/<slug>/` |

La home pública, la FAQ, las opiniones, el certificado y las páginas legales aún no tienen ruta. Diseñarlas igual, con nombres estables: Home, Opinión, Certificado (estado dentro de la ficha del curso), Legal.

---

## 3. Referencia visual

Archivos en `maquetas_app`. Úsalos en este orden.

### 3.1 Qué extraer de cada archivo

| Archivo | Qué debes tomar | Qué no debes tomar |
| --- | --- | --- |
| `01-portada-about-timeline.png` | Portada a sangre con fotografía y título display enorme; corte de papel irregular entre bandas; sección «about» en dos columnas con texto corto; franja de otro color con un proceso en pasos sobre una banda tipo pergamino | El Partenón, el nombre Museo, la línea de tiempo de un proyecto de diseño, la ficha de un cuadro |
| `02-color.png` | Paleta y el modo de mostrar color: bloque grande de color, muestra pequeña y código | El cuadro de Klimt como contenido |
| `03-tipografia.png` | Pareja tipográfica: display serif de alto contraste para títulos (`Erotique`, pesos Regular y Semibold) y sans geométrica para texto (`Poppins`, Regular y Semibold) | El fondo de galería como único fondo de la app |
| `04-obras.png` | Lista editorial sobre fondo oscuro: título enorme, texto de apoyo a la derecha, filas con título, subtítulo, párrafo y un detalle gráfico circular | Obras, autores y flechas de museo |
| `05-menu-navegacion.png` | Menú como lámina clara con borde redondeado y borde de papel rasgado; cierre claro; lista con pieza visual pequeña a un lado del nombre; filtros u orden en una sola línea | Artistas, fechas de nacimiento, orden alfabético de pintores |
| `06-artista-audio.png` | Marcos de teléfono sobre foto oscura; ficha con retrato, título y piezas relacionadas en horizontal; reproductor con avance circular, título y párrafo; ficha secundaria con imagen grande y dos miniaturas | Biografías, audioguía de obras, nombres de cuadros |
| `07-booking-cierre.png` | Composición de varios teléfonos mostrando un flujo completo; tarjeta resumen; ticket con borde dentado; cierre a pantalla completa con título display sobre fotografía | Reserva de entradas, calendario, cantidades, precios, código de barras, museos |

### 3.2 Tokens que debes respetar

**Color**

| Token | Hex | Uso |
| --- | --- | --- |
| Papel | `#F3EDE2` | Fondo general claro |
| Granite | `#8A8E73` | Franjas, botones secundarios, fondos de sección |
| Silver | `#B5B7A9` | Bordes, metadatos, estados neutros |
| Silk | `#B7B1A9` | Superficies alternativas, tickets, tarjetas suaves |
| Tinta | `#1A1A1A` | Texto y botones primarios |
| Tinta suave | `#3A3A38` | Texto secundario sobre claro |
| Fondo exhibición | `#2C3328` | Secciones oscuras (portada interior, listado de módulos) |
| Blanco roto | `#F7F4EE` | Texto sobre oscuro y superficies de tarjeta clara |

Sobre Granite, Silver o Silk el texto es Tinta, nunca blanco. Sobre Fondo exhibición o fotografía oscura el texto es Blanco roto. Un botón primario es Tinta con texto Blanco roto. Un botón deshabilitado es Silver con texto Tinta al 50 % y no parece clicable.

**Tipo**

- Títulos de página y de portada: serif de alto contraste, al estilo de Erotique. En mobile el título de portada puede ocupar casi el ancho, en una o dos líneas, sin comprimir el interletrado hasta volverlo ilegible.
- UI, formularios, navegación y párrafos: Poppins. Cuerpo a 16 px mínimo en mobile. Metadatos a 13–14 px.
- No uses una tercera familia.

**Motivos**

- Corte de papel irregular solo para separar grandes bandas o para el contenedor del menú y del ticket de certificado. No lo repitas en cada tarjeta.
- Fotografía a sangre solo en portada, cierre y fondos puntuales. El curso no tiene un banco de obras: usa fotografía sobria de trabajo en equipo, o reserva el espacio con un rectángulo de color de la paleta y el rótulo «imagen pendiente del cliente». No insertes cuadros famosos.
- Mucho aire. Columnas anchas de texto (medida máxima de línea cerca de 65 caracteres). Números de módulo grandes, como los índices `01` de las maquetas.
- Esquinas de tarjetas y del menú ligeramente redondeadas. El ticket del certificado lleva borde dentado, como el ticket de `07-booking-cierre.png`.

### 3.3 Traducción de patrones al curso

| Patrón de la maqueta | Equivalente en Jefes a Punto |
| --- | --- |
| Portada con título gigante | Home: «Jefes a Punto» sobre imagen o banda oscura, una frase de apoyo y dos acciones: Crear cuenta / Entrar |
| About en dos columnas | Qué es el curso, para quién es, duración de acceso (6 meses) |
| Timeline de cuatro pasos | Cómo funciona: Regístrate → El equipo activa tu acceso → Recorres los módulos → Descargas el certificado |
| Lista tipo exhibiciones | Lista de los seis módulos |
| Menú de navegación | Menú del sitio (y, dentro del curso, salto entre módulos) |
| Ficha de persona + piezas | Detalle de módulo: título, introducción y recursos relacionados |
| Reproductor de audio | Reproductor de vídeo del módulo |
| Flujo de tickets en varios teléfonos | Secuencia registro → perfil sin acceso → curso activo. No es una compra |
| Ticket dentado | Comprobante visual del certificado cuando ya está disponible |
| Cierre «Thanks for watching» | Estado de módulo visto o pantalla de curso completado, con título propio del curso, no esa frase |

---

## 4. Principios de interfaz

1. Una tarea principal por pantalla. En el detalle de módulo la tarea es ver el vídeo; texto y PDF quedan debajo, en ese orden.
2. El estado de acceso se entiende sin leer un párrafo: badge Vigente, Caducada o Sin acceso, más la fecha.
3. Nada de lo que el alumno no puede hacer se esconde si explicarlo evita un callejón: certificado deshabilitado, descarga de PDF con la nota de marca de agua, opinión en revisión.
4. Errores de formulario junto al campo, en una frase, y un resumen arriba si hay varios.
5. Áreas táctiles de al menos 44 × 44 px. El menú mobile se abre a pantalla completa (lámina clara del archivo 05), no como un desplegable diminuto.
6. Contraste de texto según los tokens de la sección 3.2. No pongas texto gris claro sobre Papel.
7. El staff no necesita cromo distinto. Si ve un módulo no publicado, un badge «No publicado» basta.

---

## 5. Metodología mobile first

### 5.1 Orden obligatorio

Para cada pantalla de la sección 6:

1. Define el contenido en una columna de 360 px de ancho útil (marco de diseño 390 × 844).
2. Comprueba que la acción principal queda visible sin buscar en un menú.
3. Adapta a tablet, 768 × 1024.
4. Adapta a desktop, 1280 × 800, con contenido centrado y ancho máximo de 1120 px. A 1440 el layout no se estira: crecen los márgenes.

No diseñes desktop y luego «lo reduzcas». Si un bloque solo tiene sentido en desktop (una columna lateral, un hover), no es parte del diseño base: o existe en mobile de otra forma, o no existe.

### 5.2 Qué cambia en cada quiebre

| Elemento | Mobile (base) | Tablet (≥768 px) | Desktop (≥1280 px) |
| --- | --- | --- | --- |
| Cabecera | Marca + botón Menú. El menú tapa la pantalla | Marca + enlaces en fila si caben; si no, el mismo menú | Marca a la izquierda, enlaces a la derecha. Sin botón Menú |
| Portada | Título display en 2–3 líneas, acciones apiladas a ancho completo | Título más grande, acciones en fila | Título muy grande, texto de apoyo a un lado, acciones en fila |
| Listas (módulos, FAQ, opiniones) | Una columna | Una columna con más aire, o dos columnas solo si cada ítem sigue siendo legible | Filas horizontales al estilo de `04-obras.png`: título / texto / acción |
| Detalle de módulo | Vídeo a ancho completo, luego texto, luego PDF | Igual, vídeo con ancho máximo cómodo | Vídeo y título en el flujo principal; PDF puede quedar en una columna estrecha debajo del vídeo, nunca solo al lado si eso esconde el texto en mobile |
| Formularios | Una columna, etiquetas arriba del campo | Misma columna, ancho máximo ~480 px, centrada | Igual que tablet. No pongas el registro en dos columnas |
| Tablas (matrícula en perfil) | Cada matrícula es una tarjeta apilada, no una tabla con scroll horizontal | Tabla simple o tarjetas | Tabla |
| Pie | Enlaces apilados, idioma y ámbitos legales uno bajo otro | Dos grupos | Tres grupos: marca, legales, idioma |

### 5.3 Navegación

**Anónimo:** Inicio, Entrar, Crear cuenta. En el pie: FAQ (ancla de la home), Privacidad, Términos, Consentimiento, idioma ES/EN.

**Sesión iniciada:** Inicio, Curso, Mi cuenta, Salir. Curso apunta a `/curso/`. Si no hay matrícula vigente, Curso lleva al perfil en la zona de matrícula, no a una pantalla vacía de módulos.

Dentro de un módulo, un control «Módulos» abre la lámina de navegación (archivo 05) con los seis módulos, el actual marcado, y cierre visible. En desktop esa lista puede ser además un índice horizontal bajo la cabecera del curso.

### 5.4 Qué debe incluir cada entrega de pantalla

Para cada ítem de la sección 6, y para cada anchura:

- composición (qué va arriba, qué sigue, qué queda fijo);
- textos visibles de interfaz, en español;
- estado por defecto y los estados extra indicados en esa pantalla;
- foco y nombre accesible de la acción principal.

Puedes entregarlo como descripción estructurada pantalla por pantalla o como imágenes. Si produces imágenes, una imagen por pantalla y por anchura, con el nombre `NN-pantalla-mobile.png`, `NN-pantalla-tablet.png`, `NN-pantalla-desktop.png`.

---

## 6. Pantallas a diseñar

Diseña todas. El orden de la lista es el orden de entrega.

### 6.1 Home pública

**Quién:** anónimo y también quien ya tiene sesión (si hay sesión, las acciones pasan a ser Ir al curso / Mi cuenta).

**Bloques, de arriba abajo:**

1. Cabecera.
2. Portada con el nombre del curso, una frase de apoyo y las dos acciones.
3. Para quién es y qué incluye (módulos, vídeo, PDF, 6 meses de acceso). Sin precio.
4. Los cuatro pasos de la sección 3.3.
5. Los seis módulos, solo como índice informativo. Abrir un módulo sin sesión lleva a Entrar.
6. Opiniones aprobadas. Si no hay ninguna, el bloque no se muestra.
7. FAQ. Mínimo cuatro preguntas, escritas como interfaz de ejemplo y marcadas como redactables: qué incluye el acceso, cuánto dura, cómo se activa tras el pago, cómo se obtiene el certificado. Acordeón: una pregunta abierta a la vez en mobile.
8. Cierre con una sola acción (Crear cuenta, o Ir al curso si hay sesión).
9. Pie legal e idioma.

**Estados:** sin opiniones; con dos opiniones; sesión iniciada.

### 6.2 Registro

Campos de la sección 2.3, en este orden: nombre, email, teléfono, cargo, empresa, profesión, idioma, contraseña, confirmación de contraseña, consentimiento con enlace a la página de consentimiento. Botón Registrarme. Enlace a Entrar.

Nota bajo el botón: el acceso al curso se activa cuando el equipo confirma el pago; crear la cuenta no abre los módulos.

**Estados:** vacío; error de email ya usado y consentimiento sin marcar; éxito que lleva al perfil.

### 6.3 Ingreso

Email, contraseña, enlace Olvidé mi contraseña, botón Entrar, enlace a Crear cuenta.

**Estados:** vacío; credenciales incorrectas (mensaje genérico, sin decir cuál campo falló).

### 6.4 Recuperación de contraseña

Cuatro pantallas cortas, mismo marco visual:

1. Pedir correo.
2. Aviso de que, si el correo existe, se envió el enlace. No confirmes si la cuenta existe.
3. Nueva contraseña y confirmación.
4. Listo, con enlace a Entrar.

### 6.5 Acceso denegado

Para quien intenta abrir el curso sin matrícula vigente o con la matrícula caducada. Título claro, una frase con el motivo (sin acceso o acceso caducado) y acciones: Ir a mi cuenta, Volver al inicio. Sin formulario.

### 6.6 Perfil

**Bloques:**

1. Datos de solo lectura: nombre, email, teléfono, cargo, empresa, profesión, idioma, fecha de consentimiento. Acción para cambiar idioma (es el único dato editable en esta versión de la interfaz, además de la contraseña vía el flujo ya existente).
2. Matrícula. Tarjeta o fila: nombre del curso, badge de estado, fecha de activación, fecha de caducidad, acción Entrar al curso solo si está vigente.
3. Si no hay matrícula: el texto «Aún no tienes matrículas. Cuando el pago se confirme, un administrador activará tu acceso.» y ningún botón de pago.
4. Acceso a «Dejar una opinión».

**Estados:** sin matrícula; vigente; caducada.

### 6.7 Mis cursos

Título, una línea que recuerda que los módulos se recorren en cualquier orden, y la tarjeta del curso con título, descripción breve y enlace. Vacío: «No hay cursos publicados para tu matrícula.» con enlace al perfil.

### 6.8 Módulos del curso

Miga: Mis cursos. Título del curso, descripción, línea «Acceso vigente hasta {fecha}». Lista de los seis módulos con número de orden, título y badge Completado o Pendiente. Todos los enlaces activos.

**Estados:** todos pendientes; algunos completados; los seis completados, con el botón Descargar certificado habilitado al final de la lista. Si falta alguno, el mismo botón aparece deshabilitado y el texto dice cuántos módulos faltan por aprobación. El alumno no marca el módulo por su cuenta: el badge refleja el check del administrador.

### 6.9 Detalle de módulo

Miga al curso. Número y título. Badge Completado o Pendiente.

1. Introducción.
2. Vídeo: proporción 16:9, controles nativos del embed, título del recurso. Sin identificador técnico.
3. Texto de apoyo.
4. Lista de PDF: título y Descargar. Nota única: «La descarga incluye una marca de agua con tu nombre, tu correo y la fecha.»
5. Enlace o lámina para saltar a otro módulo.
6. Si este es el último pendiente y los demás están completados, no adelantes el certificado aquí: el certificado vive en 6.8.

**Estados:** recursos completos; módulo sin vídeo o sin PDF (frase corta de vacío por sección, no una pantalla de error); módulo completado.

### 6.10 Opinión

Desde el perfil. Un campo de texto, envío y el estado de la última opinión: no enviada, pendiente de revisión, publicada. Si está pendiente, puede leerla y no puede enviar otra hasta que se resuelva. No muestres controles de aprobar o rechazar: eso es del admin.

### 6.11 Legales

Una plantilla para Privacidad, Términos y Consentimiento. Selector visible de ámbito: LATAM, España, Estados Unidos. El cuerpo es un bloque titulado «texto legal pendiente», con apartados vacíos de ejemplo (responsable, datos que se piden, conservación, derechos). La casilla del registro enlaza a Consentimiento en el ámbito que coincida con el idioma, sin bloquear el cambio de ámbito.

### 6.12 Curso completado

No es una ruta nueva obligatoria: es el estado de 6.8 cuando los seis badges están en Completado. Incluye el ticket dentado con el nombre del alumno, el nombre del curso y la acción Descargar certificado. Título de cierre propio, por ejemplo «Curso completado», sobre una banda fotográfica o de color, en el espíritu del cierre de `07-booking-cierre.png`.

---

## 7. Componentes que deben repetirse

Definirlos una vez y usarlos en todas las pantallas:

- Cabecera anónima y cabecera con sesión.
- Menú lámina (mobile) y barra (desktop).
- Botón primario, secundario y deshabilitado.
- Campo de formulario con etiqueta, ayuda y error.
- Badge Vigente, Caducada, Sin acceso, Completado, Pendiente, No publicado, En revisión, Publicada.
- Fila de módulo.
- Bloque de vídeo.
- Fila de PDF.
- Acordeón de FAQ.
- Tarjeta de opinión.
- Ticket de certificado.
- Pie con idioma ES/EN y ámbitos legales.
- Mensaje de sistema (éxito o error) bajo la cabecera, uno a la vez.

---

## 8. Criterios de aceptación

La entrega está completa solo si se cumple todo esto:

- [ ] Las 12 pantallas de la sección 6 existen en mobile, tablet y desktop.
- [ ] Cada pantalla se diseñó primero en mobile y las anchuras mayores solo reorganizan esa misma información.
- [ ] No aparece compra, precio, carrito, calendario de entradas ni contenido de museo (artistas, obras, audioguía).
- [ ] No aparece el Django Admin ni un botón para que el alumno se marque un módulo como completado.
- [ ] El certificado no se puede accionar hasta que los seis módulos estén completados, y ese estado se ve.
- [ ] Registro pide exactamente los datos de la sección 2.3, con consentimiento obligatorio.
- [ ] Hay FAQ en la home, opiniones con estado de moderación, PDF múltiples y reproductor de vídeo no descargable.
- [ ] Se distinguen matrícula inexistente, vigente y caducada.
- [ ] Color y tipografía coinciden con la sección 3.2.
- [ ] Los textos de interfaz están en español y el control de idioma está en cabecera o pie.
- [ ] Los textos legales se reconocen como pendientes y permiten LATAM, España y Estados Unidos.
- [ ] En mobile no hay tablas con scroll horizontal ni acciones principales solo visibles al pasar el cursor.
