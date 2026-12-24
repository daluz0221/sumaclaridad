# Guía de carga del contenido

Documento interno: **no se envía al cliente**. Dice en qué pantalla del admin va cada respuesta de `plantilla-de-contenido.docx`. Los números son los del PDF y el Word.

Si cambia `contenido.py`, actualiza también estas tablas: un test comprueba que están todos los datos.

## Antes de empezar

- **No vuelvas a ejecutar `seed_suma_claridad`** después de cargar el contenido real: sobrescribe los textos.
- El slug del curso se mantiene como `suma-claridad`, aunque cambie el título.
- En la página de inicio, la cantidad de módulos no se escribe con un número fijo. Usa `{modulos}` y `[con uno|con varios]`: «[El módulo|Los {modulos} módulos]».
- Los campos terminados en «en» (inglés) se dejan como están: el inglés está apagado.
- El correo empresarial no se pide al cliente. Se escribe en Admin → Datos de contacto → Correo del negocio.
- El dominio y el remitente de los correos tampoco dependen del cliente: van en las variables de entorno (SPEC 08).

## 1. Confirmaciones rápidas

| Nº | Dato | Pantalla del admin | Campo |
| --- | --- | --- | --- |
| 1.1 | Número de módulos | Modules | No tiene campo: es la cantidad de módulos publicados |
| 1.2 | Orden de los módulos | Modules → cada módulo | Order |
| 1.3 | Persona que aprueba los textos | — | No se carga. Es a quien se pide el visto bueno antes de publicar |

## 2. Curso

| Nº | Dato | Pantalla del admin | Campo |
| --- | --- | --- | --- |
| 2.1 | Título del curso | Courses → curso | Titulo es |
| 2.2 | Descripción del curso | Courses → curso | Descripcion es |
| 2.3 | Foto del curso | Courses → curso | Image |

## 3. Módulos

Se repite por cada módulo. El vídeo, el texto y cada PDF son filas distintas de «Resources», dentro del módulo.

| Nº | Dato | Pantalla del admin | Campo |
| --- | --- | --- | --- |
| 3.1 | Título del módulo | Modules → módulo | Titulo es |
| 3.2 | Introducción del módulo | Modules → módulo | Intro es |
| 3.3 | Resumen para la página de inicio | Modules → módulo | Resumen es |
| 3.4 | Título del vídeo | Modules → módulo → Resources, fila de tipo Vídeo | Titulo es |
| 3.5 | Vídeo | Resources → recurso de tipo Vídeo ya guardado | Vídeo (botón «Subir vídeo») |
| 3.6 | Título del texto de apoyo | Modules → módulo → Resources, fila de tipo Texto | Titulo es |
| 3.7 | Texto de apoyo | Modules → módulo → Resources, fila de tipo Texto | Texto es |
| 3.8 | Títulos de los PDF | Modules → módulo → Resources, una fila de tipo PDF por archivo | Titulo es |
| 3.9 | Archivos PDF | Modules → módulo → Resources, una fila de tipo PDF por archivo | Archivo PDF |

- **Vídeo:** primero se guarda la fila de tipo Vídeo en el módulo. Después, su enlace «Subir vídeo» lleva a la página del recurso, donde se sube el archivo. No cierres esa página hasta que termine la subida.
- **Módulo de ejemplo:** el seed crea «Bienvenida e introducción». Reutilízalo para un módulo real o despublícalo cuando haya otro publicado. No dejes textos que empiecen por `STUB`.

## 4. Página de inicio

Todo está en Admin → Página de inicio.

| Nº | Dato | Pantalla del admin | Campo |
| --- | --- | --- | --- |
| 4.1 | Título, primera parte | 1. Portada | Título, primera parte |
| 4.2 | Título, parte destacada | 1. Portada | Título, parte destacada |
| 4.3 | Texto de la portada | 1. Portada | Texto |
| 4.4 | Foto de la portada | 1. Portada | Foto de fondo |
| 4.5 | Etiqueta del dato | Datos de la portada | Etiqueta |
| 4.6 | Valor del dato | Datos de la portada | Valor |
| 4.7 | Antetítulo | 2. Para quién es | Antetítulo |
| 4.8 | Título | 2. Para quién es | Título |
| 4.9 | Texto | 2. Para quién es | Texto |
| 4.10 | Foto | 2. Para quién es | Imagen |
| 4.11 | Descripción de la foto | 2. Para quién es | Texto alternativo de la imagen |
| 4.12 | Frase destacada | 2. Para quién es | Fila ancha (✦) |
| 4.13 | Valor del dato | Datos del curso | Valor |
| 4.14 | Texto del dato | Datos del curso | Texto |
| 4.15 | Título | 3. Cómo funciona | Título |
| 4.16 | Texto | 3. Cómo funciona | Texto |
| 4.17 | Título del paso | Pasos | Título |
| 4.18 | Texto del paso | Pasos | Texto |
| 4.19 | Pie del paso | Pasos | Pie |
| 4.20 | Título | 4. Índice de módulos | Título |
| 4.21 | Texto | 4. Índice de módulos | Texto |
| 4.22 | Resumen común | 4. Índice de módulos | Resumen común |
| 4.23 | Nota para quien no ha entrado | 4. Índice de módulos | Nota para quien no ha entrado |
| 4.24 | Nota para quien no tiene matrícula | 4. Índice de módulos | Nota para quien no tiene matrícula vigente |
| 4.25 | Antetítulo | 5. Opiniones | Antetítulo |
| 4.26 | Título | 5. Opiniones | Título |
| 4.27 | Antetítulo | 6. Preguntas frecuentes | Antetítulo |
| 4.28 | Título | 6. Preguntas frecuentes | Título |
| 4.29 | Pregunta | Preguntas frecuentes (lista) | Pregunta |
| 4.30 | Respuesta | Preguntas frecuentes (lista) | Respuesta |
| 4.31 | ¿Sale en la página de inicio? | Preguntas frecuentes (lista) | Mostrar en home |
| 4.32 | Título, primera parte | 7. Cierre | Título, primera parte |
| 4.33 | Título, parte destacada | 7. Cierre | Título, parte destacada |
| 4.34 | Foto de cierre | 7. Cierre | Foto de fondo |

## 5. Contacto

| Nº | Dato | Pantalla del admin | Campo |
| --- | --- | --- | --- |
| 5.1 | Número de WhatsApp | Datos de contacto | Número de WhatsApp |
| 5.2 | Texto inicial del mensaje | Datos de contacto | Texto inicial del mensaje de WhatsApp |

El número se escribe solo con dígitos, sin «+» ni espacios: `+34 600 000 000` → `34600000000`.

## 6. Certificado

El certificado todavía no los usa. Se guardan en la carpeta de Drive hasta que haya una spec para añadirlos.

| Nº | Dato | Pantalla del admin | Campo |
| --- | --- | --- | --- |
| 6.1 | Nombre de quien firma | — | Se guarda |
| 6.2 | Cargo de quien firma | — | Se guarda |
| 6.3 | Imagen de la firma | — | Se guarda |
| 6.4 | Logotipo | — | Se guarda |

## 7. Datos para los textos legales

No se cargan directamente: sirven para redactar los borradores en la SPEC 16b.

| Nº | Dato | Pantalla del admin | Campo |
| --- | --- | --- | --- |
| 7.1 | Nombre o razón social del responsable | — | SPEC 16b |
| 7.2 | Identificación fiscal | — | SPEC 16b |
| 7.3 | Domicilio | — | SPEC 16b |
| 7.4 | Representante legal | — | SPEC 16b |
| 7.5 | Otro responsable para Latinoamérica o España | — | SPEC 16b |
| 7.6 | Correo de privacidad para Latinoamérica | — | SPEC 16b |
| 7.7 | Correo de privacidad para España | — | SPEC 16b |
| 7.8 | Países donde se vende el curso | — | SPEC 16b |
| 7.9 | Precio del curso | — | SPEC 16b |
| 7.10 | Forma de pago | — | SPEC 16b |
| 7.11 | Política de devoluciones | — | SPEC 16b |
| 7.12 | Edad mínima para registrarse | — | SPEC 16b |
| 7.13 | Tiempo que se conservan los datos de los alumnos | — | SPEC 16b |
| 7.14 | Tiempo que se conservan los mensajes de contacto | — | SPEC 16b |
| 7.15 | Ley y tribunales aplicables | — | SPEC 16b |
