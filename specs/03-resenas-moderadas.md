# SPEC 03 — Opiniones moderadas

> **Estado:** Implementada
> **Depende de:** SPEC 01, SPEC 02, SPEC 06
> **Fecha:** 2026-12-16
> **Objetivo:** Permitir que los alumnos escriban una opinión sobre el curso desde su cuenta (pantalla 10 y tarjeta "Tu opinión" del perfil), que el equipo la apruebe o la rechace en el admin y que quede lista la consulta de opiniones aprobadas para la Home.

---

## 1. Por qué existe esta spec

La SPEC 01 planteaba la SPEC 03 como "reseñas moderadas y formulario de contacto", con estrellas y texto.
Al revisar la maqueta aparecieron tres diferencias:

- La pantalla 10 (`maqueta_sumaclaridad/10-opinion.html`) no tiene estrellas: solo un texto de 20 a 600 caracteres.
- La maqueta no tiene ninguna pantalla de contacto, ni formulario, ni enlace de WhatsApp o de correo. El brief de diseño tampoco lo menciona.
- La maqueta no tiene estado "rechazada": el alumno solo ve "no enviada", "en revisión" y "publicada".

Decisión del usuario (2026-12-16): esta spec queda solo para las opiniones.
El formulario de contacto pasa a una spec propia (se anota en `specs/pendientes-para-afinar.md`).

Se mantiene el número 03 de la hoja de ruta de la SPEC 01, como acordó la SPEC 06 ("Las SPEC 03, 04 y 05 siguen pendientes con su número").

En la interfaz se dice "opinión", como en la maqueta. En el código, la app ya se llama `reviews` y el modelo será `Review`.

---

## 2. Alcance

**Dentro:**

- App `apps/reviews` (hoy vacía): modelos `Review` y `ReviewSettings`, migración inicial, servicios, admin, formulario, vista y URL.
- Opinión solo de texto, de 20 a 600 caracteres, general de la plataforma (sin curso).
- Estados `pendiente`, `aprobada` y `rechazada`.
- Regla "quién puede opinar", configurable en el admin con una sola opción de una lista (`ReviewSettings`). Por defecto: matrícula activada alguna vez.
- Una opinión pendiente como máximo por usuario. Con la última opinión aprobada o rechazada, puede enviar otra. Las anteriores se conservan.
- Moderación en el admin: lista filtrable por estado, acciones masivas "Aprobar" y "Rechazar", y registro de quién revisó y cuándo. El texto es de solo lectura.
- Pantalla 10 "Tu opinión" en `/accounts/opinion/`, con los estados de la maqueta más "rechazada" y "sin permiso".
- Contador de caracteres (`data-counter`) en `static/js/app.js`, tomado de la maqueta.
- Botón de cerrar (`sysmsg__close`) en los avisos de `templates/base.html`, como en la maqueta.
- Tarjeta "Tu opinión" en el perfil (`templates/accounts/profile.html`).
- Consulta `Review.objects.para_home()`, con tests, para que la Home (SPEC 05) muestre las opiniones aprobadas.
- README y punto nuevo en `specs/pendientes-para-afinar.md` para el formulario de contacto.
- Verificación visual con Claude in Chrome a 390, 768 y 1280 px.

**Fuera (para specs futuras):**

- Formulario de contacto, enlace `wa.me` y copia al correo del negocio (spec propia; ver `specs/pendientes-para-afinar.md`).
- Puntuación con estrellas.
- Bloque de opiniones de la Home y su carrusel (SPEC 05). Esta spec solo deja la consulta.
- Correo al equipo cuando llega una opinión nueva, y correo al alumno cuando se aprueba o se rechaza (spec de correos, `specs/pendientes-para-afinar.md`, punto 3).
- Motivo del rechazo visible para el alumno.
- Opiniones ligadas a un curso concreto.
- Edición del texto por parte del admin o del alumno.
- reCAPTCHA y límite de envíos por tiempo.

---

## 3. Modelo de datos

Modelos nuevos en `apps/reviews/models.py`. Migración: `apps/reviews/migrations/0001_initial.py`.

```python
class Review(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = 'pendiente', 'Pendiente'
        APROBADA = 'aprobada', 'Aprobada'
        RECHAZADA = 'rechazada', 'Rechazada'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews')
    texto = models.TextField()                      # 20–600 caracteres, sin espacios al principio ni al final
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE, db_index=True)
    creada_en = models.DateTimeField(auto_now_add=True)
    revisada_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name='+')
    revisada_en = models.DateTimeField(null=True, blank=True)

    objects = ReviewQuerySet.as_manager()

    class Meta:
        ordering = ['-creada_en']
        verbose_name = 'opinión'
        verbose_name_plural = 'opiniones'


class ReviewQuerySet(models.QuerySet):
    def pendientes(self): ...
    def aprobadas(self): ...
    def para_home(self): ...
    # La última opinión aprobada de cada usuario activo (por creada_en),
    # ordenadas de la revisión más reciente a la más antigua (-revisada_en).


class ReviewSettings(models.Model):
    """Configuración de opiniones. Un único registro (pk=1)."""

    class QuienPuedeOpinar(models.TextChoices):
        REGISTRADOS = 'registrados', 'Cualquier usuario registrado'
        MATRICULA_ACTIVADA = 'matricula_activada', 'Matrícula activada (vigente o caducada)'
        MATRICULA_VIGENTE = 'matricula_vigente', 'Solo matrícula vigente'
        CURSO_TERMINADO = 'curso_terminado', 'Curso terminado (con certificado emitido)'

    quien_puede_opinar = models.CharField(max_length=20, choices=QuienPuedeOpinar.choices,
                                          default=QuienPuedeOpinar.MATRICULA_ACTIVADA)

    @classmethod
    def load(cls): ...  # get_or_create(pk=1)

    class Meta:
        verbose_name = 'configuración de opiniones'
        verbose_name_plural = 'configuración de opiniones'
```

Reglas de cada nivel (alguna matrícula del usuario lo cumple):

| Nivel | Condición |
| --- | --- |
| `registrados` | Usuario autenticado, sin más requisitos |
| `matricula_activada` | `Enrollment.active_access=True` (cubre `in_effect()` y `expired()`) |
| `matricula_vigente` | `Enrollment.objects.in_effect()` |
| `curso_terminado` | Existe un `Certificate` en alguna de sus matrículas |

Servicios en `apps/reviews/services.py` (firmas, sin implementación):

```python
def puede_opinar(user) -> bool                # aplica el nivel de ReviewSettings.load()
def ultima_opinion(user) -> Review | None     # la más reciente por creada_en
def puede_enviar(user) -> bool                # puede_opinar(user) y la última no está pendiente
def aviso_sin_permiso() -> str                # texto según el nivel actual (tabla siguiente)
```

Textos para quien no tiene permiso:

| Nivel | Texto |
| --- | --- |
| `matricula_activada` | "Podrás dejar tu opinión cuando tengas acceso al curso." |
| `matricula_vigente` | "Podrás dejar tu opinión mientras tengas acceso vigente al curso." |
| `curso_terminado` | "Podrás dejar tu opinión cuando completes el curso y recibas tu certificado." |

Contexto de la vista de la pantalla 10 y de la tarjeta del perfil:

```python
{
    'opinion_estado': 'no-enviada' | 'pendiente' | 'publicada' | 'rechazada',  # según ultima_opinion()
    'ultima_opinion': Review | None,
    'puede_enviar': bool,
    'aviso_sin_permiso': str | None,   # solo si puede_opinar() es False
}
```

Convenciones:

- `aprobada` se muestra como "Publicada" (`badge--publicada`) y `pendiente` como "En revisión" (`badge--en-revision`). Las dos insignias ya existen en `styles.css`.
- `rechazada` no tiene insignia: solo el texto "El equipo revisó tu opinión y no se publicará.".
- Fechas con el formato de la SPEC 06: `|date:"j M Y"|lower` → `8 nov 2026`.
- Los nombres de los campos van en español (`texto`, `estado`, `revisada_por`), como en `ModuleCompletion`.

---

## 4. Plan de implementación

Cada paso deja la app funcional y los tests en verde.

1. **Modelos y migración.**
   - `Review`, `ReviewQuerySet` (`pendientes()`, `aprobadas()`; `para_home()` llega en el paso 2) y `ReviewSettings` con `load()`, según la sección 3.
   - Migración `apps/reviews/migrations/0001_initial.py`.
   - Tests nuevos:
     - una opinión nueva nace `pendiente`;
     - `ReviewSettings.load()` crea el registro con `matricula_activada` la primera vez y devuelve el mismo después;
     - `pendientes()` y `aprobadas()` filtran bien.
2. **Reglas de negocio.**
   - `apps/reviews/services.py`: `puede_opinar`, `ultima_opinion`, `puede_enviar` y `aviso_sin_permiso`, según la sección 3.
   - `ReviewQuerySet.para_home()`: la última aprobada de cada usuario activo, ordenada por `-revisada_en`.
   - Tests nuevos:
     - cada nivel con un usuario que cumple y otro que no: sin matrícula, matrícula sin activar, vigente, caducada, desactivada y con certificado;
     - con una pendiente, `puede_enviar` es `False`; con la última aprobada o rechazada, `True`;
     - `para_home()` devuelve una sola opinión por usuario (la última aprobada), no incluye pendientes, rechazadas ni usuarios inactivos, y respeta el orden.
3. **Admin.**
   - `ReviewAdmin`:
     - `list_display`: usuario, extracto del texto (60 caracteres), estado, `creada_en`, `revisada_por`, `revisada_en`;
     - `list_filter` por estado; búsqueda por email y nombre del usuario;
     - `user`, `texto`, `creada_en`, `revisada_por` y `revisada_en` de solo lectura; solo se edita `estado`;
     - acciones "Aprobar opiniones seleccionadas" y "Rechazar opiniones seleccionadas", que guardan `revisada_por` (el admin actual) y `revisada_en` (ahora);
     - cambiar el estado desde el formulario también guarda `revisada_por` y `revisada_en`;
     - sin botón de añadir: las opiniones solo las crean los alumnos.
   - `ReviewSettingsAdmin`: sin añadir si ya existe el registro y sin borrar.
   - Tests nuevos:
     - la acción "Aprobar" cambia el estado y guarda quién y cuándo;
     - la acción "Rechazar" hace lo mismo con `rechazada`;
     - cambiar el estado en el formulario guarda quién y cuándo;
     - el admin no puede añadir opiniones ni borrar la configuración.
4. **Pantalla 10: vista, formulario y URL.**
   - `apps/reviews/forms.py`: `ReviewForm` con `MaquetaFormMixin` y el campo `texto` (`Textarea`, `maxlength=600`, `minlength=20`). Quita los espacios del principio y del final antes de validar. Mensajes:
     - vacío: "Escribe tu opinión antes de enviarla.";
     - menos de 20: "Tu opinión debe tener al menos 20 caracteres.";
     - más de 600: "Tu opinión no puede pasar de 600 caracteres.".
   - `apps/reviews/views.py`: `OpinionView` con `LoginRequiredMixin`.
     - GET sin permiso y sin opiniones previas: redirige al perfil (`/accounts/profile/#opinion`) con el aviso de `aviso_sin_permiso()` (nivel `info`).
     - GET en cualquier otro caso: muestra la pantalla.
     - POST válido con `puede_enviar`: crea la opinión `pendiente` y redirige a la misma URL con el aviso de éxito "Recibimos tu opinión. El equipo la revisará antes de publicarla.".
     - POST sin `puede_enviar`: no guarda y redirige con un aviso de error ("Ya tienes una opinión en revisión." o el texto de `aviso_sin_permiso()`).
   - `apps/reviews/urls.py` (`app_name = 'reviews'`): `path('opinion/', OpinionView.as_view(), name='opinion')`. Se incluye en `core/urls.py` bajo `accounts/`, junto a `apps.accounts.urls`.
   - Tests nuevos:
     - un usuario anónimo va al login;
     - un usuario sin permiso y sin opiniones es redirigido al perfil con el aviso;
     - un POST válido crea una opinión `pendiente` del usuario y redirige;
     - un segundo POST con una pendiente no crea otra;
     - un texto de 19 caracteres (sin contar espacios de los extremos) da el error de mínimo.
5. **Pantalla 10: plantilla.**
   - `templates/reviews/opinion.html` según `maqueta_sumaclaridad/10-opinion.html`:
     - cabecera oscura con la sección "Mi cuenta" marcada, como el perfil;
     - `page-hero on-dark` con las migas "Mi cuenta › Opinión", "Tu opinión" y el `lead` de la maqueta; `tear` de exhibición a papel;
     - tarjeta `opinion-status` "Última opinión":
       - `no-enviada`: "Aún no has enviado ninguna opinión.";
       - `pendiente`: `badge--en-revision`, `blockquote` con el texto y "Enviada el {fecha}. Pendiente de revisión.";
       - `publicada`: `badge--publicada`, `blockquote` y "Publicada en la página de inicio el {revisada_en}.";
       - `rechazada`: sin insignia, `blockquote` y "El equipo revisó tu opinión y no se publicará.";
     - tarjeta del formulario, con el título "Escribe tu opinión" si no hay opiniones y "Nueva opinión" si las hay:
       - con `puede_enviar`: el formulario con contador "0 / 600", la ayuda "Entre 20 y 600 caracteres." y "Enviar opinión";
       - con una pendiente: la nota `note--box` "Podrás enviar otra opinión cuando el equipo revise la que está pendiente.", el campo deshabilitado y el botón deshabilitado;
       - sin permiso: en lugar del formulario, `note--box` con el texto de `aviso_sin_permiso()`;
     - enlace "← Volver a mi cuenta" y pie con `from="papel"`.
   - `static/js/app.js`: añadir el contador `data-counter` de la maqueta (`maqueta_sumaclaridad/js/app.js`, evento `input`).
   - `templates/base.html`: añadir a cada aviso el botón `sysmsg__close` con `data-dismiss` y `aria-label="Cerrar mensaje"`. El JS ya existe.
   - `<title>` "Tu opinión · Suma Claridad".
   - Tests nuevos:
     - cada estado (`no-enviada`, `pendiente`, `publicada`, `rechazada`) muestra su texto y su insignia o la falta de ella;
     - con una pendiente, el botón está deshabilitado y aparece la nota;
     - sin permiso pero con una opinión previa, se ve la opinión y el aviso, pero no el formulario;
     - los avisos de `base.html` tienen el botón "Cerrar mensaje".
6. **Tarjeta "Tu opinión" en el perfil.**
   - `ProfileView` añade al contexto las claves de la sección 3.
   - `templates/accounts/profile.html`: tarjeta `card` con `id="opinion"` después de "Matrícula", según `maqueta_sumaclaridad/06-perfil.html`:
     - `no-enviada` con permiso: "Aún no has enviado ninguna opinión sobre el curso." y el botón "Dejar una opinión";
     - `pendiente`: `badge--en-revision`, "Tu opinión está pendiente de revisión. Se publicará en la página de inicio cuando el equipo la apruebe." y el botón "Ver mi opinión";
     - `publicada`: `badge--publicada`, "Tu opinión está publicada en la página de inicio." y el botón "Ver mi opinión";
     - `rechazada`: "El equipo revisó tu opinión y no se publicará." y el botón "Dejar una opinión" (o el aviso, si ya no tiene permiso);
     - sin permiso y sin opiniones: el texto de `aviso_sin_permiso()` y ningún botón.
   - Quitar del comentario de la plantilla la nota "Sin la tarjeta «Tu opinión» (llega con la SPEC 03)".
   - Tests nuevos: cada caso de la lista anterior muestra su texto y su botón (o ninguno).
7. **README y pendientes.**
   - README: sección "Opiniones" con la URL `/accounts/opinion/`, la regla configurable en el admin ("Configuración de opiniones") y su valor por defecto, y la consulta `Review.objects.para_home()` para la SPEC 05.
   - `specs/pendientes-para-afinar.md`: punto nuevo "Formulario de contacto", con origen SPEC 03 y fecha 2026-12-16. Recoge lo que planteaba la SPEC 01 (formulario, enlace `wa.me`, copia al correo del negocio, sin reCAPTCHA) y la falta de diseño en la maqueta.
8. **Verificación visual.**
   - Con Claude in Chrome, capturar la pantalla 10 en sus cinco casos (no enviada, pendiente, publicada, rechazada, sin permiso con una opinión previa) y la tarjeta del perfil, junto a su equivalente en la maqueta, a 390, 768 y 1280 px.
   - Comprobar a mano: el contador sube al escribir; enviar menos de 20 caracteres muestra el error; el aviso de éxito se cierra con su botón.
   - Corregir en las plantillas las diferencias de estructura o de clases. `static/css/styles.css` no se toca.

---

## 5. Criterios de aceptación

- [x] `docker compose exec web python manage.py test` pasa sin fallos.
- [x] `makemigrations --check` no detecta cambios pendientes y existe `apps/reviews/migrations/0001_initial.py`.
- [x] `static/css/styles.css` sigue siendo idéntico byte a byte a `maqueta_sumaclaridad/css/styles.css`.
- [x] Sin configurar nada, un alumno con matrícula vigente o caducada puede enviar una opinión, y un usuario con la matrícula sin activar no.
- [x] Al cambiar "Configuración de opiniones" en el admin a cada uno de los cuatro niveles, la pantalla 10 deja o no deja enviar según la tabla de la sección 3, sin reiniciar la app.
- [x] En el admin no se puede crear un segundo registro de "Configuración de opiniones" ni borrar el existente.
- [x] Enviar una opinión válida muestra "Recibimos tu opinión. El equipo la revisará antes de publicarla." y la opinión aparece en el admin como "Pendiente".
- [x] Con una opinión pendiente, la pantalla 10 muestra "En revisión", el texto enviado, la nota "Podrás enviar otra opinión cuando el equipo revise la que está pendiente." y el botón deshabilitado.
- [x] Un POST hecho a mano con una opinión pendiente no crea otra.
- [x] Un texto vacío, de menos de 20 o de más de 600 caracteres no se guarda y muestra su mensaje de error.
- [x] El contador muestra "{n} / 600" al escribir.
- [x] En el admin, las acciones "Aprobar" y "Rechazar" cambian el estado de varias opiniones a la vez y guardan quién y cuándo las revisó.
- [x] En el admin, el texto y el autor de una opinión no se pueden editar, y no hay botón para añadir opiniones.
- [x] Una opinión aprobada se ve en la pantalla 10 con "Publicada" y "Publicada en la página de inicio el {fecha}.", y el formulario "Nueva opinión" está activo.
- [x] Una opinión rechazada se ve sin insignia y con "El equipo revisó tu opinión y no se publicará.", y el formulario está activo.
- [x] Un usuario sin permiso y sin opiniones que abre `/accounts/opinion/` vuelve al perfil con el aviso de su nivel.
- [x] La tarjeta "Tu opinión" del perfil muestra el texto y el botón de cada caso del paso 6.
- [x] `Review.objects.para_home()` devuelve como mucho una opinión por usuario (la última aprobada) y nunca pendientes, rechazadas ni de usuarios inactivos.
- [x] Los avisos de la plataforma (`templates/base.html`) tienen el botón "Cerrar mensaje" y se cierran al pulsarlo.
- [x] `specs/pendientes-para-afinar.md` tiene el punto "Formulario de contacto".
- [x] Las capturas de Django y de la maqueta de la pantalla 10 y de la tarjeta del perfil a 390, 768 y 1280 px no tienen diferencias de estructura. Solo varían los textos de ejemplo, lo simulado y el estado "rechazada", que la maqueta no tiene.

---

## 6. Decisiones

- **Sí:** separar el formulario de contacto en otra spec. La maqueta no tiene diseño para el contacto, y así esta spec es más pequeña y fácil de revisar. Cambia el punto 2 de la hoja de ruta de la SPEC 01.
- **Sí:** solo texto, de 20 a 600 caracteres, como en la maqueta.
- **No:** estrellas. La maqueta no tiene ese componente y habría que inventar diseño fuera de `styles.css`.
- **Sí:** quién puede opinar se decide en el admin con una opción de una lista (`ReviewSettings`, registro único). Decisión del usuario: el negocio puede cambiar la regla sin desplegar.
- **No:** casillas combinables. Permiten combinaciones contradictorias y multiplican los casos de prueba.
- **No:** variable de entorno. Cambiarla exige reiniciar la app.
- **Sí:** por defecto, "Matrícula activada (vigente o caducada)". Opina quien tuvo acceso al curso.
- **Sí:** "matrícula activada" es `active_access=True`. `Enrollment.deactivate()` borra `activation_date`, así que una matrícula desactivada desde el admin no cuenta.
- **Sí:** "curso terminado" es tener un `Certificate` emitido. Es un dato guardado que no cambia.
- **No:** usar `all_modules_approved()`. Se calcula cada vez y arrastra el error de los módulos sin publicar (`specs/pendientes-para-afinar.md`, punto 5).
- **Sí:** el staff sigue la misma regla que cualquier usuario, sin excepción. Sus opiniones no deberían salir en la Home. Si se quiere otra cosa, se cambia al revisar esta spec.
- **Sí:** opinión general, sin curso. Coincide con la maqueta (sin selector) y con la Home.
- **No:** opinión ligada a un curso. Necesita un selector o una URL por curso que la maqueta no tiene.
- **Sí:** las opiniones anteriores se conservan, y la Home usa la última aprobada de cada usuario. Se guarda el historial sin un estado "archivada".
- **Sí:** una sola opinión pendiente por usuario, validada en la vista también en el POST. Así lo dice el brief: "no puede enviar otra hasta que se resuelva".
- **Sí:** una opinión rechazada muestra un aviso neutro y el alumno puede enviar otra. No hace falta CSS nuevo.
- **No:** motivo del rechazo visible para el alumno. Añade un campo y un texto que el admin tendría que redactar con cuidado.
- **Sí:** el texto es de solo lectura en el admin. No se publica nada que el alumno no escribió.
- **Sí:** acciones masivas "Aprobar" y "Rechazar" y registro de quién y cuándo, como `aprobado_por` y `fecha_aprobacion` en `ModuleCompletion`.
- **Sí:** un admin puede pasar una opinión aprobada a rechazada para despublicarla. Se actualizan quién y cuándo.
- **Sí:** sin aviso por correo al equipo por ahora. Va con la spec de correos (pendientes, punto 3).
- **Sí:** URL `/accounts/opinion/`, coherente con las migas "Mi cuenta › Opinión". La vista vive en `apps/reviews` y su `urls.py` se monta bajo `accounts/` en `core/urls.py`, sin tocar `apps/accounts/urls.py`.
- **Sí:** quien no tiene permiso pero ya tiene opiniones puede abrir la pantalla 10 para leer la última. Solo se redirige al perfil a quien no tiene permiso ni opiniones.
- **Sí:** la consulta `para_home()` va en esta spec, con tests. La SPEC 05 solo pinta el bloque.
- **Sí:** `para_home()` excluye a los usuarios inactivos. Una cuenta desactivada no debería salir en la Home.
- **Sí:** el botón de cerrar los avisos de `base.html`, como en la maqueta. El JS (`data-dismiss`) ya existe desde la SPEC 06.

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| Alguien cambia el nivel a "Curso terminado" y nadie tiene certificado todavía: no llega ninguna opinión | El aviso de cada nivel explica al alumno cuándo podrá opinar. El nivel por defecto es el abierto (matrícula activada) |
| Un módulo sin publicar bloquea el certificado, y con él el nivel "Curso terminado" | Ya anotado en `specs/pendientes-para-afinar.md`, punto 5 |
| Envíos de spam de usuarios registrados si se elige el nivel "Cualquier usuario registrado" | Solo una pendiente por usuario y moderación antes de publicar. reCAPTCHA queda para la spec de integraciones externas |
| Se borra el registro de configuración por otra vía (shell o base de datos) | `ReviewSettings.load()` lo vuelve a crear con el valor por defecto |
| La Home muestra el nombre y el cargo del usuario en el momento de pintarla, no los de cuando opinó | Aceptado: el formato del autor ("Carolina M." + cargo) se decide en la SPEC 05 |

---

## Lo que **no** está en esta spec

- Formulario de contacto y enlace de WhatsApp (spec propia).
- Estrellas.
- Bloque de opiniones de la Home (SPEC 05).
- Correos de aviso de opiniones (spec de correos).
- Motivo del rechazo para el alumno.
- Opiniones por curso.
- reCAPTCHA.

Cada uno, cuando llegue, va en su propia spec.
