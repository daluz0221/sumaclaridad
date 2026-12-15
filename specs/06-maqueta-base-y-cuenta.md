# SPEC 06 — Maqueta: base visual y pantallas de cuenta

> **Estado:** Implementado
> **Depende de:** SPEC 01, SPEC 02
> **Fecha:** 2026-12-14
> **Objetivo:** Llevar la maqueta de `maqueta_sumaclaridad/` a Django como base visual de toda la app y aplicarla a las pantallas de cuenta (registro, ingreso, recuperar contraseña, acceso denegado y perfil).

---

## 1. Por qué existe esta spec

La maqueta HTML de 12 pantallas ya está terminada y es **la fuente de la verdad del diseño visual**.
Integrarla antes que las funcionalidades pendientes permite que cada spec posterior (reseñas, Home, legales) se construya directamente sobre el diseño final, sin rehacer plantillas.

Se adelanta la SPEC 06 respecto a la hoja de ruta de la SPEC 01. Las SPEC 03, 04 y 05 siguen pendientes con su número.

Por tamaño, la integración se parte en dos:

- **SPEC 06 (esta):** base visual (CSS, JS, fuentes, plantilla base con cabecera, menú lámina y pie) y pantallas de cuenta 02–06.
- **SPEC 06b (futura):** pantallas del curso 07 (Mis cursos), 08 (Módulos), 09 (Detalle de módulo) y 12 (Curso completado).

Versión de la maqueta usada como referencia: commit `dea1c8d` del repositorio anidado `maqueta_sumaclaridad/`.

---

## 2. Alcance

**Dentro:**

- Fuentes Bodoni Moda y Poppins servidas desde `static/fonts/` (sin Google Fonts).
- `static/css/styles.css`: copia literal de `maqueta_sumaclaridad/css/styles.css`.
- `static/js/app.js` nuevo: solo el comportamiento real de la maqueta (hojas con cenefa, validación de formularios, mostrar contraseña, carrusel).
- `templates/base.html` nuevo con cabecera, menú lámina y pie de la maqueta, renderizados en el servidor.
- Marca visible "Suma Claridad" en cabecera, pie y `<title>`.
- Context processor para la cabecera (sesión, saludo, enlace "Curso").
- Mensajes de Django mostrados con el componente `sysmsg` de la maqueta.
- Partials de formulario con el marcado de errores de la maqueta (`field--error`, `field__error`, resumen de errores).
- Pantallas:
  - 02 Registro;
  - 03 Ingreso;
  - 04 Recuperar contraseña (4 pasos);
  - 05 Acceso denegado (sin acceso / caducada);
  - 06 Perfil.
- Teléfono con selector de indicativo + número, guardados juntos en `User.phone` (sube a 30 caracteres).
- Las plantillas del curso (07–09) heredan la nueva base y siguen cargando el `app.css` antiguo hasta la SPEC 06b.
- Verificación visual con Claude in Chrome a 390, 768 y 1280 px.
- Anotar en `specs/pendientes-para-afinar.md` la maquetación de los correos (punto 3).

**Fuera (para specs futuras):**

- Pantallas del curso 07, 08, 09 y 12 (SPEC 06b).
- 01 Home pública (SPEC 05).
- 10 Opinión y la sección "Tu opinión" del perfil (SPEC 03).
- 11 Legales, enlaces legales y FAQ del pie, selector de ámbito legal LATAM/España (SPEC 05).
- Enlace real al texto de consentimiento (SPEC 05). Mientras tanto: texto sin enlace con la marca "texto legal pendiente".
- Selector o dato de "Idioma preferido" (decisión de la SPEC 02).
- Maquetación de cualquier correo, incluido el de recuperación de contraseña (queda anotada en `specs/pendientes-para-afinar.md`, punto 3).
- Páginas 404/500 personalizadas (`specs/pendientes-para-afinar.md`, punto 2).
- Lo simulado de la maqueta: barra "Estado de maqueta", presets, usuario falso, vídeo simulado.

---

## 3. Modelo de datos

Único cambio de esquema:

```python
# apps/accounts/models.py
phone = models.CharField(max_length=30)   # antes 20
# Migración: apps/accounts/migrations/0003_alter_user_phone.py (sin pérdida de datos)
```

Formulario de registro (`apps/accounts/forms.py`):

```python
PHONE_PREFIXES = [
    ('', 'Indicativo'),
    ('+54', '+54 Argentina'), ('+591', '+591 Bolivia'), ('+56', '+56 Chile'),
    ('+57', '+57 Colombia'), ('+506', '+506 Costa Rica'), ('+593', '+593 Ecuador'),
    ('+503', '+503 El Salvador'), ('+34', '+34 España'), ('+502', '+502 Guatemala'),
    ('+52', '+52 México'), ('+507', '+507 Panamá'), ('+595', '+595 Paraguay'),
    ('+51', '+51 Perú'), ('+1-pr', '+1 Puerto Rico'), ('+1-do', '+1 Rep. Dominicana'),
    ('+598', '+598 Uruguay'), ('+58', '+58 Venezuela'), ('otro', 'Otro país'),
]

class RegisterForm(...):
    phone_prefix = forms.ChoiceField(choices=PHONE_PREFIXES)   # obligatorio
    phone_number = forms.CharField(max_length=24)              # obligatorio
    # 'phone' deja de ser campo del formulario; save() lo compone:
    #   '+57'  + '300 123 4567'      → '+57 300 123 4567'
    #   '+1-pr' / '+1-do'            → '+1 <número>'
    #   'otro' + '+44 7700 900123'   → '+44 7700 900123'  (el número ya trae su indicativo)
```

Contexto nuevo para plantillas (`apps/accounts/context_processors.py` → `site_chrome(request)`):

```python
{
    'nav_session': 'anon' | 'user',
    'nav_greet': 'Ana',            # primera palabra de user.name
    'nav_course_url': '/curso/' | '/accounts/profile/#matricula',  # según matrícula vigente o staff
}
```

Contexto de acceso denegado (`apps/enrollment/access.py` → `access_denied_context(user)`):

```python
{
    'motivo': 'sin-acceso' | 'caducada',
    'caducada_desde': datetime | None,   # expiration_date de la matrícula caducada más reciente
}
```

Convenciones:

- Los nombres de campo del formulario son los de Django (`name`, `email`, `position`…), no los ids de la maqueta (`nombre`, `cargo`…). Las clases CSS y la estructura HTML sí son las de la maqueta.
- Las fechas visibles usan el formato de la maqueta: `2 abr 2027`.
- Los usuarios existentes conservan su `phone` tal cual.

---

## 4. Plan de implementación

Cada paso deja la app funcional y los tests en verde.

1. **Fuentes y CSS.**
   - Descargar en `static/fonts/` los `.woff2` de Bodoni Moda (pesos 400 y 600, cursiva 400, eje `opsz`) y Poppins (400 y 600), con su licencia `OFL.txt`.
   - Crear `static/css/fonts.css` con los `@font-face`.
   - Copiar `maqueta_sumaclaridad/css/styles.css` a `static/css/styles.css` sin cambios.
   - Nada los usa todavía.
   - Test nuevo: `finders.find()` localiza `css/styles.css`, `css/fonts.css` y cada `.woff2`.
2. **Base, cabecera, menú, pie y JS.**
   - Nuevo `static/js/app.js` con: hojas (`data-sheet-open`, `data-sheet-close`, foco atrapado, Escape, cenefa), validación (`data-validate`), mostrar contraseña (`data-toggle-password`) y carrusel (`data-carousel`). Sustituye al `app.js` actual.
   - `templates/base.html` con `fonts.css`, `styles.css`, bloque `extra_css`, skip-link, `sysmsg` para `messages`, `<main id="main">` y bloques `header_variant` y `footer_from`.
   - Partials `templates/partials/header.html` (incluye el menú lámina) y `templates/partials/footer.html`.
   - Cabecera:
     - Anónimo: Inicio (`/`), Entrar, Crear cuenta.
     - Con sesión: Inicio, Curso (`nav_course_url`), Mi cuenta, Salir y "Hola, {nav_greet}".
     - "Salir" es un formulario POST con el aspecto del enlace.
   - Pie: marca, tagline, nota de pago y `© 2026 Suma Claridad`. Sin enlaces legales, FAQ ni selector de ámbito.
   - Context processor `site_chrome` registrado en `core/settings.py`.
   - `templates/curso/*.html` añaden `app.css` en `extra_css`.
   - Tests nuevos:
     - anónimo ve "Entrar" y "Crear cuenta";
     - con sesión ve "Hola, {nombre}";
     - el enlace "Curso" apunta a `/curso/` con matrícula vigente y a `/accounts/profile/#matricula` sin ella;
     - ninguna página contiene `fonts.googleapis.com`.
3. **Formularios y registro (02).**
   - Mixin `MaquetaFormMixin` en `apps/accounts/forms.py` que añade `class="input"` (y `input--select` a los select) a todos los widgets.
   - Partials `templates/partials/form_field.html` (label, "(opcional)", ayuda, error con `aria-invalid` y `aria-describedby`) y `templates/partials/error_summary.html` (visible con 2 o más errores).
   - `RegisterForm`: etiquetas y ayudas de la maqueta, `phone_prefix` + `phone_number`, consentimiento sin enlace con "texto legal pendiente".
   - Cambiar `User.phone` a 30 caracteres y crear la migración `0003`.
   - Ajuste durante la implementación: crear `apps/enrollment/migrations/0003_alter_modulecompletion_options.py`. Es la migración pendiente de la Semana 4 (`verbose_name` de `ModuleCompletion`); sin ella `makemigrations --check` falla. No cambia el esquema.
   - `templates/accounts/register.html` con la estructura de la pantalla 02 (cabecera oscura, `page-hero`, `tear`, nota final y enlace "¿Ya tienes cuenta? Entrar").
   - Tras registrarse: login automático, redirección al perfil y mensaje "Cuenta creada correctamente".
   - Tests nuevos:
     - `+57` + `300 123 4567` guarda `+57 300 123 4567`;
     - `+1-pr` guarda `+1 …`;
     - `otro` guarda el número tal cual;
     - sin indicativo da error en `phone_prefix`;
     - un email repetido muestra `field__error`;
     - el mensaje de éxito aparece en el perfil.
4. **Ingreso (03).**
   - `templates/accounts/login.html` según la pantalla 03.
   - Credenciales incorrectas muestran el `alert` "No pudimos iniciar sesión".
   - Test nuevo: un POST con contraseña errónea contiene "No pudimos iniciar sesión".
5. **Recuperar contraseña (04).**
   - Las 4 plantillas `password_reset*.html` siguen los pasos 1 a 4 de la maqueta, con el indicador "Paso N de 4".
   - `password_reset_confirm.html` con enlace inválido muestra un `alert` y un botón para pedir otro enlace.
   - `UserPasswordResetView` y `UserPasswordResetConfirmView` usan formularios con `MaquetaFormMixin`.
   - Tests nuevos: cada paso muestra su "Paso N de 4"; un token inválido muestra el aviso de enlace no válido.
6. **Acceso denegado (05).**
   - Crear `apps/enrollment/access.py` con `access_denied_context(user)`.
   - `EnrollmentMiddleware`, `CourseEnrollmentRequiredMixin` y `AccessDeniedView` renderizan `accounts/access_denied.html` con ese contexto.
   - La plantilla sigue la pantalla 05 con las dos variantes. Sin `motivo` (las 403 de `apps/documents/views.py`), muestra solo el título y los botones.
   - Tests nuevos:
     - usuario sin matrícula → "Sin acceso";
     - matrícula caducada → "Caducada" y la fecha;
     - ambas responden 403.
7. **Perfil (06).**
   - `templates/accounts/profile.html` según la pantalla 06:
     - hero "Hola, {nombre}" con la línea de estado de la matrícula principal (vigente, si no caducada, si no sin acceso);
     - tarjeta "Datos de la cuenta", con "No indicada" en los opcionales vacíos y el consentimiento "Aceptado el {fecha}" + "texto legal pendiente";
     - bloque "Cambiar contraseña" que enlaza a recuperar contraseña;
     - tarjeta "Matrícula" con `rtable` o estado vacío.
   - Una matrícula sin activar se muestra con la insignia `badge--sin-acceso` y el texto "Pendiente de activación".
   - Una matrícula vigente muestra el botón "Entrar al curso" hacia `curso:module_list`.
   - `ProfileView` añade al contexto el estado principal.
   - Tests nuevos: los tres estados de la línea de estado; "Entrar al curso" solo con matrícula vigente; no aparece "Tu opinión".
8. **Verificación visual, README y pendientes.**
   - Con Claude in Chrome, capturar cada pantalla de Django y su equivalente de la maqueta a 390, 768 y 1280 px.
   - Corregir en las plantillas las diferencias de estructura o clases. `static/css/styles.css` no se toca.
   - Actualizar el README con: fuentes locales, CSS de la maqueta y la regla "la maqueta es la fuente de la verdad".
   - Añadir a `specs/pendientes-para-afinar.md` el punto 3, "Maquetación de los correos", con:
     - **Origen y fecha:** SPEC 06, 2026-12-14.
     - **Situación actual:** el único correo existente (`templates/accounts/password_reset_email.html` + `password_reset_subject.txt`) es texto plano sin diseño. El backend es de consola.
     - **Correos previstos por el plan:** recuperación de contraseña, bienvenida, copia del formulario de contacto, aviso de reseña recibida y aviso de caducidad a −15 días.
     - **Preguntas a resolver:**
       - ¿Diseña el cliente una maqueta de correo, o se deriva de `maqueta_sumaclaridad/` (colores, marca, tipografía con fuentes de respaldo)?
       - ¿HTML + versión de texto plano en cada correo?
       - ¿Plantilla base común (`templates/emails/base.html`) con cabecera y pie de marca?
       - ¿Estilos en línea a mano o con una herramienta (por ejemplo `premailer`)?
       - ¿Se prueba en clientes reales (Gmail, Outlook, Apple Mail) antes del go-live?
       - ¿Va junto con la integración de Resend/SES o en una spec propia?
     - **Spec:** sin asignar.

---

## 5. Criterios de aceptación

- [x] `docker compose exec web python manage.py test` pasa sin fallos.
- [x] `static/css/styles.css` es idéntico byte a byte a `maqueta_sumaclaridad/css/styles.css`.
- [x] Ninguna página renderizada contiene `fonts.googleapis.com` ni `fonts.gstatic.com`.
- [x] En las pantallas 02–06, las fuentes Bodoni Moda y Poppins cargan desde `/static/fonts/` (pestaña Red sin errores 404).
- [x] La cabecera y el pie muestran "Suma Claridad" y el `<title>` termina en "· Suma Claridad".
- [x] El pie no contiene enlaces legales, FAQ ni selector de ámbito.
- [x] A 390 px, el botón "Menú" abre el menú lámina, Escape lo cierra y el foco vuelve al botón.
- [x] "Salir" cierra la sesión mediante POST.
- [x] El registro no muestra "Idioma preferido" ni la palabra "English".
- [x] Registrar `+57` + `300 123 4567` guarda `phone='+57 300 123 4567'`.
- [x] Tras registrarse, el usuario llega al perfil con el mensaje "Cuenta creada correctamente" y el estado "Sin acceso".
- [x] Un formulario enviado con 2 o más errores muestra el resumen de errores. Cada campo con error tiene `field--error` y `aria-invalid="true"`.
- [x] Un login fallido muestra "No pudimos iniciar sesión".
- [x] Las 4 pantallas de recuperar contraseña muestran "Paso N de 4" con N = 1, 2, 3 y 4.
- [x] `/curso/` sin matrícula responde 403 con la insignia "Sin acceso". Con la matrícula caducada responde 403 con "Caducada" y la fecha.
- [x] El perfil no muestra "Tu opinión" ni "Idioma preferido". El texto de consentimiento no tiene enlace y lleva "texto legal pendiente".
- [x] Las pantallas 07, 08 y 09 cargan con la cabecera y el pie nuevos, y sin errores de plantilla.
- [x] Las capturas de Django y de la maqueta de las pantallas 02–06 a 390, 768 y 1280 px no tienen diferencias de estructura (mismo orden de bloques, mismos componentes). Solo varían los textos de ejemplo.
- [x] `apps/accounts/migrations/0003_alter_user_phone.py` existe y `makemigrations --check` no detecta cambios pendientes.
- [x] `specs/pendientes-para-afinar.md` tiene el punto 3, "Maquetación de los correos", con origen, situación actual, correos previstos y preguntas.

---

## 6. Decisiones

- **Sí:** la maqueta es la fuente de la verdad visual. `styles.css` se copia literal y no se edita en Django; los cambios de diseño se hacen primero en la maqueta.
- **Sí:** partir en SPEC 06 (base + cuenta) y SPEC 06b (curso). Una sola spec con 9 pantallas era demasiado grande para revisar paso a paso.
- **Sí:** marca "Suma Claridad", como en la maqueta.
- **Sí:** fuentes locales en `static/fonts/`. Evita enviar datos a Google (RGPD) y la dependencia de terceros.
- **No:** Google Fonts.
- **Sí:** JS nuevo solo con el comportamiento real. Lo simulado de la maqueta no tiene sentido con datos reales.
- **No:** copiar `app.js` de la maqueta y desactivar partes. Arrastraría código muerto (estados, usuario falso, vídeo simulado).
- **Sí:** cabecera, menú lámina y pie renderizados en el servidor. En la maqueta los genera JS; en Django salen con datos reales y funcionan sin JS.
- **Sí:** la validación del navegador es una ayuda. La validación de Django es la que manda y usa el mismo marcado de errores.
- **Sí:** indicativo + número guardados juntos en `phone` (30 caracteres), con migración sin pérdida.
- **Sí:** con "Otro país" se guarda el número tal cual. La ayuda pide incluir el indicativo.
- **No:** quitar "Otro país". El curso apunta también a USA y a otros mercados.
- **Sí:** se mantiene la SPEC 02: ni selector ni dato de idioma, aunque la maqueta los muestre.
- **Sí:** consentimiento sin enlace y con "texto legal pendiente" hasta la SPEC 05, como indica el brief de diseño.
- **Sí:** tras registrarse, perfil + mensaje "Cuenta creada correctamente" (flujo actual). El panel de éxito de la maqueta se descarta.
- **Sí:** sin secciones que dependan de backend inexistente: "Tu opinión", enlaces legales, FAQ, ámbito legal.
- **Sí:** incluir aquí la migración pendiente de `enrollment` (`verbose_name` de `ModuleCompletion`, Semana 4). Es de una línea, no toca el esquema y permite cumplir `makemigrations --check`. Se decidió en el paso 3.
- **Sí:** las pantallas del curso heredan la base nueva y cargan `app.css` hasta la SPEC 06b, para no romperlas.
- **Sí:** acceso denegado con dos variantes (sin acceso / caducada), calculadas en `apps/enrollment/access.py`.
- **Sí:** una matrícula sin activar se muestra como "Pendiente de activación" con la insignia `badge--sin-acceso`. La maqueta no tiene ese estado y es el más cercano.
- **No:** maquetar correos en esta spec. La maqueta no incluye correos y hoy solo existe uno (recuperación). Se anota en pendientes para decidirlo con su propia spec.
- **Sí:** verificación visual con Claude in Chrome a 390, 768 y 1280 px, además de los tests.

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| `maqueta_sumaclaridad/` es un repositorio git anidado (gitlink sin `.gitmodules`): un clon del proyecto no trae sus archivos | Las copias en `static/` son las versionadas. Se registra el commit `dea1c8d` de la maqueta en esta spec |
| `styles.css` de la maqueta asume HTML que hoy genera su JS (cabecera, pie, hojas) | Los partials reproducen el mismo HTML. La comparación visual del paso 8 lo verifica |
| Los estilos de `app.css` y `styles.css` chocan en las pantallas del curso | `app.css` solo se carga en `templates/curso/*`. Se elimina en la SPEC 06b |
| Las fuentes descargadas no incluyen el eje `opsz` de Bodoni Moda y cambian el aspecto | Descargar la versión variable. Comparar en el paso 8 |
| Las 403 de `apps/documents/views.py` (certificado no disponible) muestran la plantilla sin motivo | Variante neutra (solo título y botones) hasta la SPEC 06b |
| Los números de teléfono antiguos no tienen indicativo | Se muestran tal cual. No se migran datos |
| Con JS desactivado, el menú lámina no abre en móvil | Los enlaces de la cabecera siguen en el HTML. Comprobar que `styles.css` los deja accesibles; si no, anotarlo para la SPEC 06b |

---

## Lo que **no** está en esta spec

- Pantallas del curso 07, 08, 09 y 12 (SPEC 06b).
- Home pública, legales, FAQ y ámbito legal (SPEC 05).
- Opiniones (SPEC 03).
- Selector o dato de idioma.
- Maquetación de los correos (anotada en pendientes para afinar).
- Páginas 404/500 personalizadas.

Cada uno, cuando llegue, va en su propia spec.
