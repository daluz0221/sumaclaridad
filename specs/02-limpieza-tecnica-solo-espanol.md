# SPEC 02 — Limpieza técnica y modo solo español

> **Estado:** Implementado
> **Depende de:** SPEC 01
> **Fecha:** 2026-12-14
> **Objetivo:** Corregir la deuda técnica D1–D7 de la SPEC 01 y dejar la interfaz solo en español, con la base del inglés lista para activarse con una variable de entorno.

---

## 1. Por qué existe esta spec

La SPEC 01 detectó 11 problemas.
Siete se pueden corregir ya, con bajo riesgo y sin cuentas externas.
El más urgente es D3: hoy aprobar el último módulo en el admin falla si S3 no está configurado.
Esta spec agrupa esas correcciones para no mezclarlas con funcionalidades nuevas (SPEC 03 en adelante).

---

## 2. Alcance

**Dentro:**

- **D1:** una sola regla de matrícula vigente, `Enrollment.objects.in_effect()`, usada en middleware, mixin, `CursoHomeView` y `ProfileView`. Se mantienen las dos capas.
- **D2:** eliminar la variable muerta `is_new_activation` de `Enrollment.save()`.
- **D3:** almacenamiento local de respaldo en `MEDIA_ROOT/private/` cuando `AWS_S3_BUCKET` está vacío, para el certificado y para el PDF con marca de agua. Solo se permite con `DEBUG=True`.
- **D4:** mover la creación de `ModuleCompletion` al crear módulos desde `Module.save()` a un signal `post_save` en `apps/enrollment/signals.py`.
- **D5:** ocultar el inglés. Una sola función `get_content_language(user)` controlada por `ENGLISH_ENABLED`, sin selector en el registro, sin línea "Idioma" en el perfil y con el certificado siempre en `es`.
- **D6:** ruta `/` que redirige según la sesión.
- **D7:** `SECRET_KEY` de `.env.example` sustituido por un texto evidente.
- Crear `specs/pendientes-para-afinar.md` con la nota de reintentos hacia S3.

**Fuera (para specs futuras):**

- **D8:** sincronizar `role` e `is_staff`. Requiere decidir el modelo de roles.
- **D9:** limpieza de `tmp/watermarked/` en S3 (SPEC 08).
- **D10:** Gunicorn y `DEBUG=False` en Docker (SPEC 08).
- **D11:** versionar las maquetas.
- Reintentos automáticos hacia S3 cuando S3 falla en tiempo de ejecución (queda anotado en `specs/pendientes-para-afinar.md`).
- Migrar a `django-storages`.
- Marcar textos con gettext o crear `locale/` (SPEC 07).
- Regenerar certificados ya emitidos con `idioma='en'`.

---

## 3. Modelo de datos

Esta spec **no crea modelos ni migraciones**.
Reutiliza el modelo documentado en la SPEC 01 (sección 4).

Cambios de configuración y API interna:

```python
# core/settings.py (nuevo)
MEDIA_ROOT = BASE_DIR / 'media'                       # 'media/' ya está en .gitignore
PRIVATE_STORAGE_ROOT = MEDIA_ROOT / 'private'         # nunca se sirve como estático
ENGLISH_ENABLED = env_bool('ENGLISH_ENABLED', False)

# Si DEBUG=False y AWS_S3_BUCKET vacío → raise ImproperlyConfigured
```

```python
# apps/enrollment/models.py
class EnrollmentQuerySet(models.QuerySet):
    def in_effect(self): ...   # active_access=True y expiration_date > now
Enrollment.objects = EnrollmentQuerySet.as_manager()

# apps/catalog/i18n.py
def get_content_language(user) -> str: ...
# ENGLISH_ENABLED=False → siempre 'es'
# ENGLISH_ENABLED=True  → user.prefer_language si es 'es'|'en', si no 'es'

# apps/documents/storage.py
def use_local_storage() -> bool: ...                  # True si AWS_S3_BUCKET vacío
def save_private(key: str, data: bytes) -> str: ...   # escribe en S3 o en PRIVATE_STORAGE_ROOT/key
def read_private(key: str) -> bytes: ...              # lee de S3 o de PRIVATE_STORAGE_ROOT/key
```

Variables de entorno nuevas en `.env.example`:

```
ENGLISH_ENABLED=False
```

Convenciones:

- Las keys locales usan la misma forma que en S3: `certificates/<enrollment_id>/<codigo>.pdf` y, para PDFs base, el valor de `Resource.pdf_ref`.
- En modo local el PDF con marca de agua **no se guarda**: se genera y se devuelve en la respuesta.

---

## 4. Plan de implementación

Cada paso deja el sistema funcional y con todos los tests en verde.

1. **D7 y D2.**
   - En `.env.example`, `SECRET_KEY=cambia-esto-en-produccion`.
   - Eliminar `is_new_activation` en `apps/enrollment/models.py`.
   - Prueba manual: `docker compose exec web python manage.py test` sigue en verde.
2. **D1: regla única de vigencia.**
   - Añadir `EnrollmentQuerySet.in_effect()` como manager de `Enrollment`.
   - Usarlo en `apps/accounts/middleware.py`, `apps/enrollment/mixins.py`, `CursoHomeView` y `ProfileView`.
   - `Enrollment.is_in_effect()` se mantiene para una instancia y usa la misma condición.
   - Test nuevo: `in_effect()` excluye inactivas, caducadas y sin `expiration_date`.
3. **D4: signal de módulos.**
   - Crear `apps/enrollment/signals.py` con un `post_save` de `catalog.Module`. Solo en `created=True`, hace `bulk_create(ignore_conflicts=True)` de `ModuleCompletion` para las matrículas `in_effect()` del curso.
   - Registrarlo en `EnrollmentConfig.ready()`.
   - Borrar el `save()` sobrescrito de `apps/catalog/models.py`, junto con su import de `enrollment`.
   - Test nuevo: crear un módulo en un curso con una matrícula vigente crea exactamente un `ModuleCompletion` pendiente.
4. **D5: idioma único.**
   - Crear `apps/catalog/i18n.py` con `get_content_language`.
   - Añadir `ENGLISH_ENABLED` a settings y a `.env.example`.
   - Sustituir las 5 resoluciones de idioma: `_lang` en `apps/enrollment/views.py`, `ProfileView`, `PdfDownloadView`, `CertificateDownloadView` y `Enrollment.issue_certificate_if_ready`.
   - Tests nuevos: con `ENGLISH_ENABLED=False` y `prefer_language='en'` devuelve `'es'`; con `True`, devuelve `'en'`.
5. **D5: interfaz sin inglés.**
   - Quitar `prefer_language` de `RegisterForm`: el campo y su entrada en `Meta.fields`.
   - Quitar la línea "Idioma" de `templates/accounts/profile.html`.
   - El admin de usuarios no cambia.
   - Tests nuevos: el HTML de `/accounts/register/` no contiene `prefer_language` ni `English`; un usuario registrado queda con `prefer_language='es'`.
6. **D3a: capa de almacenamiento.**
   - Crear `apps/documents/storage.py` con `use_local_storage`, `save_private` y `read_private`.
   - Añadir `MEDIA_ROOT`, `PRIVATE_STORAGE_ROOT` y la comprobación `ImproperlyConfigured` en `core/settings.py`.
   - `store_certificate_pdf` y `fetch_base_pdf` pasan a usar `save_private` y `read_private`.
   - Ajustar los tests existentes que prueban el camino S3 con `@override_settings(AWS_S3_BUCKET='test-bucket')`.
   - Tests nuevos: en modo local, `save_private` escribe en `PRIVATE_STORAGE_ROOT` (en un directorio temporal en tests) y `read_private` lo devuelve.
7. **D3b: descargas en modo local.**
   - `CertificateDownloadView`: en modo local devuelve `FileResponse` con `Content-Disposition: attachment`. En modo S3 mantiene la redirección prefirmada.
   - `PdfDownloadView`: en modo local lee el PDF base con `read_private`, aplica `watermark_pdf` y devuelve el PDF en la respuesta sin guardarlo. En modo S3 no cambia.
   - `PdfDownloadView`: si `read_private` lanza `SuspiciousFileOperation` (un `pdf_ref` que se sale de `PRIVATE_STORAGE_ROOT`), responde 404 en lugar de 400, igual que con un `pdf_ref` `pending://`.
   - Tests nuevos:
     - Un `pdf_ref` como `../../core/settings.py` en modo local responde 404.
     - Con `AWS_S3_BUCKET=''`, aprobar el último módulo desde la acción del admin no lanza excepción y crea el archivo del certificado.
     - Descargar el certificado devuelve 200 con `application/pdf`.
     - Descargar un PDF de módulo devuelve un PDF que contiene el email del alumno.
8. **D6: ruta raíz.**
   - Añadir `RootRedirectView` en `apps/accounts/views.py` y la ruta `''` en `core/urls.py`.
   - Sin sesión redirige a `accounts:login`. Con sesión y matrícula `in_effect()` (o staff) redirige a `curso:home`. Con sesión sin matrícula vigente redirige a `accounts:profile`.
   - Tests nuevos para los tres casos.
9. **Nota de pendientes.**
   - Verificar que existe `specs/pendientes-para-afinar.md` con la nota de reintentos hacia S3.
   - Actualizar el README: ruta `/`, variable `ENGLISH_ENABLED` y modo local sin S3.

---

## 5. Criterios de aceptación

- [ ] `docker compose exec web python manage.py test` pasa sin fallos.
- [ ] `grep -rn "is_new_activation" apps/` no devuelve resultados.
- [ ] `grep -rn "expiration_date__gt" apps/ --include=*.py` solo aparece dentro de `EnrollmentQuerySet.in_effect()` (sin contar tests ni migraciones).
- [ ] `apps/catalog/models.py` no importa nada de `apps.enrollment`.
- [ ] Crear un módulo desde el admin crea un `ModuleCompletion` pendiente por cada matrícula vigente del curso.
- [ ] `/accounts/register/` no muestra ningún selector de idioma ni la palabra "English".
- [ ] `/accounts/profile/` no muestra la línea "Idioma".
- [ ] Con `ENGLISH_ENABLED=False`, un usuario con `prefer_language='en'` ve los títulos en español y recibe el certificado con `idioma='es'`.
- [ ] `grep -rn "prefer_language" apps/ --include=*.py` solo aparece en `accounts/models.py`, `accounts/admin.py`, `catalog/i18n.py`, migraciones y tests.
- [ ] Con `AWS_S3_BUCKET` vacío y `DEBUG=True`, aprobar el último módulo desde el admin no da error y crea `media/private/certificates/<id>/<codigo>.pdf`.
- [ ] Con `AWS_S3_BUCKET` vacío y `DEBUG=True`, el alumno descarga el certificado y el PDF de un módulo, y el PDF lleva su nombre, email y fecha.
- [ ] Con `AWS_S3_BUCKET` vacío y `DEBUG=False`, `python manage.py check` falla con `ImproperlyConfigured`.
- [ ] Con `AWS_S3_BUCKET` vacío, descargar un PDF cuyo `pdf_ref` se sale de `media/private/` responde 404.
- [ ] `/` sin sesión redirige a `/accounts/login/`; con matrícula vigente, a `/curso/`; con sesión sin matrícula vigente, a `/accounts/profile/`.
- [ ] `.env.example` contiene `SECRET_KEY=cambia-esto-en-produccion` y `ENGLISH_ENABLED=False`.
- [ ] Existe `specs/pendientes-para-afinar.md` con la nota de reintentos hacia S3.

---

## 6. Decisiones

- **Sí:** se mantienen las dos capas de acceso (middleware y mixin) con una única regla `in_effect()`. Defensa en profundidad sin duplicar la condición.
- **No:** quitar el middleware. Habría obligado a proteger cada vista nueva a mano.
- **Sí:** almacenamiento local en `MEDIA_ROOT/private/`, servido solo por vistas que revisan el acceso.
- **No:** `django-storages`. Añade una dependencia y obliga a reescribir el código de boto3 que ya funciona.
- **Sí:** el respaldo local se activa por configuración (bucket vacío), no por fallo de S3. Un fallo de S3 en producción sigue siendo un error visible.
- **Sí:** el respaldo local solo con `DEBUG=True`. Evita que producción guarde PDFs en disco del servidor sin darse cuenta.
- **Sí:** en modo local, el PDF con marca de agua se genera y se devuelve sin guardarse. Evita reproducir en disco el problema D9.
- **Sí:** un `pdf_ref` que se sale del almacenamiento privado responde 404 al alumno, no 400. Es coherente con `pending://` y no revela detalles internos. Se decidió durante la implementación del paso 6.
- **No:** páginas 404 y 500 personalizadas en esta spec. Se harán más adelante (anotado en `specs/pendientes-para-afinar.md`).
- **Sí:** `get_content_language` controlado por `ENGLISH_ENABLED`. Activar el inglés en el futuro es cambiar una variable, no buscar valores fijos.
- **No:** fijar `'es'` a mano en los 5 sitios. Habría que deshacerlo al activar el inglés.
- **Sí:** se conservan `prefer_language`, los campos `*_en`, `LANGUAGES` y la opción `en` de `Certificate.idioma`. Son la base para el futuro.
- **Sí:** `prefer_language` sigue visible y editable en el admin. El admin es interno y no lo ve el alumno.
- **No:** regenerar certificados ya emitidos en inglés. No hay alumnos reales todavía.
- **Sí:** D4 con signal `post_save` en `enrollment`. La dependencia queda en un solo sentido (`enrollment → catalog`).
- **Sí:** `/` con sesión pero sin matrícula vigente redirige al perfil y no a `/curso/`. Ajusta la propuesta inicial ("con sesión → `/curso/`"), que llevaba a ese usuario a un 403.
- **No:** D8 en esta spec. Cambiar roles afecta permisos del admin y merece su propia decisión.
- **Pendiente para afinar:** reintentos hacia S3 cuando falle en tiempo de ejecución. Anotado en `specs/pendientes-para-afinar.md`.

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| Los tests actuales de `documents` asumen S3 y pasarían a modo local al no tener bucket en el entorno de tests | Paso 6: `@override_settings(AWS_S3_BUCKET='test-bucket')` en esos tests |
| Tests que escriben en `media/private/` real | Usar `override_settings(PRIVATE_STORAGE_ROOT=<tmpdir>)` en los tests de almacenamiento |
| El `ImproperlyConfigured` rompe un entorno con `DEBUG=False` que aún no tiene bucket | Es el comportamiento buscado; documentarlo en el README |
| El signal no se dispara con `bulk_create` de módulos | Hoy los módulos se crean uno a uno (admin y `seed_jefes_a_punto` con `update_or_create`); documentarlo en el docstring del signal |
| Path traversal con un `pdf_ref` malicioso en modo local | `read_private` resuelve la ruta y rechaza cualquier key que quede fuera de `PRIVATE_STORAGE_ROOT` |

---

## Lo que **no** está en esta spec

- Sincronizar `role` e `is_staff` (D8).
- Limpieza de `tmp/watermarked/` en S3 (D9).
- Gunicorn, Caddy y `DEBUG=False` en Docker (D10).
- Versionar las maquetas (D11).
- Reintentos automáticos hacia S3.
- gettext, `locale/` o cualquier texto en inglés visible.
- Regenerar certificados existentes.

Cada uno, si llega, va en su propia spec.
