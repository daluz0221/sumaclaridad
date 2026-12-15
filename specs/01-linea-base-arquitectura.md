# SPEC 01 — Línea base: arquitectura, estado actual y hoja de ruta

> **Estado:** Borrador
> **Depende de:** —
> **Fecha:** 2026-12-14
> **Objetivo:** Documentar cómo está construido hoy el proyecto Django de Jefes a Punto, qué cumple del plan de producción y cuál es el orden de las próximas specs.

---

## 1. Por qué existe esta spec

El proyecto avanzó por semanas del `Plan_Accion_Produccion.pdf` sin documentación de arquitectura.
Esta spec congela una foto del código en el commit `284f7c0` ("feat: implementando semana 4").
Sirve como punto de partida para las specs siguientes: ninguna spec futura debe contradecir lo descrito aquí sin decirlo explícitamente.

Esta spec **no implica código nuevo**. Su "plan" es la hoja de ruta de specs (sección 6).

---

## 2. Alcance

**Dentro:**

- Arquitectura y stack actual.
- Estructura de carpetas, apps y responsabilidades.
- Modelo de datos existente.
- Rutas y control de acceso.
- Estado frente al plan semanal (Semanas 0–8).
- Deuda técnica y riesgos detectados.
- Hoja de ruta ordenada de las próximas specs.

**Fuera (para specs futuras):**

- Cualquier cambio de código, incluida la limpieza técnica (va en SPEC 02).
- Reseñas y contacto (SPEC 03).
- Integración real con cuentas externas (Bunny, S3, Resend/SES, reCAPTCHA, GA4).
- Despliegue en AWS.

---

## 3. Arquitectura actual

### 3.1 Patrón

Monolito modular Django.
Cada app de `apps/` representa un contexto del negocio.
El render es 100% server-side con plantillas Django.
No hay SPA, ni API REST, ni HTMX, ni Tailwind (el CSS es propio y provisional).

### 3.2 Stack

| Capa | Tecnología | Dónde |
| --- | --- | --- |
| Lenguaje | Python 3.12 | `Dockerfile` (`python:3.12-slim`) |
| Framework | Django 5.2 | `requirements.txt` |
| Base de datos | PostgreSQL 16 (contenedor) · fallback SQLite si no existe `POSTGRES_DB` | `docker-compose.yml`, `core/settings.py` |
| Configuración | Variables de entorno vía `python-dotenv` (`.env`, plantilla en `.env.example`) | `core/settings.py` |
| Vídeo | Bunny Stream con URL de embed firmada (SHA256 + expiración) | `apps/media_video/services.py` |
| Archivos | Amazon S3 vía `boto3`, URLs prefirmadas de corta duración | `apps/documents/services.py` |
| PDF | `pypdf` (marca de agua) + `reportlab` (overlay y certificado) | `apps/documents/services.py` |
| Correo | Backend de consola de Django (sin proveedor real) | `EMAIL_BACKEND` en settings |
| Servidor | `manage.py runserver` dentro de Docker (solo desarrollo) | `Dockerfile`, `docker-compose.yml` |
| Arranque | `docker/entrypoint.sh` espera a Postgres y ejecuta `migrate` | `docker/` |

### 3.3 Estructura de carpetas

```
sumaclaridad/
├── core/                    # proyecto Django: settings, urls, wsgi, asgi
├── apps/
│   ├── accounts/            # IMPLEMENTADA  usuario, auth, perfil, middleware de acceso
│   ├── catalog/             # IMPLEMENTADA  Course, Module, Resource + comando seed
│   ├── enrollment/          # IMPLEMENTADA  matrícula, avances, certificado, vistas del curso
│   ├── documents/           # IMPLEMENTADA  servicios PDF/S3 + vistas de descarga (sin modelos)
│   ├── media_video/         # IMPLEMENTADA  servicio de firma Bunny (sin modelos ni vistas)
│   ├── reviews/             # VACÍA
│   ├── contact/             # VACÍA
│   ├── notifications/       # VACÍA
│   ├── pages/               # VACÍA
│   └── analytics/           # VACÍA
├── templates/               # base.html, accounts/*, curso/*
├── static/                  # css/app.css, js/app.js (diseño provisional)
├── docker/entrypoint.sh
├── Dockerfile · docker-compose.yml · requirements.txt
├── Plan_Accion_Produccion.pdf · adicionales.txt   # requisitos del cliente
├── maqueta_sumaclaridad/    # maqueta HTML de 12 pantallas (sin versionar en git)
└── maquetas_app/            # referencias visuales + brief de diseño (sin versionar en git)
```

### 3.4 Responsabilidad de cada app y dependencias

| App | Responsabilidad | Depende de |
| --- | --- | --- |
| `accounts` | `User` custom (login por email), registro con consentimiento, login/logout, reset de clave, perfil con estado de matrícula, `EnrollmentMiddleware` | `enrollment` (lee `user.enrollments`) |
| `catalog` | Contenido del curso con campos `*_es`/`*_en` y `TranslatableMixin.pick()` con fallback a español; comando `seed_jefes_a_punto` | `enrollment` (import local en `Module.save()`) |
| `enrollment` | `Enrollment`, `ModuleCompletion`, `Certificate`; `CourseEnrollmentRequiredMixin`; vistas `/curso/`; admin de activación y aprobación | `catalog`, `documents`, `media_video` |
| `documents` | Marca de agua, subida a S3, URL prefirmada, render del certificado; `PdfDownloadView`, `CertificateDownloadView` | `catalog`, `enrollment` |
| `media_video` | `build_embed_url()` y `sign_embed_token()` para Bunny | — |

Observación: hay acoplamiento circular `catalog ↔ enrollment`, resuelto con import local dentro de `Module.save()`.

### 3.5 Rutas

| URL | Vista | Acceso |
| --- | --- | --- |
| `/admin/` | Django Admin | staff |
| `/accounts/register/` | `RegisterView` | público |
| `/accounts/login/` · `/accounts/logout/` | `UserLoginView` · `UserLogoutView` | público |
| `/accounts/profile/` | `ProfileView` | autenticado |
| `/accounts/password-reset/…` (4 rutas) | vistas de reset de Django | público |
| `/accounts/access-denied/` | `AccessDeniedView` (403) | público |
| `/curso/` | `CursoHomeView` | matrícula vigente |
| `/curso/<course>/` | `CourseModuleListView` | matrícula vigente del curso |
| `/curso/<course>/certificado/` | `CertificateDownloadView` | vigente + todos los módulos aprobados |
| `/curso/<course>/<module>/` | `ModuleDetailView` | matrícula vigente del curso |
| `/curso/<course>/<module>/pdf/<id>/` | `PdfDownloadView` | matrícula vigente del curso |
| `/` | **no existe** (devuelve 404) | — |

### 3.6 Control de acceso (dos capas)

1. `apps/accounts/middleware.py` → `EnrollmentMiddleware`: protege todo lo que empieza por `/curso/`.
   No autenticado redirige a login con `?next=`.
   Staff/superuser pasa.
   Sin **ninguna** matrícula vigente devuelve 403 con `accounts/access_denied.html`.
2. `apps/enrollment/mixins.py` → `CourseEnrollmentRequiredMixin`: exige matrícula vigente **del curso de la URL**.
   También filtra cursos no publicados para quien no es staff.

"Vigente" significa `active_access=True` y `now < expiration_date`.

### 3.7 Flujo de negocio implementado

```
Registro (rol visitant, consentimiento) → pago externo (fuera de la app)
→ admin activa Enrollment (acción "Activar matrículas") → fechas = ahora + 6 meses, rol alumno
→ se crean ModuleCompletion "pendiente" para cada módulo
→ alumno navega módulos en cualquier orden: vídeo Bunny firmado + texto + PDF con marca de agua
→ admin aprueba/rechaza ModuleCompletion (acciones o edición)
→ al aprobar el último módulo se genera el Certificate y se sube a S3
→ alumno ve "Descargar certificado" en el listado de módulos
```

### 3.8 Internacionalización (estado real)

- `LANGUAGE_CODE='es'`, `LANGUAGES=[es, en]`, `USE_I18N=True`.
- No hay `LocaleMiddleware`, ni `{% trans %}`, ni archivos `.po`. La carpeta `locale/` de `LOCALE_PATHS` no existe.
- Los textos de la interfaz están en español, escritos directamente en plantillas y formularios.
- El contenido usa campos `*_es`/`*_en` manuales (no `django-modeltranslation`), con fallback a español.
- El idioma efectivo sale de `user.prefer_language`.

**Decisión vigente del cliente:** por ahora no se muestra nada en inglés ni ninguna opción para cambiar de idioma.
Hoy esto **no se cumple** en tres puntos (ver deuda D5).

---

## 4. Modelo de datos actual

Esta spec no introduce datos nuevos. Documenta los existentes.

```python
# apps/accounts/models.py
User(AbstractBaseUser, PermissionsMixin):
    email (unique, USERNAME_FIELD), name, phone, position,
    company?, profession?, prefer_language ['es'|'en'] = 'es',
    role ['visitant'|'alumno'|'admin'] = 'visitant',
    accepted_consent, consent_date?, is_active, is_staff, date_joined

# apps/catalog/models.py
Course:   slug (unique), titulo_es/en, descripcion_es/en, is_published
Module:   course→Course, slug (único por curso), order, titulo_es/en, intro_es/en, is_published
Resource: module→Module, tipo ['texto'|'video'|'pdf'], order, titulo_es/en, texto_es/en,
          video_ref (id Bunny o 'pending://…'), pdf_ref (key S3 o 'pending://…'), is_published

# apps/enrollment/models.py
Enrollment:       user→User, course→Course (único user+course), active_access,
                  activation_date?, expiration_date? (= activación + 6 meses)
ModuleCompletion: enrollment→Enrollment, module→Module (único), estado ['pendiente'|'aprobado'|'rechazado'],
                  aprobado_por→User?, fecha_aprobacion?, notas_admin
Certificate:      enrollment (OneToOne), idioma ['es'|'en'], codigo (uuid hex, unique), generado_en, s3_key
```

Convenciones observadas:

- Nombres de campos mezclan español (`titulo`, `estado`) e inglés (`active_access`, `phone`).
- Toda lógica de negocio vive en métodos de modelo y en `services.py`, no en las vistas.
- Fechas con zona horaria `America/Bogota`.

---

## 5. Estado frente al plan de producción

| Semana | Contenido | Estado |
| --- | --- | --- |
| 0 | Repo, Docker, `.env.example`, README | ✅ Hecho (cuentas externas no verificables desde el repo) |
| 1 | Usuario custom, registro, login, reset, Enrollment, admin, middleware | ✅ Hecho |
| 2 | Course/Module/Resource i18n, vistas de módulos, seed, multi-curso | ✅ Hecho |
| 3 | Bunny firmado, S3, PDF con marca de agua | ✅ Código hecho · ⏳ falta probar con cuentas reales |
| 4 | ModuleCompletion, Certificate, aprobación en admin | ✅ Código hecho · ⏳ depende de S3 para funcionar |
| 5 | Reseñas, contacto, reCAPTCHA, correos, aviso de caducidad | ❌ Pendiente |
| 6 | CMS (Home/About/FAQ), legales, cookies, GA4, i18n base, SEO | ❌ Pendiente |
| 7 | Diseño del cliente, responsive, QA | 🟡 Maqueta HTML lista en `maqueta_sumaclaridad/`, sin aplicar |
| 8 | EC2, Caddy, Gunicorn, backups, Sentry, go-live | ❌ Pendiente |

Avance estimado según el propio plan: **~60%**.

Tests existentes: 44 (`accounts` 6, `catalog` 5, `enrollment` 19, `documents` 10, `media_video` 4).
No se ejecutaron al escribir esta spec: el Python local no tiene `boto3`. Deben correr dentro de Docker.

---

## 6. Hoja de ruta (plan)

Cada paso es una spec independiente que deja el sistema funcional.
Orden confirmado por el usuario para 02 y 03; del 04 en adelante es la propuesta por defecto.

1. **SPEC 02 — Limpieza técnica y modo solo español.** Confirmado:
   - Unificar la validación de acceso duplicada entre `EnrollmentMiddleware` y `CourseEnrollmentRequiredMixin` (D1).
   - Eliminar la variable muerta `is_new_activation` en `Enrollment.save()` (D2).
   - Ocultar el idioma: quitar `prefer_language` del formulario de registro y del perfil, y emitir el certificado siempre en `es`. Se conservan `prefer_language` y los campos `*_en` en los modelos (D5).
   - Almacenamiento local de respaldo cuando `AWS_S3_BUCKET` está vacío, para que aprobar módulos y generar certificados no falle en desarrollo (D3).

   Candidatos a decidir al escribir SPEC 02: D4, D6, D7 y D8.
2. **SPEC 03 — Reseñas moderadas y formulario de contacto.**
   - App `reviews`: estrellas + texto, estados pendiente/aprobada/rechazada, moderación en admin.
   - App `contact`: formulario, enlace `wa.me` y copia al correo del negocio por backend de consola.
   - Sin reCAPTCHA ni proveedor de correo real.
3. **SPEC 04 — Aviso de caducidad a −15 días.** Comando de management idempotente con un flag de "aviso enviado" y correo por consola.
4. **SPEC 05 — Sitio público y CMS ligero.** App `pages`: Home (con FAQ y reseñas aprobadas), About y legales, editables desde el admin. Resuelve también la ruta `/`.
   - **Requisito confirmado por el usuario (2026-12-14):** la Home es pública. Cualquier persona, autenticada o no, con o sin matrícula, puede entrar a `/` y ver la Home; no redirige ni exige login. Sustituye a la `RootRedirectView` provisional de la SPEC 02. La sesión solo cambia la cabecera (estado "Sesión iniciada" de la pantalla 01 de la maqueta).
5. **SPEC 06 — Aplicar la maqueta del cliente.** Llevar las 12 pantallas de `maqueta_sumaclaridad/` a `templates/` y `static/`.
6. **SPEC 07 — Base i18n inactiva.** Marcar los textos de la interfaz con gettext y crear `locale/`, sin exponer selector ni URLs en inglés.
7. **SPEC 08 — Producción.** Gunicorn, Caddy, EC2, `DEBUG=False`, backups a S3, Sentry y UptimeRobot.
8. **Integraciones externas** (cuando existan las cuentas): reCAPTCHA, Resend/SES, GA4 + banner de cookies, prueba real de Bunny y S3.

---

## 7. Deuda técnica detectada

| ID | Problema | Dónde |
| --- | --- | --- |
| D1 | La validación de matrícula vigente está duplicada en middleware y mixin, con criterios distintos (global vs por curso) | `apps/accounts/middleware.py`, `apps/enrollment/mixins.py` |
| D2 | Variable `is_new_activation` calculada y nunca usada | `apps/enrollment/models.py` (`Enrollment.save`) |
| D3 | `ModuleCompletion.save()` y `Enrollment.save()` llaman a S3 de forma síncrona: sin S3 configurado, aprobar el último módulo lanza excepción en el admin | `apps/enrollment/models.py`, `apps/documents/services.py` |
| D4 | `Module.save()` recorre todas las matrículas activas del curso (N consultas) y crea acoplamiento circular con `enrollment` | `apps/catalog/models.py` |
| D5 | El inglés es visible: selector "Idioma preferido" en registro, idioma en perfil, certificado en inglés si el alumno lo eligió | `apps/accounts/forms.py`, `templates/accounts/profile.html`, `Enrollment.issue_certificate_if_ready` |
| D6 | No existe ruta `/` aunque el README indica `http://localhost:8000` | `core/urls.py` |
| D7 | `.env.example` contiene un `SECRET_KEY` con aspecto de clave real | `.env.example` |
| D8 | `role` (`admin`) e `is_staff` expresan lo mismo por separado y pueden desincronizarse | `apps/accounts/models.py` |
| D9 | Cada descarga de PDF crea un objeto nuevo en `tmp/watermarked/` de S3 y no hay limpieza | `apps/documents/services.py` |
| D10 | Docker usa `runserver` y `DEBUG` por defecto es `True` | `Dockerfile`, `docker-compose.yml`, `core/settings.py` |
| D11 | `maqueta_sumaclaridad/` y `maquetas_app/` no están versionadas | raíz del repo |

---

## 8. Criterios de aceptación

- [ ] `docker compose exec web python manage.py test` termina sin fallos en el commit `284f7c0` o posterior.
- [ ] Las rutas de la tabla 3.5 coinciden una a una con `core/urls.py`, `apps/accounts/urls.py` y `apps/enrollment/urls.py`.
- [ ] Los 7 modelos de la sección 4 coinciden en campos con `apps/*/models.py`.
- [ ] Las 5 apps marcadas como VACÍAS en 3.3 siguen teniendo `models.py` y `views.py` sin contenido real.
- [ ] Cada ítem de deuda D1–D11 apunta a un archivo que existe.
- [ ] El usuario revisó la hoja de ruta de la sección 6 y cambió el estado de esta spec a `Aprobado`.

---

## 9. Decisiones

- **Sí:** una spec 01 de línea base antes de escribir specs de funcionalidades. Da un contrato común a las siguientes.
- **Sí:** specs en español con estados `Borrador` / `En revisión` / `Aprobado` / `Implementado` / `Obsoleto`. Coincide con el idioma del código, el plan y el brief.
- **Sí:** por ahora no se muestra nada en inglés ni hay opción de cambio de idioma, pero se mantiene la base (`*_en`, `prefer_language`, `LANGUAGES`) para activarlo en el futuro sin rehacer modelos.
- **No:** migrar a `django-modeltranslation`. Los campos `*_es`/`*_en` manuales ya cumplen y el plan aceptaba cualquiera de las dos opciones.
- **Sí:** la deuda técnica se corrige en una spec propia (SPEC 02), no mezclada con funcionalidades.
- **Sí:** almacenamiento local de respaldo sin S3 (en SPEC 02). Permite desarrollar aprobaciones y certificado sin cuentas externas.
- **Sí:** la siguiente funcionalidad es reseñas + contacto (SPEC 03), siguiendo el orden del plan.
- **No:** reCAPTCHA, Resend/SES y GA4 por ahora. Dependen de cuentas externas que el repo no puede verificar.
- **No:** adelantar la aplicación de la maqueta antes de SPEC 03. Primero se cierran las funcionalidades y luego se viste todo junto.
- **Descartada:** la opción "aprobaciones + certificado" como siguiente paso. Al revisar el repo ya estaba implementada (Semana 4, commit `284f7c0`).

---

## 10. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| Sin S3 configurado, aprobar módulos en el admin falla (D3) | Respaldo de almacenamiento local en SPEC 02 |
| Objetos de `tmp/watermarked/` se acumulan en S3 y generan costo (D9) | Regla de ciclo de vida del bucket (borrar a las 24 h) en SPEC 08 |
| Bunny y S3 solo probados con tests unitarios, no con cuentas reales | Prueba real con 1 vídeo y 1 PDF cuando existan las cuentas (paso 8 de la hoja de ruta) |
| Un alumno que eligió `en` antes de SPEC 02 tiene certificado en inglés | SPEC 02 fija `es`; revisar en el admin los `Certificate` con `idioma='en'` ya emitidos |
| Retraso del cliente con contenido real (el seed tiene textos `STUB`) | El seed sigue siendo idempotente; el contenido real se carga desde el admin |

---

## Lo que **no** está en esta spec

- Ningún cambio de código.
- Limpieza técnica (SPEC 02).
- Reseñas y contacto (SPEC 03).
- Aviso de caducidad, CMS, maqueta, i18n y producción (SPEC 04–08).
- Activar el inglés en la interfaz.

Cada uno, cuando llegue, va en su propia spec.
