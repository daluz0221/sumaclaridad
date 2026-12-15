# Maqueta HTML — Jefes a Punto

Paquete estático (HTML / CSS / JS) según `brief-diseno-interfaz.md`.  
**No es la app real:** no hay backend, pagos ni persistencia. Los formularios solo demuestran estados en el navegador.

## Cómo abrir

1. Abre `index.html` en el navegador (doble clic o servidor estático local).
2. Usa la galería o el **panel de demostración** (barra oscura inferior con borde dorado discontinuo). Ese panel **no forma parte de la UI del alumno**.
3. Revisa mobile (~390×844), tablet (~768×1024) y desktop (~1280×800) con las herramientas de dispositivo del navegador. El contenido desktop no supera 1120px de ancho.

## Tipografía

| Rol | Brief | En esta maqueta |
| --- | --- | --- |
| Display / títulos | Erotique (Regular / Semibold) | **Bodoni Moda** (Google Fonts) — Didone de alto contraste, sustituto libre |
| UI / cuerpo | Poppins | **Poppins** (Google Fonts) |

No se añadió una tercera familia.

## Paleta (tokens exactos del brief)

Papel `#F3EDE2` · Granite `#8A8E73` · Silver `#B5B7A9` · Silk `#B7B1A9` · Tinta `#1A1A1A` · Tinta suave `#3A3A38` · Fondo exhibición `#2C3328` · Blanco roto `#F7F4EE`

## Estructura de archivos

```
index.html                 Galería de revisión
README.md                  Esta guía
css/
  tokens.css               Tokens de color, tipo y espacio
  base.css                 Reset y tipografía base
  components.css           Componentes reutilizables (§7)
  layout.css               Helpers de layout
js/
  main.js                  Menú lámina, FAQ, demos, formularios
pages/
  01-home.html             6.1 Home (+ estados)
  02-registro.html         6.2 Registro
  03-ingreso.html          6.3 Ingreso
  04a…04d-*.html           6.4 Recuperación (4 pasos)
  05-acceso-denegado.html  6.5 Acceso denegado
  06-perfil.html           6.6 Perfil
  07-mis-cursos.html       6.7 Mis cursos
  08-modulos.html          6.8 Módulos (+ certificado)
  09-modulo.html           6.9 Detalle de módulo
  10-opinion.html          6.10 Opinión
  11-legal.html            6.11 Legales
  12-curso-completado.html 6.12 Curso completado (ticket)
assets/
  paper-tear.svg           Motivo de corte de papel
  ticket-edge.svg          Motivo auxiliar de ticket
_refs/                     Brief + PNG de referencia (solo trabajo; no necesarios para abrir la maqueta)
```

## Títulos de módulos (exactos)

1. Bienvenida e introducción  
2. Comunicación con el equipo  
3. Delegación efectiva  
4. Feedback y conversaciones difíciles  
5. Prioridades y gestión del tiempo  
6. Cierre y plan de acción  

## Estados demostrables (parámetro `?demo=`)

| Pantalla | Valores |
| --- | --- |
| Home | `(vacío)` = 2 opiniones; `sin-opiniones`; `sesion` |
| Registro | `(vacío)`; `error` |
| Ingreso | `(vacío)`; `error` |
| Acceso denegado | `(vacío)` sin acceso; `caducada` |
| Perfil | `sin-matricula`; `vigente`; `caducada` |
| Mis cursos | `(vacío)` con curso; `vacio` |
| Módulos | `pendientes`; `algunos`; `completado` (ticket + descarga) |
| Módulo | `(vacío)` completo; `sin-video`; `sin-pdf`; `completado` · `?mod=` slug |
| Opinión | `(vacío)` no enviada; `pendiente`; `publicada` |
| Legal | `?doc=privacidad\|terminos\|consentimiento` · `?ambito=latam\|es\|us` |

## Qué está fuera de alcance (a propósito)

- Backend, Django Admin, pasarela de pago, precios, carrito  
- Descarga real de vídeo o PDF  
- Contenido de museo (obras, artistas, audioguía)  
- Temario inventado: cuerpos marcados como «contenido pendiente del cliente»  
- Textos legales definitivos: «texto legal pendiente» + ámbitos LATAM / España / EE.UU.

## Accesibilidad demo

- Enlace «Saltar al contenido»  
- Menú lámina modal con foco atrapado, Escape y botón cerrar  
- FAQ acordeón (una abierta)  
- Áreas táctiles ≥ 44×44 px en acciones principales  
- Botones deshabilitados con `aria-disabled` / `disabled` (certificado)

## Instalación prevista en el PC del usuario

Carpeta destino pedida: `maquetas_app/maqueta_cursor_bot/`  
*(La copia a Windows la hace el agente padre tras revisión; este paquete vive primero en el box.)*
