# SPEC 05b — Páginas legales

> **Estado:** Implementado
> **Depende de:** SPEC 05, SPEC 06
> **Fecha:** 2026-12-18
> **Objetivo:** Publicar en `/legal/<documento>/<ámbito>/` la pantalla 11 de la maqueta, con privacidad, términos y consentimiento para LATAM y España editables desde el admin, y enlazarla desde el pie, el registro y la cuenta.

---

## 1. Por qué existe esta spec

La SPEC 05 partió el "sitio público" en dos: la Home (SPEC 05, implementada) y los legales (esta spec).
Hoy no hay ningún texto legal en la plataforma:

- el registro y la cuenta muestran "texto legal pendiente" junto al consentimiento;
- el pie no tiene el grupo "Legal" ni el selector de ámbito de la maqueta;
- la Home publica el nombre, la inicial y el cargo de los alumnos que opinan, y ningún texto se lo explica (riesgo de la SPEC 05).

Los textos jurídicos los redacta el cliente. Esta spec deja la estructura lista y editable para que el cliente solo tenga que escribirlos en el admin.

---

## 2. Alcance

**Dentro:**

- Dos modelos en `apps/pages`: `LegalDocument` (documento + ámbito) y `LegalSection` (secciones ordenadas de cada documento).
- Seis documentos fijos (3 documentos × 2 ámbitos), creados sin publicar por una migración de datos. En el admin solo se editan: no se añaden ni se borran.
- Ámbitos: LATAM y España, como la maqueta.
- Cuerpo de cada sección en texto plano: una línea en blanco separa párrafos.
- Versión de cada documento: fecha de vigencia manual (`vigente_desde`), mostrada como "Última actualización".
- Página `/legal/<documento>/<ámbito>/` con la pantalla 11: cabecera, pestañas de documento y de ámbito (enlaces), índice "En esta página" generado desde las secciones y numeración automática.
- `/legal/` redirige al documento de privacidad del ámbito del visitante.
- Documento sin publicar: aviso "Texto legal pendiente" con los títulos de sus secciones y bloques `skeleton`. El staff ve además el texto completo con un aviso "Borrador: no publicado".
- Ámbito del visitante: cookie `ambito_legal`. Sin cookie, España si el navegador pide `es-ES` y LATAM en los demás casos.
- Pie: grupo "Legal" con los tres enlaces, "Preguntas frecuentes" y el selector de ámbito (formulario POST que funciona sin JS).
- Registro: enlace real al texto de consentimiento del ámbito del visitante. Se guarda el ámbito y la versión aceptada.
- Cuenta (pantalla 06): "Aceptado el {fecha} · Ver texto", con enlace al consentimiento del ámbito aceptado.
- Se retiran las marcas "Texto legal pendiente" del registro y de la cuenta.
- README y `specs/pendientes-para-afinar.md`.
- Verificación visual con Claude in Chrome a 390, 768 y 1280 px.

**Fuera (para specs futuras):**

- Ámbito USA y textos en inglés.
- Pedir a los usuarios registrados que acepten de nuevo el consentimiento cuando cambia de versión.
- Instantáneas inmutables de cada versión publicada (historial del texto).
- Redacción jurídica de los textos (la entrega el cliente).
- Banner de cookies, política de cookies y GA4.
- Página de preguntas frecuentes (`specs/pendientes-para-afinar.md`, punto 14).
- SEO de las páginas legales: meta descripción, `sitemap.xml` y `robots.txt`.
- Campo "País o región" en el registro.
- Formato rico en las secciones (Markdown, HTML, listas, enlaces).

---

## 3. Modelo de datos

### 3.1 `apps/pages/models.py`

```python
class LegalDocument(models.Model):
    DOCUMENTOS = [
        ('privacidad', 'Política de privacidad'),
        ('terminos', 'Términos y condiciones'),
        ('consentimiento', 'Consentimiento de datos'),
    ]
    AMBITOS = [('latam', 'LATAM'), ('espana', 'España')]

    documento = models.CharField(max_length=20, choices=DOCUMENTOS)
    ambito = models.CharField(max_length=10, choices=AMBITOS)
    publicado = models.BooleanField(default=False)
    vigente_desde = models.DateField(null=True, blank=True)  # versión; "Última actualización"
    actualizado_en = models.DateTimeField(auto_now=True)     # solo informativo en el admin

    class Meta:
        constraints = [UniqueConstraint(fields=['documento', 'ambito'], name='legal_documento_ambito_unico')]
        ordering = ['documento', 'ambito']
        verbose_name = 'texto legal'
        verbose_name_plural = 'textos legales'


class LegalSection(models.Model):
    documento = models.ForeignKey(LegalDocument, on_delete=models.CASCADE, related_name='secciones')
    orden = models.PositiveSmallIntegerField(default=0)
    titulo_es = models.CharField(max_length=120)   # "Responsable" (el número lo pone el sistema)
    cuerpo_es = models.TextField()                 # texto plano; línea en blanco = párrafo nuevo

    class Meta:
        ordering = ['orden', 'pk']
```

Los nombres de `LegalSection` siguen el sufijo `_es` de `HomePage` (SPEC 05).
`LegalDocument` no lleva título editable: sale de `DOCUMENTOS`, igual que en la maqueta (`LEGAL_DOCS`).

### 3.2 `apps/accounts/models.py`

Dos campos nuevos en `User`, junto a `accepted_consent` y `consent_date`:

```python
consent_scope = models.CharField(max_length=10, choices=LegalDocument.AMBITOS, blank=True)  # '' = anterior a la SPEC 05b
consent_version = models.DateField(null=True, blank=True)  # vigente_desde del texto aceptado; None = no estaba publicado
```

Para no importar `apps.pages` desde `accounts`, las opciones de ámbito se definen una sola vez en `apps/pages/legal.py` (`AMBITOS`, `DOCUMENTOS`) y las usan los dos modelos.

### 3.3 Migraciones

- `pages.0004`: crea `LegalDocument` y `LegalSection`.
- `pages.0005` (datos): crea los 6 documentos sin publicar y sin secciones. Es reversible: al deshacerla, los borra.
- `accounts.0004`: añade `consent_scope` y `consent_version`. Los usuarios existentes quedan con `''` y `None`.

### 3.4 Servicios (`apps/pages/services.py`)

- `ambito_del_visitante(request) -> str`: el valor de la cookie `ambito_legal` si es válido. Si no, `'espana'` cuando la primera etiqueta de `Accept-Language` es `es-ES` (sin distinguir mayúsculas), y `'latam'` en los demás casos.
- `secciones_numeradas(documento) -> list`: cada sección con su número (`1`, `2`…), según su posición, y su ancla `seccion-{n}`.

### 3.5 Reglas

- **Publicar exige contenido.** Un documento solo se puede marcar como publicado si tiene `vigente_desde` y al menos una sección que no se esté borrando. Se valida en el formulario del admin, junto con el inline. Mensaje: "Para publicar, indica la fecha de vigencia y añade al menos una sección."
- **La versión la decide el admin.** `vigente_desde` no cambia sola. Ayuda del campo: "Cámbiala cuando el cambio sea relevante. Los usuarios nuevos guardan esta fecha como la versión que aceptaron. Una errata no la cambia."
- **La URL manda en la página.** `/legal/<documento>/<ámbito>/` muestra ese documento y ese ámbito, sea cual sea la cookie. Las pestañas no cambian la cookie: solo el selector del pie la cambia.
- **Registro.** Al crear la cuenta se guarda `consent_scope = ambito_del_visitante(request)` en el momento del envío. Si el consentimiento de ese ámbito está publicado, `consent_version = vigente_desde`. Si no, `None`. El registro nunca se bloquea por falta de texto.
- **Cookie `ambito_legal`:** valor `latam` o `espana`, un año, `SameSite=Lax`, `HttpOnly`. Es funcional: solo recuerda una elección del visitante.

---

## 4. Plan de implementación

1. **Modelos y migraciones.**
   - `apps/pages/legal.py` con `DOCUMENTOS` y `AMBITOS`.
   - `LegalDocument` y `LegalSection` (3.1), campos de `User` (3.2) y las tres migraciones (3.3).
   - Tests nuevos:
     - tras migrar existen exactamente 6 documentos, todos sin publicar;
     - no se puede crear un segundo documento con el mismo documento y ámbito;
     - un usuario existente queda con `consent_scope=''` y `consent_version=None`.
2. **Admin de textos legales.**
   - `LegalDocumentAdmin` en `apps/pages/admin.py`: lista con documento, ámbito, publicado, vigente desde y actualizado en. `documento` y `ambito` de solo lectura. Sin permiso para añadir ni borrar.
   - Inline `LegalSectionInline` con orden, título y cuerpo.
   - Validación de publicación (3.5) en el formset del inline.
   - En `UserAdmin`, `consent_scope` y `consent_version` de solo lectura junto al consentimiento.
   - Tests nuevos:
     - publicar sin fecha o sin secciones muestra el error y no guarda;
     - publicar con fecha y una sección guarda;
     - borrar la última sección de un documento publicado muestra el error;
     - el admin no ofrece "Añadir" ni "Borrar".
3. **Ámbito del visitante.**
   - `ambito_del_visitante` (3.4).
   - `apps/pages/context_processors.py` con `legal`, que expone `ambito_legal` a todas las plantillas. Se registra en `core/settings.py`.
   - `apps/pages/urls.py` con `CambiarAmbitoView` en `/legal/ambito/` (nombre `legal_ambito`, solo POST). Guarda la cookie y redirige a `next` si es una URL segura del mismo sitio (`url_has_allowed_host_and_scheme`), o a `/`. Un ámbito inválido no cambia la cookie.
   - `core/urls.py`: `path('legal/', include('apps.pages.urls'))`.
   - Tests nuevos:
     - sin cookie: `es-ES` da España, y `es-MX`, `es`, `en-US` o la cabecera vacía dan LATAM;
     - una cookie válida manda sobre `Accept-Language`, y una inválida se ignora;
     - el POST guarda la cookie y vuelve a `next`;
     - un `next` externo redirige a `/`;
     - un GET responde 405.
4. **Página legal (pantalla 11).**
   - `LegalView` en `/legal/<documento>/<ambito>/` (nombre `legal`). Un documento o ámbito inexistente responde 404. `LegalIndexView` en `/legal/` (nombre `legal_index`) redirige a `legal` con `privacidad` y el ámbito del visitante.
   - `templates/pages/legal.html`, con la estructura de `maqueta_sumaclaridad/11-legal.html`:
     - cabecera oscura;
     - `page-hero on-dark` con "Legal", el título del documento y "Ámbito: **{ámbito}**";
     - `legal-controls` con dos grupos de pestañas `tab`, que son enlaces (`<a>`). Las de documento conservan el ámbito y las de ámbito conservan el documento. La actual lleva `aria-current="page"` (ver decisiones);
     - `legal-layout` con el índice `toc` ("{n}. {título}", enlace a `#seccion-{n}`) y el artículo;
     - `legal-section` con `h2` "{n}. {título}" y el cuerpo con `linebreaks` (escapado);
     - "Última actualización: {vigente_desde}" en formato "18 de diciembre de 2026";
     - pie con `from="papel"`;
     - `<title>` "{documento} · {ámbito} · Suma Claridad".
   - Estados:
     - **publicado:** índice, secciones y fecha;
     - **sin publicar:** `pending-banner` "Texto legal pendiente" con el texto de la maqueta y el ámbito. Si tiene secciones, el índice y cada sección solo con su título y un `skeleton`, y "Última actualización: pendiente". Si no tiene secciones, solo el aviso;
     - **sin publicar y staff:** `pending-banner` "Borrador: no publicado" ("Solo el equipo ve este texto. Los visitantes ven el aviso de texto pendiente.") y el contenido completo.
   - Tests nuevos:
     - los 6 documentos responden 200 sin sesión, con sesión y como staff;
     - `/legal/terminos/usa/` y `/legal/cookies/latam/` responden 404;
     - `/legal/` redirige según la cookie y según `Accept-Language`;
     - publicado: el índice y los títulos van numerados por posición y el cuerpo sale en párrafos;
     - sin publicar: un visitante no ve el cuerpo, ve los títulos y el aviso; sin secciones, solo el aviso;
     - el staff ve el cuerpo y el aviso de borrador;
     - un cuerpo con HTML se escapa;
     - las pestañas enlazan a las URL correctas y solo la actual lleva `aria-current`.
5. **Pie y selector de ámbito.**
   - `templates/partials/footer.html`: grupo `site-footer__group` con el título "Legal", los enlaces a privacidad, términos y consentimiento del `ambito_legal`, "Preguntas frecuentes" (`/#faq`, sin cambios) y el selector, como en la maqueta.
   - El selector es un `<form method="post" action="{% url 'legal_ambito' %}">` con CSRF, un `next` oculto con la ruta actual y el `<select data-scope-select>` con su `footer-label` "Ámbito legal". Sin JS, un botón "Aplicar" dentro de `<noscript>`.
   - `static/js/app.js`: al cambiar `[data-scope-select]`, se envía su formulario.
   - Se actualiza el comentario de cabecera del pie.
   - Tests nuevos:
     - el pie de la Home, del login y de la página legal tiene los tres enlaces del ámbito vigente;
     - el selector marca la opción vigente.
6. **Registro y cuenta.**
   - `RegisterView` pasa el ámbito del visitante a `RegisterForm`, y `save()` guarda `consent_scope` y `consent_version` (3.5).
   - `templates/accounts/register.html`: el texto del consentimiento enlaza a `legal` (consentimiento y ámbito del visitante), con `target="_blank" rel="noopener"`, como en la maqueta. Se quita "Texto legal pendiente".
   - `templates/accounts/profile.html`: "Aceptado el {fecha} · Ver texto". El enlace va al consentimiento de `consent_scope`, o al del ámbito del visitante si está vacío. Se quita "Texto legal pendiente".
   - Tests nuevos:
     - registro con la cookie `espana` y el consentimiento publicado: guarda `espana` y su `vigente_desde`;
     - registro con el consentimiento sin publicar: guarda el ámbito y `consent_version=None`, y la cuenta se crea;
     - el enlace del registro cambia con la cookie;
     - la cuenta enlaza al ámbito aceptado, y el de un usuario anterior al del visitante;
     - ni el registro ni la cuenta contienen "Texto legal pendiente".
7. **README y pendientes.**
   - README: URL `/legal/`, sección nueva "Textos legales" (admin, publicación, fecha de vigencia como versión, ámbito por cookie y `Accept-Language`, qué se guarda al registrarse).
   - `specs/pendientes-para-afinar.md`:
     - punto nuevo "Volver a aceptar el consentimiento cuando cambia de versión";
     - punto nuevo "Regla de la maqueta para la pestaña actual como enlace (`.tab[aria-current]`)";
     - punto 13: los textos legales se cargan en Admin → Textos legales.
8. **Verificación visual.**
   - Con Claude in Chrome, comparar `/legal/privacidad/latam/` con `11-legal.html` a 390, 768 y 1280 px en dos estados: sin publicar con secciones de prueba, y publicado.
   - Revisar el pie con el grupo legal en la Home y en el login, y el registro con el enlace.
   - Comprobar a mano: cambiar el selector del pie recarga la página con los enlaces del otro ámbito, con y sin JS. Los enlaces del índice llevan a su sección.
   - Corregir en las plantillas las diferencias de estructura o de clases. `static/css/styles.css` no se toca.
   - Borrar las secciones de prueba al terminar.

---

## 5. Criterios de aceptación

- [x] `docker compose exec web python manage.py test` pasa sin fallos.
- [x] `makemigrations --check` no detecta cambios pendientes.
- [x] `static/css/styles.css` sigue siendo idéntico byte a byte a `maqueta_sumaclaridad/css/styles.css`.
- [x] En una base de datos recién migrada hay exactamente 6 textos legales, todos sin publicar, y el admin no permite añadir ni borrar ninguno.
- [x] Las 6 URL `/legal/{privacidad|terminos|consentimiento}/{latam|espana}/` responden 200 sin sesión.
- [x] Un documento o ámbito que no existe responde 404.
- [x] `/legal/` redirige a la privacidad del ámbito del visitante.
- [x] El admin no deja publicar un documento sin fecha de vigencia o sin secciones, y muestra el mensaje de la sección 3.5.
- [x] Un documento publicado muestra su índice y sus secciones numeradas por posición, con el cuerpo en párrafos y "Última actualización" con su fecha.
- [x] Un visitante no ve el cuerpo de un documento sin publicar: ve el aviso "Texto legal pendiente" y, si hay secciones, sus títulos con bloques `skeleton`.
- [x] El staff ve el cuerpo completo de un documento sin publicar, con el aviso "Borrador: no publicado".
- [x] Un cuerpo con etiquetas HTML se muestra como texto, sin interpretarlas.
- [x] Sin cookie, un navegador con `Accept-Language: es-ES` ve los enlaces de España, y uno con `es-MX` los de LATAM.
- [x] Cambiar el selector del pie guarda la cookie `ambito_legal` y vuelve a la misma página con los enlaces del nuevo ámbito, también con JS desactivado.
- [x] El pie de todas las pantallas tiene "Legal" con privacidad, términos, consentimiento, preguntas frecuentes y el selector de ámbito.
- [x] Al registrarse se guardan `consent_scope` y, si el consentimiento de ese ámbito está publicado, su `vigente_desde` en `consent_version`.
- [x] Con el consentimiento sin publicar, el registro funciona y guarda `consent_version` vacío.
- [x] El registro y la cuenta enlazan al texto de consentimiento y ya no muestran "Texto legal pendiente".
- [x] Las capturas de Django y de la maqueta a 390, 768 y 1280 px no tienen diferencias de estructura. Solo varían el texto de las secciones y el estilo de la pestaña actual.

---

## 6. Decisiones

- **Sí:** solo LATAM y España, como la maqueta. USA va con el inglés, que hoy está apagado.
- **Sí:** textos editables en el admin, divididos en secciones con título y cuerpo. El índice "En esta página" sale solo y un cambio legal no exige desplegar.
- **No:** un solo cuerpo por documento. Sin secciones no hay índice.
- **No:** plantillas fijas en el repo. Cada cambio del cliente exigiría un despliegue.
- **Sí:** cuerpo en texto plano con párrafos (`linebreaks`). Sin dependencias nuevas y sin riesgo de HTML inyectado.
- **No:** Markdown ni HTML libre. Exigen una librería y saneado, o permiten romper el diseño.
- **Sí:** numeración automática por posición ("1. Responsable"), como los pasos de la Home. El admin no escribe números.
- **Sí:** URL `/legal/<documento>/<ámbito>/` con pestañas que son enlaces. Funciona sin JS, se puede compartir y la renderiza el servidor.
- **No:** `?doc=…&ambito=…` ni pestañas en JS, como la maqueta. Era un prototipo estático sin servidor.
- **Sí:** la pestaña actual lleva `aria-current="page"`. `aria-pressed` no es válido en un enlace. `styles.css` solo marca `.tab[aria-pressed="true"]` y no se puede editar, así que la pestaña actual lleva un `style` en línea mínimo con los mismos colores (`background: var(--tinta); color: var(--blanco)`). Es la excepción que ya admite el README, y se pide la regla a la maqueta (pendientes).
- **Sí:** un documento sin publicar responde 200 con el aviso de la maqueta. Los enlaces del pie y del registro nunca llevan a un error.
- **No:** 404 para los documentos sin publicar.
- **Sí:** el staff ve el borrador completo con un aviso, como la vista de staff del curso. Se revisa antes de publicar.
- **Sí:** el ámbito se guarda en la cookie `ambito_legal`. Sin cookie, se usa `Accept-Language` (`es-ES` → España), el mismo criterio que la maqueta (`navigator.language`).
- **No:** `localStorage`. El servidor no lo ve y no podría generar los enlaces.
- **Sí:** selector del pie con un formulario POST y envío automático con JS. Sin JS, botón "Aplicar".
- **No:** selector solo con JS.
- **Sí:** el registro usa el ámbito del pie. No se añade un campo nuevo y la pantalla 02 no cambia.
- **No:** campo "País o región" en el registro.
- **Sí:** `User` guarda el ámbito y la versión aceptada (`consent_scope`, `consent_version`). Es la prueba mínima de qué texto aceptó cada usuario.
- **Sí:** la versión es la fecha de vigencia que pone el admin. Las erratas no generan versiones nuevas.
- **No:** fecha automática de la última edición. Cualquier errata cambiaría la versión.
- **No:** instantáneas inmutables del texto. Añaden un modelo y un flujo de publicación. Quedan para otra spec si hace falta guardar el texto exacto.
- **No:** volver a pedir el consentimiento al cambiar de versión. Se apunta en pendientes.
- **Sí:** el registro funciona aunque el consentimiento no esté publicado, con `consent_version` vacío. No bloquea el desarrollo. Publicarlo es requisito del go-live.
- **Sí:** modelos en `apps/pages`, la app del CMS ligero (SPEC 05).
- **Sí:** seis documentos fijos creados por migración, sin añadir ni borrar. Así no puede faltar un documento ni haber duplicados.
- **Sí:** la URL de la página manda sobre la cookie, y las pestañas no la cambian. La cookie solo cambia desde el selector del pie, que es la elección explícita.

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| Llegar al go-live sin textos legales publicados | Los textos se piden al cliente con el PDF del punto 13 de pendientes. Antes de la SPEC 08 se comprueba que los 6 documentos están publicados |
| La Home publica nombre, inicial y cargo sin que el consentimiento lo explique (riesgo de la SPEC 05) | El texto de consentimiento de cada ámbito debe mencionarlo. Se indica al cliente al pedir los textos. Mientras tanto, "Mostrar opiniones" se puede desactivar |
| El admin corrige el texto de forma relevante y no cambia `vigente_desde` | Ayuda del campo (3.5). La lista del admin muestra "actualizado en" junto a "vigente desde" |
| Sin instantáneas, no se puede saber el texto exacto que aceptó un usuario antiguo | Se guarda la fecha de versión. Si hace falta el texto exacto, el cliente conserva sus versiones o se abre una spec de instantáneas |
| Un usuario de España con el navegador en `es` (sin región) ve LATAM por defecto | Puede cambiarlo en el selector del pie. Su registro guarda el ámbito que tenía al enviarlo |
| La pestaña actual con `style` en línea no coincide del todo con la maqueta | Se compara en la verificación visual y se pide la regla `.tab[aria-current]` a la maqueta |
| Usuarios registrados antes de esta spec sin ámbito ni versión | Quedan con `''` y `None`. La cuenta enlaza al ámbito del visitante. Volver a aceptar queda en pendientes |

---

## Lo que **no** está en esta spec

- Ámbito USA y textos en inglés.
- Volver a pedir el consentimiento cuando cambia de versión.
- Instantáneas del texto de cada versión.
- Redacción jurídica de los textos.
- Banner de cookies, política de cookies y GA4.
- Página de preguntas frecuentes.
- SEO de las páginas legales.
- Campo "País o región" en el registro.
- Formato rico en las secciones.

Cada uno, cuando llegue, va en su propia spec.
