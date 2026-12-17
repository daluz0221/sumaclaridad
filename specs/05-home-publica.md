# SPEC 05 — Home pública

> **Estado:** Implementado
> **Depende de:** SPEC 01, SPEC 02, SPEC 03, SPEC 06, SPEC 06b
> **Fecha:** 2026-12-17
> **Objetivo:** Publicar en `/` la Home de la maqueta (pantalla 01), abierta a cualquier persona y con todo su contenido editable desde el admin.

---

## 1. Por qué existe esta spec

Hoy `/` no es una página: `RootRedirectView` redirige al login, al curso o al perfil según la sesión.
La SPEC 01 recoge el requisito del usuario (2026-12-14): la Home es pública y no redirige ni exige login. La sesión solo cambia la cabecera y los botones.

La SPEC 03 ya le dice al alumno que su opinión está "publicada en la página de inicio". Esa página todavía no existe.

La SPEC 05 de la hoja de ruta ("Sitio público y CMS ligero") se parte en dos. Decisión del usuario (2026-12-17):

- **SPEC 05 (esta):** Home pública, pantalla 01, con preguntas frecuentes y opiniones aprobadas.
- **SPEC 05b (futura):** páginas legales, pantalla 11 (privacidad, términos y consentimiento, para LATAM y España), enlaces legales y selector de ámbito del pie, y enlace al consentimiento en el registro.

La Home no depende de los textos legales, que aún no existen. Así se puede terminar sin esperarlos.

---

## 2. Alcance

**Dentro:**

- App `apps/pages` (hoy vacía): modelos, migraciones, admin, servicios y vista de la Home.
- `/` muestra la Home a todo el mundo. Se retira `RootRedirectView`.
- Las siete secciones de `maqueta_sumaclaridad/01-home.html`: portada, "Para quién es", "Cómo funciona", índice de módulos, opiniones, preguntas frecuentes y cierre.
- Todo el contenido editable desde el admin en una sola pantalla ("Página de inicio"): textos, títulos, listas e imágenes. Son fijos los textos de los botones y lo que genera el sistema (numeración e iconos).
- Curso destacado elegido en el admin, con respaldo automático.
- Marcador `{modulos}` en los textos, que se sustituye por el número real de módulos publicados, y forma `[con uno|con varios]` para que la frase concuerde cuando solo hay un módulo.
- Listas con máximo: 4 datos de portada, 4 datos del curso y 4 pasos. El admin muestra una advertencia e impide guardar de más. Las preguntas frecuentes no tienen límite.
- Interruptor en el admin para mostrar u ocultar la sección de opiniones.
- Carrusel con las 6 opiniones aprobadas más recientes, firmadas con nombre, inicial y cargo.
- Campo nuevo "resumen" en cada módulo, con una frase común de respaldo.
- Tres situaciones del visitante: anónimo, con acceso al curso destacado y con sesión pero sin acceso.
- Contenido inicial con los textos de la maqueta, cargado por migración.
- Curso de ejemplo con el título "Suma Claridad": el comando `seed_jefes_a_punto` pasa a ser `seed_suma_claridad` y crea un solo módulo, no seis.
- Acordeón de preguntas frecuentes (`data-single`) en `static/js/app.js`.
- Enlace "Inicio" marcado en la cabecera y enlace a las preguntas frecuentes en el menú lámina y en el pie.
- README y actualización de `specs/pendientes-para-afinar.md`.
- Verificación visual con Claude in Chrome a 390, 768 y 1280 px.

**Fuera (para specs futuras):**

- Retirar el nombre anterior del curso del resto del repo: título del README, asunto del correo de recuperación, remitente por defecto, nombre de la base de datos, ayuda de `Resource.pdf_ref` y datos de los tests.
- Renombrar o borrar los cursos que ya existan en una base de datos. Se hace a mano desde el admin.
- Páginas legales, enlaces legales y selector de ámbito del pie, y enlace al consentimiento (SPEC 05b).
- Aviso al alumno de que su nombre y su cargo salen con la opinión. Se cubre en el texto de consentimiento de la SPEC 05b.
- Página "About" aparte. La maqueta la resuelve como sección de la Home ("Para quién es").
- Versión en inglés del contenido de la Home.
- SEO: meta descripción editable, Open Graph, `sitemap.xml` y `robots.txt`.
- Servir las imágenes de la Home en producción desde S3 (`specs/pendientes-para-afinar.md`, punto 6).
- Formulario de contacto y WhatsApp (`specs/pendientes-para-afinar.md`, punto 10).
- Banner de cookies y GA4.
- Elegir a mano qué opiniones salen en la Home.
- Vista previa antes de publicar los cambios.

---

## 3. Modelo de datos

### 3.1 `apps/pages/models.py`

`HomePage` es un registro único (pk=1), con el mismo patrón que `ReviewSettings` (SPEC 03).
Los textos de la maqueta son los valores por defecto de los campos.

```python
class HomePage(models.Model):
    # Curso
    curso_destacado = models.ForeignKey('catalog.Course', null=True, blank=True,
                                        on_delete=models.SET_NULL, related_name='+')
    # 1. Portada
    hero_titulo_inicio_es = models.CharField(max_length=40)      # "Suma"
    hero_titulo_destacado_es = models.CharField(max_length=40)   # "Claridad" (peso 600)
    hero_texto_es = models.CharField(max_length=220)
    hero_imagen = models.ImageField(upload_to='public/home/', blank=True)
    # 2. Para quién es
    curso_antetitulo_es = models.CharField(max_length=60, blank=True)   # "El curso"
    curso_titulo_es = models.CharField(max_length=80)                   # "Para quién es"
    curso_texto_es = models.TextField()                                 # párrafos separados por línea en blanco
    curso_imagen = models.ImageField(upload_to='public/home/', blank=True)
    curso_imagen_alt_es = models.CharField(max_length=160, blank=True)
    curso_dato_ancho_es = models.CharField(max_length=160, blank=True)  # fila ancha "✦ Certificado…"
    # 3. Cómo funciona
    pasos_titulo_es = models.CharField(max_length=80)
    pasos_texto_es = models.TextField(blank=True)
    # 4. Índice de módulos
    modulos_titulo_es = models.CharField(max_length=80)                 # "Los {modulos} módulos"
    modulos_texto_es = models.TextField(blank=True)
    modulos_resumen_comun_es = models.CharField(max_length=160, blank=True)
    modulos_nota_anonimo_es = models.CharField(max_length=160, blank=True)
    modulos_nota_sin_acceso_es = models.CharField(max_length=160, blank=True)
    # 5. Opiniones
    mostrar_opiniones = models.BooleanField(default=True)
    opiniones_antetitulo_es = models.CharField(max_length=60, blank=True)
    opiniones_titulo_es = models.CharField(max_length=80)
    # 6. Preguntas frecuentes
    faq_antetitulo_es = models.CharField(max_length=60, blank=True)
    faq_titulo_es = models.CharField(max_length=80)
    # 7. Cierre
    cierre_titulo_inicio_es = models.CharField(max_length=40)           # "Tu equipo,"
    cierre_titulo_destacado_es = models.CharField(max_length=40)        # "a punto" (peso 600)
    cierre_imagen = models.ImageField(upload_to='public/home/', blank=True)

    @classmethod
    def load(cls): ...  # get_or_create(pk=1)


class HomeHeroFact(models.Model):   # datos de la portada · máximo 4
    home = models.ForeignKey(HomePage, on_delete=models.CASCADE, related_name='hero_facts')
    order = models.PositiveSmallIntegerField(default=1)
    etiqueta_es = models.CharField(max_length=40)    # "Formato"
    valor_es = models.CharField(max_length=60)       # "Curso virtual"


class HomeFact(models.Model):       # datos del curso · máximo 4
    home = models.ForeignKey(HomePage, on_delete=models.CASCADE, related_name='facts')
    order = models.PositiveSmallIntegerField(default=1)
    valor_es = models.CharField(max_length=10)       # "≈25′"
    texto_es = models.CharField(max_length=120)


class HomeStep(models.Model):       # pasos · máximo 4
    home = models.ForeignKey(HomePage, on_delete=models.CASCADE, related_name='steps')
    order = models.PositiveSmallIntegerField(default=1)
    titulo_es = models.CharField(max_length=60)
    texto_es = models.CharField(max_length=200)
    pie_es = models.CharField(max_length=40, blank=True)   # "Cuenta" → "Paso 01 · Cuenta"


class FaqItem(models.Model):        # sin máximo
    home = models.ForeignKey(HomePage, on_delete=models.CASCADE, related_name='faqs')
    order = models.PositiveSmallIntegerField(default=1)
    pregunta_es = models.CharField(max_length=200)
    respuesta_es = models.TextField()
    activa = models.BooleanField(default=True)           # publicada o no
    mostrar_en_home = models.BooleanField(default=True)  # sale en la Home si además está activa
```

Los cuatro modelos de lista usan `ordering = ['order', 'id']`.

### 3.2 `apps/catalog/models.py`

Dos campos nuevos en `Module`, con la convención `_es` / `_en` de ese modelo:

```python
resumen_es = models.CharField(max_length=160, blank=True)
resumen_en = models.CharField(max_length=160, blank=True)

def localized_resumen(self, lang='es'): ...  # igual que localized_intro
```

### 3.3 Migraciones

- `apps/catalog/migrations/0006_module_resumen.py`: los dos campos.
- `apps/pages/migrations/0001_initial.py`: los cinco modelos.
- `apps/pages/migrations/0002_contenido_inicial.py`: crea el registro `HomePage` y las listas con los textos de la maqueta. Elige como curso destacado el de slug `suma-claridad`, si existe; si no, deja el campo vacío. No crea ningún curso. Depende de `catalog.0006`.

### 3.4 Servicios

`apps/pages/services.py` (firmas, sin implementación):

```python
def curso_de_la_home(home) -> Course | None   # el destacado si se puede mostrar; si no, el primero que se pueda
def con_marcadores(texto, modulos, dos_cifras=False) -> str
def estado_visitante(user, course) -> str     # 'anonimo' | 'con-acceso' | 'sin-acceso'
```

`apps/reviews/services.py`:

```python
def nombre_publico(user) -> str   # "ana torres" → "Ana T."
```

### 3.5 Reglas

**Curso que se puede mostrar en la Home:** publicado y con al menos un módulo publicado. Un curso con 0 módulos no se puede mostrar. Donde esta spec dice "curso publicado" al hablar de la Home, se entiende con esta condición.

**Marcador `{modulos}`:**

- Cuenta los módulos publicados del curso de la Home.
- Funciona en todos los campos de texto de `HomePage` y de sus listas.
- Se sustituye con `str.replace`. Cualquier otra llave del texto se deja igual.
- En `HomeFact.valor_es` sale con dos cifras ("06"), como en la maqueta. En los demás, sin ceros ("6").
- Sin ningún curso que se pueda mostrar cuenta 0 módulos: se sustituye por nada y se juntan los espacios: "Los {modulos} módulos" → "Los módulos". Un dato cuyo valor quede vacío no se muestra.

**Singular y plural, `[con uno|con varios]`:**

- Con exactamente 1 módulo se usa la parte izquierda. Con 0, o con 2 o más, la derecha.
- Se puede usar varias veces en un texto y en los mismos campos que `{modulos}`. El marcador funciona dentro de las dos partes.
- Se resuelve antes que `{modulos}`.
- Solo cuenta si hay corchetes con una única barra dentro. Un texto con corchetes sin barra se deja igual. No se pueden anidar.
- Ejemplo: "[El módulo|Los {modulos} módulos]" → "El módulo" con 1, "Los 6 módulos" con 6, "Los módulos" con 0.

**Situación del visitante respecto al curso de la Home:**

| Situación | Quién | Botones de portada | Botón de cierre | Enlace de cada módulo | Nota bajo la lista |
| --- | --- | --- | --- | --- | --- |
| `anonimo` | Sin sesión | "Crear cuenta" y "Entrar" | "Crear cuenta" | Login con `?next=` al módulo | `modulos_nota_anonimo_es` |
| `con-acceso` | Staff, superusuario o matrícula vigente en ese curso | "Ir al curso" y "Mi cuenta" | "Ir al curso" | Detalle del módulo | Ninguna |
| `sin-acceso` | Con sesión, sin matrícula vigente en ese curso | "Ver mi matrícula" y "Mi cuenta" | "Ver mi matrícula" | `/accounts/profile/#matricula` | `modulos_nota_sin_acceso_es` |

"Ir al curso" lleva a la pantalla 08 del curso de la Home. "Ver mi matrícula" lleva a `/accounts/profile/#matricula`.
Sin ningún curso publicado, "Ir al curso" lleva a `curso:home`, y solo cuenta como `con-acceso` el staff.

**Texto de cada módulo:** `resumen_es` del módulo. Si está vacío, `modulos_resumen_comun_es`.

**Autor de una opinión:** primera palabra del nombre e inicial en mayúscula de la segunda, con punto. "Ana María Torres" → "Ana M.". Con una sola palabra, solo esa palabra. La primera letra del nombre sale siempre en mayúscula y el resto como está guardado: "ana torres" → "Ana T.". Debajo, el cargo (`User.position`). Nunca se muestra el email.

**Secciones que se ocultan solas:**

| Sección | Se oculta si |
| --- | --- |
| Cómo funciona | No hay pasos |
| Índice de módulos | No hay ningún curso publicado con módulos publicados |
| Opiniones | `mostrar_opiniones` es `False`, o no hay opiniones aprobadas |
| Preguntas frecuentes | No hay preguntas activas con "Mostrar en home" |

**Textos iniciales** (los demás se copian tal cual de `01-home.html`). En la tabla, `\|` es una barra normal:

| Texto de la maqueta | Texto inicial |
| --- | --- |
| "6 módulos" (dato de portada) | "[1 módulo\|{modulos} módulos]" |
| "06" (dato del curso) | "{modulos}" |
| "módulos, con un orden de lectura sugerido" | "[módulo\|módulos, con un orden de lectura sugerido]" |
| "Certificado descargable al completar los seis módulos." | "Certificado descargable al completar [el módulo\|los {modulos} módulos]." |
| "Se habilita cuando los seis módulos figuran como completados." | "Se habilita cuando [el módulo figura como completado\|los {modulos} módulos figuran como completados]." |
| "Los seis módulos" | "[El módulo\|Los {modulos} módulos]" |
| "Los seis módulos del curso. Cada uno tiene…" | "[El módulo del curso. Tiene\|Los {modulos} módulos del curso. Cada uno tiene]…" |
| "Cuando los seis lo estén…" | "Cuando [lo esté\|los {modulos} lo estén]…" |
| "Introducción, vídeo, texto y PDF. Contenido pendiente del cliente." | "Introducción, vídeo, texto y PDF." |
| (no existe) nota sin acceso | "Para abrir un módulo necesitas una matrícula vigente." |

---

## 4. Plan de implementación

Cada paso deja la app funcional y los tests en verde.

1. **Modelos y contenido inicial.**
   - `Module.resumen_es` y `resumen_en` con `localized_resumen()`, y su migración.
   - Los cinco modelos de `apps/pages/models.py` y la migración `0001_initial.py`.
   - Migración `0002_contenido_inicial.py` según la sección 3.5.
   - Tests nuevos:
     - tras migrar hay un `HomePage`, 4 datos de portada, 4 datos del curso, 4 pasos y 5 preguntas;
     - `HomePage.load()` devuelve siempre el mismo registro, y lo crea con los textos por defecto si falta.
2. **Curso de ejemplo.**
   - `apps/catalog/management/commands/seed_jefes_a_punto.py` pasa a llamarse `seed_suma_claridad.py`. El curso se crea con slug `suma-claridad`, `titulo_es` y `titulo_en` "Suma Claridad", y las descripciones de ejemplo sin el nombre anterior.
   - El comando crea **un solo módulo**, "Bienvenida e introducción" (slug `bienvenida`), con sus cuatro recursos de ejemplo: un vídeo, un texto y dos PDF. Los otros cinco módulos se quitan del comando.
   - El comando no borra módulos. Si el curso ya tiene más, se conservan.
   - Si `HomePage` no tiene curso destacado, el comando le asigna este. Si ya tiene uno, no lo toca.
   - `SeedJefesAPuntoTests` (`apps/catalog/tests.py`) se adapta al nombre nuevo.
   - Tests nuevos:
     - el curso creado se titula "Suma Claridad" y tiene un módulo con cuatro recursos;
     - ejecutarlo dos veces no duplica el curso ni el módulo, y conserva los módulos añadidos a mano;
     - el comando rellena el curso destacado vacío y respeta el ya elegido.
3. **Admin.**
   - `HomePageAdmin`, "Página de inicio": registro único, sin borrar y sin añadir si ya existe. Guarda siempre con `pk=1`, como `ReviewSettingsAdmin`.
   - Un `fieldset` por sección de la Home, en el orden de la página. El primero explica el marcador `{modulos}` y la forma `[con uno|con varios]`, con un ejemplo de cada uno.
   - `curso_destacado` indica en su ayuda qué curso se está usando si el campo está vacío o el elegido no está publicado.
   - Las cuatro listas como inlines. Las tres con máximo llevan `max_num=4`, `validate_max=True` y la advertencia siempre visible en su título: "Pasos (máximo 4: con más se rompe el diseño)".
   - `resumen_es` y `resumen_en` en `ModuleAdmin`.
   - Tests nuevos:
     - un POST con 5 pasos no guarda y muestra el error; con 4, guarda;
     - la advertencia aparece en la pantalla de edición;
     - no se puede crear un segundo registro ni borrar el existente.
4. **Servicios.**
   - `curso_de_la_home`, `con_marcadores`, `estado_visitante` y `nombre_publico`, según las secciones 3.4 y 3.5.
   - Tests nuevos:
     - curso destacado publicado, despublicado, sin elegir y sin ningún curso publicado;
     - el marcador con 6, con 0 y con dos cifras; un texto con otras llaves queda igual;
     - la forma `[con uno|con varios]` con 0, 1 y 6 módulos, dos veces en el mismo texto, y un texto con corchetes sin barra, que queda igual;
     - los textos iniciales con un solo módulo no contienen "1 módulos" ni "Los 1";
     - las tres situaciones del visitante, incluidas matrícula caducada, matrícula vigente en otro curso y staff;
     - `nombre_publico` con dos palabras, tres, una, espacios de más y minúsculas.
5. **Ruta `/`, portada y "Para quién es".**
   - `HomeView` en `apps/pages/views.py` y plantilla `templates/pages/home.html`. `core/urls.py` la sirve en `/` y conserva el nombre `root`, que ya usan la cabecera y la pantalla 05.
   - Se borran `RootRedirectView` y `RootRedirectTests`.
   - `templates/base.html`: bloque nuevo `full_title` que envuelve todo el `<title>`. La Home usa "Suma Claridad · Curso virtual para quienes dirigen equipos".
   - Cabecera oscura con "Inicio" marcado (`nav_current = 'inicio'`) en el menú de escritorio y en el menú lámina.
   - Sección `hero`: datos, título en dos partes, texto y botones según el visitante.
   - Con `hero_imagen`, la foto va en `hero__media` con un degradado oscuro encima para que el texto se lea. Sin ella, el degradado de `styles.css` y sin el rótulo "Fotografía pendiente del cliente".
   - Sección `about`: textos, `facts`, fila ancha y arco. Con `curso_imagen`, la foto dentro del arco con su texto alternativo. Sin ella, el arco vacío, decorativo y sin rótulo.
   - Tests nuevos:
     - `/` responde 200 a un anónimo, a un alumno con matrícula, a uno sin matrícula y al staff;
     - cada situación muestra sus botones con sus enlaces;
     - un cambio de texto en el admin se ve en la Home;
     - sin imágenes no aparece ningún rótulo "pendiente del cliente".
6. **"Cómo funciona" e índice de módulos.**
   - Pasos con número de dos cifras según su posición y pie "Paso {NN} · {pie_es}".
   - `module-list module-list--nobadge` con los módulos publicados del curso de la Home, también para el staff. Número, título, resumen y enlace según el visitante.
   - Nota bajo la lista según el visitante.
   - Tests nuevos:
     - los módulos sin publicar no salen, tampoco para el staff;
     - el enlace de cada módulo en las tres situaciones;
     - resumen propio, y frase común si está vacío;
     - sin pasos o sin módulos, la sección no aparece.
7. **Opiniones, preguntas frecuentes y cierre.**
   - Carrusel con `Review.objects.para_home()[:6]`, texto completo y autor según la sección 3.5. Con una sola opinión, sin controles (el JS ya lo hace).
   - Preguntas frecuentes con `<details>`, la primera abierta. El acordeón de la maqueta (`data-single`) se añade a `static/js/app.js`.
   - Cierre `finale` con título en dos partes, foto opcional (mismo criterio que la portada) y botón según el visitante.
   - Pie con `from="exhibicion"`.
   - Tests nuevos:
     - con 7 opiniones aprobadas salen 6, las de revisión más reciente;
     - con `mostrar_opiniones=False`, o sin opiniones aprobadas, la sección no aparece;
     - el autor sale como "Ana T." con su cargo, y el HTML no contiene su apellido ni su email;
     - una pregunta inactiva no sale, y sin preguntas activas no hay sección;
     - el texto de una opinión con HTML se escapa.
8. **Enlaces a las preguntas frecuentes.**
   - `templates/partials/header.html`: `sheet__foot` con el enlace "Preguntas frecuentes" a `/#faq`, como en la maqueta.
   - `templates/partials/footer.html`: grupo `site-footer__group` solo con el enlace "Preguntas frecuentes". El título "Legal", los tres enlaces legales y el ámbito llegan con la SPEC 05b.
   - Test nuevo: los dos enlaces aparecen en la Home y en el login.
9. **README y pendientes.**
   - README: la URL `/` deja de describir redirecciones. Se documenta el comando `seed_suma_claridad`. Sección nueva "Página de inicio" con el admin, el marcador `{modulos}`, la forma `[con uno|con varios]`, los máximos, el curso destacado y el interruptor de opiniones. Se actualiza la nota de la sección "Opiniones" que dice que la Home no existe.
   - `specs/pendientes-para-afinar.md`, punto 6: añadir las tres imágenes de `HomePage`.
10. **Verificación visual.**
   - Para comparar con la maqueta, que enseña seis módulos, crear cinco módulos de prueba además del que trae el comando, y borrarlos al terminar.
   - Con Claude in Chrome, comparar la Home con `01-home.html` en sus tres estados (sin opiniones, con dos opiniones y con sesión) a 390, 768 y 1280 px. Revisar también la situación `sin-acceso`, que la maqueta no tiene.
   - Comprobar a mano: el carrusel avanza y retrocede, al abrir una pregunta se cierra la otra, y los enlaces a `#faq` llegan a la sección.
   - Probar una foto clara en la portada y en el cierre: el texto se lee.
   - Corregir en las plantillas las diferencias de estructura o de clases. `static/css/styles.css` no se toca.

---

## 5. Criterios de aceptación

- [ ] `docker compose exec web python manage.py test` pasa sin fallos.
- [ ] `makemigrations --check` no detecta cambios pendientes.
- [ ] `static/css/styles.css` sigue siendo idéntico byte a byte a `maqueta_sumaclaridad/css/styles.css`.
- [ ] `/` responde 200 y muestra la Home sin sesión, con sesión sin matrícula, con matrícula vigente y como staff. Nunca redirige.
- [ ] `RootRedirectView` ya no existe en el código.
- [ ] En una base de datos recién migrada, la Home muestra los textos de la maqueta sin tocar el admin.
- [ ] `python manage.py seed_suma_claridad` crea un curso titulado "Suma Claridad" con un solo módulo, y `seed_jefes_a_punto` ya no existe.
- [ ] Cada texto de la Home, salvo los botones y la numeración, se puede cambiar desde "Página de inicio" en el admin y el cambio se ve al recargar.
- [ ] En el admin no se puede crear una segunda "Página de inicio" ni borrar la existente.
- [ ] Las listas de datos de portada, datos del curso y pasos muestran la advertencia del máximo y no permiten guardar un quinto elemento.
- [ ] Al publicar o despublicar un módulo del curso destacado, todas las cifras con `{modulos}` cambian sin editar textos.
- [ ] Con un solo módulo publicado, la Home dice "1 módulo" y "El módulo". En ningún sitio se lee "1 módulos" ni "Los 1".
- [ ] Sin curso destacado, o con uno despublicado o sin módulos publicados, la Home usa el primer curso publicado que tenga módulos publicados.
- [ ] Sin ningún curso publicado, la Home responde 200, no muestra el índice de módulos y ningún texto contiene "{modulos}" ni una forma `[…|…]` sin resolver.
- [ ] Un anónimo que pulsa un módulo llega al login y, tras entrar con matrícula vigente, a ese módulo.
- [ ] Un usuario con sesión y sin matrícula vigente en el curso destacado ve "Ver mi matrícula", y ningún enlace de la lista de módulos lo lleva a "Acceso denegado".
- [ ] Un módulo con resumen lo muestra. Sin resumen, muestra la frase común.
- [ ] La Home muestra como mucho 6 opiniones, todas aprobadas.
- [ ] Al desactivar "Mostrar opiniones" en el admin, la sección desaparece. Al activarlo, vuelve.
- [ ] El HTML de la Home no contiene el email ni el apellido completo de quien firma una opinión.
- [ ] Al abrir una pregunta frecuente se cierra la que estaba abierta.
- [ ] Sin imágenes cargadas, la Home no muestra ningún rótulo "pendiente del cliente".
- [ ] Con una foto clara en la portada y en el cierre, el texto se lee.
- [ ] "Inicio" sale marcado en la cabecera de la Home. "Preguntas frecuentes" aparece en el menú lámina y en el pie.
- [ ] Las capturas de Django y de la maqueta a 390, 768 y 1280 px no tienen diferencias de estructura. Solo varían las cifras, los rótulos de foto pendiente, las notas de la maqueta y los enlaces legales del pie.

---

## 6. Decisiones

- **Sí:** partir la SPEC 05 en Home (05) y legales (05b). La Home no espera a los textos legales, y cada mitad se revisa mejor.
- **No:** partirla en "Home fija" y "contenido editable". Obliga a tocar dos veces las mismas plantillas.
- **Sí:** un curso destacado elegido en el admin. La maqueta presenta un solo curso.
- **No:** mostrar todos los cursos publicados. La maqueta no tiene ese diseño.
- **Sí:** si falta el curso destacado o no está publicado, se usa el primero publicado. La Home nunca sale rota.
- **Sí:** un curso con 0 módulos publicados no se muestra en la Home, ni como destacado ni como respaldo. Decisión del usuario (2026-12-17). Impedir que se publique en el admin sigue en `specs/pendientes-para-afinar.md`, punto 5.
- **Sí:** la firma de una opinión empieza en mayúscula aunque el nombre se guardara en minúsculas. Decisión del usuario (2026-12-17).
- **Sí:** todo el contenido es editable. Decisión del usuario, frente a la recomendación de dejar fijos los pasos, los datos y los títulos.
- **Sí:** los textos de los botones son fijos. Dependen de la sesión y deben coincidir con la cabecera.
- **Sí:** máximo de 4 en datos de portada, datos del curso y pasos, con advertencia visible y bloqueo al guardar. `styles.css` reparte esas listas en 4 columnas.
- **No:** solo advertir y dejar guardar. El diseño roto se vería en la web pública.
- **Sí:** marcador `{modulos}`. Las cifras no pueden contradecir la lista de módulos.
- **Sí:** con cifra ("Los 6 módulos") en lugar de letra ("Los seis módulos"). Se calcula sin una tabla de números en letra.
- **Sí:** forma `[con uno|con varios]` para el singular. Decisión del usuario (2026-12-17). Permite cambiar también el artículo y el verbo ("El módulo figura" / "Los 6 módulos figuran").
- **No:** quitar la "s" automáticamente cuando hay un módulo. Daría "Los 1 módulo".
- **No:** marcador para los meses de acceso. Son 6 fijos en `Enrollment.calculate_expiration_date()`.
- **Sí:** título de portada y de cierre en dos campos (inicio y destacado). En la maqueta la parte en peso 600 es "Claridad" en una y "a punto" en la otra, así que no sirve la regla de "la última palabra" de la pantalla 08.
- **Sí:** un resumen por módulo, con frase común de respaldo. Decisión del usuario: vende mejor el curso.
- **No:** reutilizar la introducción del módulo. Es contenido del curso privado y hoy dice "STUB".
- **Sí:** la Home solo en español, con sufijo `_es` en los campos. Añadir el inglés será una migración sencilla.
- **Sí:** `Module.resumen_en` sí se crea, por coherencia con los demás campos de ese modelo.
- **Sí:** 6 opiniones, la última de cada alumno. Los puntos del carrusel caben en el móvil.
- **Sí:** cada pregunta frecuente tiene dos casillas: `activa` (se publica) y `mostrar_en_home` (sale en la Home). La Home solo muestra las que tienen las dos. Decisión del usuario (2026-12-17). La página propia de preguntas frecuentes queda en `specs/pendientes-para-afinar.md`, punto 14.
- **Sí:** interruptor para ocultar las opiniones. Petición del usuario.
- **Sí:** autor como "Ana T." con su cargo, como en la maqueta. Expone pocos datos.
- **No:** avisar en la pantalla 10 de cómo se firma la opinión. Decisión del usuario: se cubre en los textos legales de la SPEC 05b.
- **Sí:** sin foto, fondo sin rótulo. "Fotografía pendiente del cliente" no es presentable ante visitantes.
- **Sí:** quien tiene sesión pero no acceso va a su matrícula. Evita el callejón de "Acceso denegado".
- **Sí:** el staff ve en la Home solo los módulos publicados. Es la página pública y debe ver lo mismo que un visitante.
- **Sí:** contenido inicial por migración. La Home sale completa en cualquier entorno.
- **No:** un comando aparte. Habría que acordarse de ejecutarlo.
- **Sí:** el curso de ejemplo se llama "Suma Claridad". Decisión del usuario (2026-12-17): el nombre anterior va a desaparecer.
- **Sí:** el comando crea un solo módulo. Decisión del usuario (2026-12-17).
- **No:** que una migración renombre los cursos existentes. Cambiaría sus URL (`/curso/<slug>/`) sin avisar.
- **Sí:** las listas son inlines de "Página de inicio". Todo se edita en una sola pantalla.

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| La Home publica el nombre, la inicial y el cargo de alumnos a los que no se les avisó | Antes de salir a producción debe estar la SPEC 05b. Mientras tanto, "Mostrar opiniones" se puede desactivar |
| La pantalla 10 dice "Publicada en la página de inicio", pero la opinión no sale: no está entre las 6 más recientes o la sección está oculta | Aceptado por ahora. Si molesta, se cambia el texto de la pantalla 10 en otra spec |
| Las imágenes de la Home no se sirven con `DEBUG=False` | Ya pasa con `Course.image`. Se resuelve con el punto 6 de pendientes, antes de producción |
| Un texto largo rompe el diseño, sobre todo los títulos de portada y cierre | `max_length` corto en esos campos. El título de la portada no parte en varias líneas (`white-space: nowrap`) |
| Una foto clara deja ilegible el texto de la portada o del cierre | Degradado oscuro encima de la foto, comprobado en el paso 10 |
| En una base de datos con cursos anteriores no existe `suma-claridad`, y el respaldo podría elegir un curso vacío | Elegir el curso destacado en el admin tras migrar. La ayuda del campo indica cuál se está usando |
| El equipo escribe mal la forma `[con uno\|con varios]` (sin cerrar, o con dos barras) | El texto se muestra tal cual, sin error. La ayuda del admin trae un ejemplo |
| Alguien llega a `/#faq` sin preguntas activas | El enlace abre la Home por arriba. Sin error |

---

## Lo que **no** está en esta spec

- Páginas legales, ámbito legal y enlace al consentimiento (SPEC 05b).
- Página "About" aparte.
- Contenido en inglés.
- SEO y datos para redes sociales.
- Imágenes en S3.
- Formulario de contacto y WhatsApp.
- Cookies y GA4.
- Selección manual de opiniones.
- Vista previa de cambios.

Cada uno, cuando llegue, va en su propia spec.
