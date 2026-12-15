# Jefes a Punto — Suma Claridad

## Requisitos
- Docker Desktop
- Git

## Arranque local
cp .env.example .env
docker compose up --build

# En otra terminal, crear superusuario:
docker compose exec web python manage.py createsuperuser

## URLs
- App: http://localhost:8000 — redirige según la sesión:
  - sin sesión → login
  - staff o matrícula vigente → `/curso/`
  - con sesión sin matrícula vigente → `/accounts/profile/`
- Admin: http://localhost:8000/admin
- Registro: http://localhost:8000/accounts/register/
- Curso (requiere matrícula activa): http://localhost:8000/curso/

## Idioma
La interfaz y el contenido se muestran solo en español.
La base del inglés está lista (campos `*_en`, `User.prefer_language`), pero apagada:
- `ENGLISH_ENABLED=False` (por defecto): todo en español, también el certificado.
- `ENGLISH_ENABLED=True`: el contenido respeta el idioma preferido del alumno (editable solo desde el admin).

El idioma se decide en un único punto: `apps/catalog/i18n.py` → `get_content_language(user)`.

## PDFs y certificados sin S3 (modo local)
Si `AWS_S3_BUCKET` está vacío, los PDFs privados se guardan en `media/private/` (ignorado por git):
- Certificados: `media/private/certificates/<id_matricula>/<codigo>.pdf`.
- PDFs de módulo: copiar el PDF base a `media/private/<pdf_ref>` (mismo valor que `Resource.pdf_ref`).
- La descarga pasa por la vista, que comprueba la matrícula. El PDF con marca de agua no se guarda.

El modo local **solo funciona con `DEBUG=True`**.
Con `DEBUG=False` y sin `AWS_S3_BUCKET`, Django no arranca (`ImproperlyConfigured`).

## Tests
docker compose exec web python manage.py test



## Pendientes mios
- revisar las variables de entorno y contrastar con IA