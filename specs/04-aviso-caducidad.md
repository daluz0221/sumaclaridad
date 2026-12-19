# SPEC 04 — Aviso de caducidad a −15 días

> **Estado:** Implementado
> **Depende de:** SPEC 01, SPEC 02
> **Fecha:** 2026-12-18
> **Objetivo:** Un comando de management idempotente que envía un correo de texto plano a cada alumno cuya matrícula vigente caduca en 15 días o menos, una sola vez por fecha de caducidad.

---

## 1. Por qué existe esta spec

La matrícula caduca a los 6 meses de activarse (`Enrollment.calculate_expiration_date`).
El plan de producción exige avisar al alumno 15 días antes, y hoy nadie lo hace: el alumno pierde el acceso sin aviso.
La SPEC 01 (hoja de ruta, punto 3) la define así: "Comando de management idempotente con un flag de 'aviso enviado' y correo por consola".

Esta spec estrena `apps/notifications`, la app que el plan reserva para los correos de la plataforma.

---

## 2. Alcance

**Dentro:**

- Campo nuevo `Enrollment.aviso_caducidad_para`: la fecha de caducidad que ya se avisó.
- Selección de las matrículas por avisar: vigentes, que caducan en 15 días o menos y cuya fecha de caducidad aún no se avisó.
- Exclusiones: usuarios inactivos, staff, matrículas con certificado emitido y cursos sin publicar.
- Correo de texto plano en español, con asunto y cuerpo en plantillas.
- Enlace absoluto a la pantalla 08 del curso (`/curso/<slug>/`), construido con el ajuste nuevo `SITE_URL`.
- Servicio `enviar_aviso_caducidad(enrollment)` en `apps/notifications/services.py`.
- Comando `avisar_caducidad` con la opción `--dry-run`.
- Si falla un envío, el comando sigue con los demás, no marca esa matrícula y termina con código de salida 1.
- Admin de matrículas: columna "Aviso de caducidad" de solo lectura, también en el detalle, y filtro "Avisada / Sin avisar".
- README y `specs/pendientes-para-afinar.md`.

**Fuera (para specs futuras):**

- Programar la ejecución diaria (cron). Va en la SPEC 08 (producción). Esta spec solo documenta cómo lanzar el comando.
- Proveedor de correo real (Resend/SES). Se sigue usando el backend de consola.
- Correo en HTML y diseño de los correos (`specs/pendientes-para-afinar.md`, punto 3).
- Instrucciones o contacto para renovar. No hay contacto del negocio definido (punto 10 de pendientes).
- Cabecera `Reply-To`.
- Correo el día de la caducidad o después de caducar.
- Otros correos del plan: bienvenida, contacto y aviso de opinión recibida.
- Modelo de registro de correos enviados.
- Acción del admin para reenviar el aviso a mano.
- Opción `--days` para cambiar la ventana.
- Retirar el nombre "Jefes a Punto" del remitente por defecto (punto 12 de pendientes).
- Correo en inglés.

---

## 3. Modelo de datos

### 3.1 `apps/enrollment/models.py`

Un campo nuevo en `Enrollment`, junto a `expiration_date`:

```python
aviso_caducidad_para = models.DateTimeField(
    null=True,
    blank=True,
    help_text='Fecha de caducidad que ya se avisó al alumno. Si se renueva la matrícula, se vuelve a avisar.',
)
```

Una matrícula está **avisada** cuando `aviso_caducidad_para == expiration_date`.
Al renovar una matrícula (`activate()` pone fechas nuevas), `expiration_date` cambia y la matrícula vuelve a quedar sin avisar.
No hace falta borrar el campo a mano en `activate()` ni en `deactivate()`.

### 3.2 Selección (`EnrollmentQuerySet`)

Método nuevo `por_avisar_caducidad(dias=15)`:

- parte de `in_effect()` (acceso activo y sin caducar);
- `expiration_date <= ahora + dias`;
- `aviso_caducidad_para` vacío o distinto de `expiration_date`;
- excluye `user.is_active=False`, `user.is_staff=True`, las matrículas con `Certificate` y los cursos con `is_published=False`;
- `select_related('user', 'course')` y orden por `expiration_date`.

La constante `DIAS_AVISO_CADUCIDAD = 15` vive en `apps/enrollment/models.py`.

### 3.3 Migración

- `enrollment.0004`: añade `aviso_caducidad_para`. Las matrículas existentes quedan con `None`, es decir, sin avisar.

### 3.4 Ajuste nuevo (`core/settings.py`)

```python
SITE_URL = os.getenv('SITE_URL', 'http://localhost:8000').rstrip('/')
```

Se añade también a `.env.example`, con un comentario: la SPEC 08 lo fija con el dominio real.

### 3.5 Correo

- **Plantillas:**
  - `templates/notifications/aviso_caducidad_subject.txt`: "Tu acceso a {curso} caduca el {fecha}". Una sola línea.
  - `templates/notifications/aviso_caducidad_email.txt`: el cuerpo.
- **Cuerpo:**
  - saludo con el nombre del alumno;
  - el curso y la fecha de caducidad;
  - los días que faltan, en singular o plural ("1 día", "12 días");
  - una frase para que termine los módulos antes de esa fecha;
  - el enlace a `{SITE_URL}/curso/<slug>/`.
  - No menciona la renovación ni ningún contacto.
- **Fecha:** `expiration_date` en la zona horaria del proyecto (`America/Bogota`), en formato largo: "18 de junio de 2027".
- **Título del curso:** `course.localized_titulo(get_content_language(user))`, el mismo criterio que el certificado. Con el inglés apagado, siempre en español.
- **Envío:** `send_mail` con `DEFAULT_FROM_EMAIL`, al `user.email`, con `fail_silently=False`.

### 3.6 Servicio (`apps/notifications/services.py`)

`enviar_aviso_caducidad(enrollment) -> None`:

1. Genera el asunto y el cuerpo con las plantillas (3.5).
2. Envía el correo. Si `send_mail` lanza una excepción, la deja subir y no marca nada.
3. Si el envío va bien, marca la matrícula con `Enrollment.objects.filter(pk=…).update(aviso_caducidad_para=enrollment.expiration_date)`.

Se marca con `update()` y no con `save()` para no disparar los efectos de `Enrollment.save()` (rol, avances y certificado).

### 3.7 Comando (`apps/notifications/management/commands/avisar_caducidad.py`)

```
python manage.py avisar_caducidad [--dry-run]
```

- **Sin opciones:** recorre `Enrollment.objects.por_avisar_caducidad()` y llama a `enviar_aviso_caducidad` para cada una.
  - Por cada envío correcto imprime una línea: "Avisado: {email} — {curso} — caduca el {fecha}".
  - Por cada fallo escribe en stderr: "Error: {email} — {curso}: {mensaje}", y sigue con la siguiente.
  - Al final imprime "Avisos enviados: N. Fallos: M."
  - Si `M > 0`, termina con `CommandError`, es decir, con código de salida 1.
- **`--dry-run`:** imprime la misma línea por matrícula con el prefijo "Se avisaría:" y al final "Simulación: N aviso(s) por enviar." No envía ni marca nada.
- **Sin matrículas por avisar:** imprime "Avisos enviados: 0. Fallos: 0." y termina con código 0.
- **Idempotencia:** ejecutarlo dos veces seguidas envía cada aviso una sola vez.

---

## 4. Plan de implementación

1. **Campo, migración y selección.**
   - `aviso_caducidad_para` (3.1), la migración `enrollment.0004` (3.3), `DIAS_AVISO_CADUCIDAD` y `por_avisar_caducidad()` (3.2).
   - Tests nuevos en `apps/enrollment/tests.py`:
     - una matrícula vigente que caduca dentro de 10 días entra; una que caduca dentro de 20 días no entra;
     - una que caduca dentro de exactamente 15 días entra;
     - una matrícula caducada o desactivada no entra;
     - una avisada (`aviso_caducidad_para == expiration_date`) no entra;
     - una avisada para una fecha anterior (renovada) entra si está en la ventana;
     - no entran un usuario inactivo, un usuario staff, una matrícula con certificado ni un curso sin publicar.
2. **`SITE_URL`, plantillas y servicio.**
   - `SITE_URL` en `core/settings.py` y `.env.example` (3.4).
   - `apps/notifications/services.py` y las dos plantillas de `templates/notifications/` (3.5, 3.6).
   - Tests nuevos en `apps/notifications/tests.py` (con `mail.outbox`):
     - se envía un correo al email del alumno, desde `DEFAULT_FROM_EMAIL`;
     - el asunto y el cuerpo tienen el título del curso y la fecha en formato largo;
     - el cuerpo tiene el enlace absoluto `{SITE_URL}/curso/<slug>/`, con `SITE_URL` cambiado mediante `override_settings`;
     - el cuerpo dice "1 día" con un día restante y "12 días" con doce;
     - tras el envío, `aviso_caducidad_para == expiration_date`;
     - si `send_mail` falla (mock que lanza una excepción), la excepción sube y la matrícula sigue sin marcar;
     - marcar no cambia el rol ni crea avances ni certificados.
3. **Comando `avisar_caducidad`.**
   - `apps/notifications/management/__init__.py`, `commands/__init__.py` y `avisar_caducidad.py` (3.7).
   - Tests nuevos en `apps/notifications/tests.py` (con `call_command`):
     - con dos matrículas por avisar y una fuera de la ventana, envía 2 correos y las marca;
     - la segunda ejecución no envía ninguno;
     - `--dry-run` no envía ni marca, y lista las matrículas;
     - si el envío de una falla, se envía la otra, la que falló queda sin marcar y el comando lanza `CommandError`;
     - sin matrículas por avisar, termina sin error y dice "Avisos enviados: 0. Fallos: 0.".
4. **Admin de matrículas.**
   - `EnrollmentAdmin`: columna "Aviso de caducidad" en `list_display`, que muestra `aviso_caducidad_para` si es igual a `expiration_date` o "—" si no.
   - `aviso_caducidad_para` en `readonly_fields`.
   - Filtro `AvisoCaducidadFilter` ("Aviso de caducidad": "Avisada" / "Sin avisar"), con la regla de 3.1.
   - Tests nuevos:
     - la lista de matrículas responde 200 con la columna;
     - el filtro "Avisada" muestra solo las avisadas para su fecha actual, y "Sin avisar" el resto;
     - el campo no es editable en el detalle.
5. **README y pendientes.**
   - README: sección nueva "Aviso de caducidad", con qué hace el comando, a quién avisa y a quién no, `--dry-run`, `SITE_URL`, que hoy el correo sale por la consola y que debe ejecutarse una vez al día.
   - `specs/pendientes-para-afinar.md`:
     - punto 3: el correo de aviso de caducidad ya existe en texto plano (`templates/notifications/`);
     - punto nuevo "Programar `avisar_caducidad` una vez al día" (origen: SPEC 04; va en la SPEC 08).
6. **Verificación manual.**
   - En Docker, con el backend de consola, crear una matrícula vigente y cambiar su `expiration_date` a 10 días desde la consola de Django (`shell`).
   - `docker compose exec web python manage.py avisar_caducidad --dry-run`: la lista, sin correo en la consola.
   - `docker compose exec web python manage.py avisar_caducidad`: el correo aparece en la consola de `web`, con el asunto, la fecha y el enlace correctos.
   - Ejecutarlo otra vez: "Avisos enviados: 0. Fallos: 0.".
   - En el admin, la matrícula sale como "Avisada".
   - Borrar la matrícula de prueba al terminar.

---

## 5. Criterios de aceptación

- [ ] `docker compose exec web python manage.py test` pasa sin fallos.
- [ ] `makemigrations --check` no detecta cambios pendientes.
- [ ] `avisar_caducidad` envía un correo a cada matrícula vigente que caduca en 15 días o menos y que no está avisada para su fecha de caducidad actual.
- [ ] Una matrícula que caduca en más de 15 días, caducada o desactivada no recibe el correo.
- [ ] Los usuarios inactivos, los usuarios staff, las matrículas con certificado y los cursos sin publicar no reciben el correo.
- [ ] Ejecutar el comando dos veces seguidas envía cada aviso una sola vez.
- [ ] Una matrícula renovada (con fecha de caducidad nueva) vuelve a recibir el aviso cuando entra en la ventana.
- [ ] El correo es de texto plano, en español, con el nombre del alumno, el curso, la fecha de caducidad en formato largo, los días que faltan y el enlace absoluto a `/curso/<slug>/`.
- [ ] El correo no menciona la renovación ni ningún contacto.
- [ ] `--dry-run` lista las matrículas por avisar sin enviar correos ni marcar ninguna.
- [ ] Si falla el envío de una matrícula, las demás se envían, la fallida queda sin marcar y el comando termina con código de salida 1.
- [ ] Marcar una matrícula como avisada no cambia el rol del usuario ni crea avances ni certificados.
- [ ] El admin de matrículas muestra la columna "Aviso de caducidad" y el filtro "Avisada / Sin avisar", y el campo no se puede editar.
- [ ] El README explica el comando, `--dry-run`, `SITE_URL` y que debe ejecutarse una vez al día.

---

## 6. Decisiones

- **Sí:** guardar la fecha de caducidad avisada (`aviso_caducidad_para`). Una renovación cambia `expiration_date` y vuelve a habilitar el aviso sin código extra.
- **No:** un booleano que `activate()` y `deactivate()` deben borrar. Depende de que todo cambio de fechas pase por esos métodos.
- **No:** un modelo de registro de correos en `apps/notifications`. Es más estructura de la que necesita un solo correo. Se puede añadir cuando lleguen los demás correos.
- **Sí:** ventana "faltan 15 días o menos". Si el comando no se ejecuta un día, el aviso sale al siguiente.
- **No:** avisar solo el día exacto 15. Un día sin ejecución perdería el aviso.
- **Sí:** código en `apps/notifications`, la app que el plan reserva para los correos.
- **No:** código en `apps/enrollment`. Los correos futuros quedarían repartidos. En `enrollment` solo van el campo y la selección, porque son datos de la matrícula.
- **Sí:** solo texto plano, como el correo de recuperación. El diseño de los correos es el punto 3 de pendientes.
- **Sí:** el correo enlaza a la pantalla 08 del curso para que el alumno termine los módulos.
- **No:** instrucciones para renovar ni "responde a este correo". El remitente es `no-reply@…` y no hay contacto del negocio definido.
- **No:** cabecera `Reply-To` ni variable `EMAIL_REPLY_TO`. Se decide con el contacto del negocio (punto 10).
- **Sí:** `SITE_URL` en `.env` para las URL absolutas. El comando no tiene request y es un solo valor.
- **No:** `django.contrib.sites`. Añade una tabla y una pantalla de admin para un solo valor.
- **Sí:** si un envío falla, el comando sigue, no marca esa matrícula y termina con código 1. El cron de la SPEC 08 puede detectar el fallo y el aviso se reintenta al día siguiente.
- **No:** detenerse en el primer fallo. Un correo inválido bloquearía los avisos de todos.
- **Sí:** `--dry-run`, para comprobar a quién se avisaría antes de enviar.
- **No:** `--days`. La ventana de 15 días es un requisito del cliente. Los tests manipulan las fechas.
- **Sí:** sin aviso para usuarios inactivos (no pueden entrar), staff (su acceso no depende de la matrícula) y matrículas con certificado (ya terminaron el curso).
- **Sí:** sin aviso para cursos sin publicar. El enlace llevaría a una pantalla que el alumno no puede ver.
- **Sí:** marcar con `update()` y no con `save()`. `Enrollment.save()` asigna el rol, crea avances y puede emitir el certificado.
- **Sí:** programar la ejecución diaria en la SPEC 08, con el resto de la infraestructura de producción.
- **No:** un servicio cron en `docker-compose.yml` ahora. Adelanta infraestructura que aún no está definida.
- **Sí:** el título del curso pasa por `get_content_language`, como el certificado. Con el inglés apagado sale en español, y la plantilla está solo en español.

---

## 7. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| Llegar al go-live sin el comando programado | Punto nuevo en pendientes, asignado a la SPEC 08 |
| Con el backend de consola, el aviso no llega a nadie | Es el estado de todos los correos hasta integrar Resend/SES. El comando y la marca ya funcionan, y solo cambia `EMAIL_BACKEND` |
| Dos ejecuciones simultáneas envían el aviso dos veces | El comando se lanza una vez al día desde un solo cron. No se añade bloqueo |
| El correo se entrega pero se marca como fallido (error después del envío) | Se reenvía al día siguiente. Un aviso duplicado es preferible a uno perdido |
| `SITE_URL` sin configurar en producción: el enlace apunta a `localhost` | La SPEC 08 lo fija. El README lo indica junto al comando |
| El remitente por defecto aún es `no-reply@jefesapunto.com` | Punto 12 de pendientes. Se cambia con `DEFAULT_FROM_EMAIL` sin tocar código |
| El alumno no sabe cómo renovar | El correo no promete nada sobre la renovación. Se añade cuando exista el contacto del negocio (punto 10) |

---

## Lo que **no** está en esta spec

- Programación diaria del comando (cron).
- Proveedor de correo real.
- Correo en HTML y diseño de correos.
- Instrucciones o contacto para renovar, y cabecera `Reply-To`.
- Correo el día de la caducidad o después.
- Bienvenida, contacto y aviso de opinión recibida.
- Modelo de registro de correos.
- Acción del admin para reenviar el aviso.
- Opción `--days`.
- Retirar "Jefes a Punto" del remitente.
- Correo en inglés.

Cada uno, cuando llegue, va en su propia spec.
