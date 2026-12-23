"""
Inventario de lo que se pide al cliente (SPEC 16).

De aquí salen el PDF y el Word, con los mismos datos y los mismos números. Los
textos los lee el cliente: sin términos técnicos (lo comprueba tests.py).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Dato:
    numero: str              # '3.2'. El mismo en el PDF, en el Word y en la guía
    nombre: str
    explicacion: str         # Qué es y dónde se ve, sin términos técnicos
    ejemplo: str
    obligatorio: bool
    campo: str = ''          # 'pages.HomePage.hero_texto_es'. Vacío si no va al admin
    limite: str = ''         # Solo si no sale del modelo: 'Hasta 10 MB'
    largo: bool = False      # Hueco grande en el Word
    bloque: str = ''         # Subtítulo que agrupa datos seguidos: 'Portada'
    copiar_por: str = ''     # Ficha que se copia dentro de la sección: 'pregunta'


@dataclass(frozen=True)
class Seccion:
    numero: int
    titulo: str
    introduccion: str
    datos: tuple[Dato, ...]
    repetible: bool = False  # Toda la sección es una ficha que el cliente copia


def campo_del_modelo(ruta):
    """'pages.HomePage.hero_texto_es' → el campo del modelo. Necesita Django cargado."""
    from django.apps import apps

    app, modelo, campo = ruta.split('.')
    return apps.get_model(app, modelo)._meta.get_field(campo)


def limite_de(dato):
    """
    Límite que se muestra al cliente. El de los textos se lee del modelo.

    `dato.limite` va primero porque los campos de archivo también tienen
    max_length, pero es el de la ruta guardada, no algo que escriba el cliente.
    """
    if dato.limite or not dato.campo:
        return dato.limite
    maximo = getattr(campo_del_modelo(dato.campo), 'max_length', None)
    return f'Máximo {maximo} caracteres' if maximo else ''


_FOTO = (
    'JPG o PNG de hasta 10 MB, con derecho a usarla y con permiso de las personas que aparezcan'
)
_FOTO_FONDO = f'Horizontal, al menos 2000 px de ancho. {_FOTO}'
_FOTO_FONDO_AVISO = (
    'Lleva un velo oscuro y texto encima: mejor una foto que no tenga texto propio.'
)
_ANTETITULO = 'Línea corta que se lee encima del título.'

_PORTADA = 'Portada'
_DATOS_PORTADA = 'Portada: datos (hasta 4)'
_PARA_QUIEN = 'Para quién es'
_DATOS_PARA_QUIEN = 'Para quién es: datos (hasta 4)'
_PASOS = 'Cómo funciona'
_FICHA_PASO = 'Cómo funciona: pasos (hasta 4)'
_MODULOS = 'Módulos'
_OPINIONES = 'Opiniones'
_FAQ = 'Preguntas frecuentes'
_FICHA_FAQ = 'Preguntas frecuentes: cada pregunta'
_CIERRE = 'Cierre'


SECCIONES = (
    Seccion(
        numero=1,
        titulo='Confirmaciones rápidas',
        introduccion=(
            'Son pocas respuestas y son las que más nos frenan. '
            'Si puedes, envíanos esta sección antes que el resto.'
        ),
        datos=(
            Dato(
                '1.1', 'Número de módulos',
                'Cuántos módulos tendrá el curso. Hoy contamos con un curso de unos 3 módulos, '
                'pero necesitamos que lo confirmes.',
                '3 módulos.',
                True,
            ),
            Dato(
                '1.2', 'Orden de los módulos',
                'En qué orden se muestran. El alumno puede abrirlos en el orden que quiera.',
                '1. Comunicación. 2. Delegación. 3. Prioridades.',
                True,
                largo=True,
            ),
            Dato(
                '1.3', 'Persona que aprueba los textos',
                'Nombre y correo de quien da el visto bueno final a los textos que se publican.',
                'Nombre y apellido, correo@ejemplo.com.',
                True,
            ),
        ),
    ),
    Seccion(
        numero=2,
        titulo='Curso',
        introduccion='La presentación general del curso. La ven los alumnos al entrar con su cuenta.',
        datos=(
            Dato(
                '2.1', 'Título del curso',
                'El nombre del curso, tal como debe leerse en la web y en el certificado.',
                'Liderazgo para equipos pequeños',
                True,
                campo='catalog.Course.titulo_es',
            ),
            Dato(
                '2.2', 'Descripción del curso',
                'Dos o tres frases que explican de qué trata. Se ve junto al título del curso.',
                'Aprenderás a organizar reuniones, repartir tareas y dar opiniones útiles a tu equipo.',
                True,
                campo='catalog.Course.descripcion_es',
                largo=True,
            ),
            Dato(
                '2.3', 'Foto del curso',
                'Se ve en la tarjeta del curso y en la pantalla que aparece al completarlo. '
                'Deja lo importante en el centro: en algunas pantallas se recorta.',
                'Archivo curso.jpg, en la carpeta 01-curso.',
                True,
                campo='catalog.Course.image',
                limite=f'Horizontal, al menos 1600 × 1000 px. {_FOTO}',
            ),
        ),
    ),
    Seccion(
        numero=3,
        titulo='Módulos',
        introduccion=(
            'Esta ficha es para un solo módulo. En el Word, cópiala una vez por cada módulo '
            'del curso. Cada módulo tiene un vídeo, un texto de apoyo y uno o varios PDF.'
        ),
        repetible=True,
        datos=(
            Dato(
                '3.1', 'Título del módulo',
                'El nombre del módulo. Se ve en la página de inicio y dentro del curso.',
                'Reuniones que sirven',
                True,
                campo='catalog.Module.titulo_es',
            ),
            Dato(
                '3.2', 'Introducción del módulo',
                'Un párrafo que el alumno lee al abrir el módulo, antes de ver el vídeo.',
                'En este módulo verás cómo preparar una reunión, dirigirla y cerrar acuerdos claros.',
                True,
                campo='catalog.Module.intro_es',
                largo=True,
            ),
            Dato(
                '3.3', 'Resumen para la página de inicio',
                'Una frase que ve cualquier visitante en la lista de módulos. '
                'Si la dejas vacía, se usa el resumen común (dato 4.22).',
                'Prepara, dirige y cierra reuniones con acuerdos claros.',
                False,
                campo='catalog.Module.resumen_es',
            ),
            Dato(
                '3.4', 'Título del vídeo',
                'El nombre que se lee junto al vídeo.',
                'Cómo preparar una reunión en diez minutos',
                True,
                campo='catalog.Resource.titulo_es',
            ),
            Dato(
                '3.5', 'Vídeo',
                'Un solo vídeo por módulo: la plataforma no publica más de uno. '
                'Súbelo a la carpeta de su módulo.',
                'Archivo modulo-01-video.mp4, en la carpeta 02-modulos/modulo-01.',
                True,
                campo='catalog.Resource.video_ref',
                limite='MP4, Full HD (1920 × 1080), de unos 25 minutos como mucho',
            ),
            Dato(
                '3.6', 'Título del texto de apoyo',
                'El nombre del texto que acompaña al vídeo.',
                'Ideas clave del módulo',
                True,
                campo='catalog.Resource.titulo_es',
            ),
            Dato(
                '3.7', 'Texto de apoyo',
                'El texto que el alumno lee dentro del módulo. Deja una línea en blanco entre párrafos.',
                'Una buena reunión empieza antes de sentarse a la mesa. Define el objetivo y avisa a tiempo.',
                True,
                campo='catalog.Resource.texto_es',
                largo=True,
            ),
            Dato(
                '3.8', 'Títulos de los PDF',
                'El nombre que ve el alumno para cada PDF. Escribe uno por línea, '
                'en el mismo orden que los archivos. El límite es para cada título.',
                '01: Guía para preparar reuniones. 02: Plantilla de acuerdos.',
                True,
                campo='catalog.Resource.titulo_es',
                largo=True,
            ),
            Dato(
                '3.9', 'Archivos PDF',
                'Los documentos del módulo. No pueden tener contraseña, porque la plataforma les '
                'añade una marca de agua con los datos del alumno.',
                'Archivos modulo-01-pdf-01.pdf y modulo-01-pdf-02.pdf, en la carpeta 02-modulos/modulo-01.',
                True,
                campo='catalog.Resource.pdf_ref',
                limite='Hasta 20 MB cada uno y sin contraseña',
            ),
        ),
    ),
    Seccion(
        numero=4,
        titulo='Página de inicio',
        introduccion=(
            'Es la página pública, la primera que ve quien visita la web. Escribe los textos desde '
            'cero, con tus palabras. Van en el mismo orden en que se leen en la página. '
            'Al enviarnos una foto, nos confirmas que tienes derecho a usarla y el permiso de '
            'las personas que aparecen.'
        ),
        datos=(
            Dato(
                '4.1', 'Título, primera parte',
                'El título grande de la portada tiene dos partes. Esta es la primera.',
                'Dirige mejor,',
                True,
                campo='pages.HomePage.hero_titulo_inicio_es',
                bloque=_PORTADA,
            ),
            Dato(
                '4.2', 'Título, parte destacada',
                'La segunda parte del título. Se ve en letra más gruesa.',
                'desde hoy',
                True,
                campo='pages.HomePage.hero_titulo_destacado_es',
                bloque=_PORTADA,
            ),
            Dato(
                '4.3', 'Texto de la portada',
                'Una o dos frases debajo del título: qué ofreces y a quién.',
                'Un curso en línea para responsables de equipo que quieren trabajar con más orden.',
                True,
                campo='pages.HomePage.hero_texto_es',
                bloque=_PORTADA,
            ),
            Dato(
                '4.4', 'Foto de la portada',
                f'Ocupa todo el fondo de la portada. {_FOTO_FONDO_AVISO}',
                'Archivo inicio-portada.jpg, en la carpeta 03-inicio.',
                True,
                campo='pages.HomePage.hero_imagen',
                limite=_FOTO_FONDO,
                bloque=_PORTADA,
            ),
            Dato(
                '4.5', 'Etiqueta del dato',
                'La portada muestra hasta 4 datos breves. Cada uno tiene una etiqueta y un valor. '
                'Esta es la etiqueta.',
                'Idioma',
                True,
                campo='pages.HomeHeroFact.etiqueta_es',
                bloque=_DATOS_PORTADA,
                copiar_por='dato, hasta 4',
            ),
            Dato(
                '4.6', 'Valor del dato',
                'Lo que se lee junto a la etiqueta.',
                'Español',
                True,
                campo='pages.HomeHeroFact.valor_es',
                bloque=_DATOS_PORTADA,
                copiar_por='dato, hasta 4',
            ),
            Dato(
                '4.7', 'Antetítulo',
                _ANTETITULO,
                'Sobre el programa',
                False,
                campo='pages.HomePage.curso_antetitulo_es',
                bloque=_PARA_QUIEN,
            ),
            Dato(
                '4.8', 'Título',
                'El título del apartado que explica a quién va dirigido el curso.',
                'Pensado para responsables de equipo',
                True,
                campo='pages.HomePage.curso_titulo_es',
                bloque=_PARA_QUIEN,
            ),
            Dato(
                '4.9', 'Texto',
                'Uno o dos párrafos: a quién ayuda el curso y cómo. '
                'Deja una línea en blanco entre párrafos.',
                'Si coordinas a varias personas y te falta tiempo, este curso te ayuda a ordenar la semana.',
                True,
                campo='pages.HomePage.curso_texto_es',
                largo=True,
                bloque=_PARA_QUIEN,
            ),
            Dato(
                '4.10', 'Foto',
                'Se ve al lado del texto, con la parte de arriba en forma de arco.',
                'Archivo inicio-para-quien-es.jpg, en la carpeta 03-inicio.',
                True,
                campo='pages.HomePage.curso_imagen',
                limite=f'Vertical, al menos 1200 × 1500 px. {_FOTO}',
                bloque=_PARA_QUIEN,
            ),
            Dato(
                '4.11', 'Descripción de la foto',
                'Una frase que cuenta qué se ve en la foto. La escuchan las personas que no pueden verla.',
                'Tres personas conversan alrededor de una mesa con papeles.',
                True,
                campo='pages.HomePage.curso_imagen_alt_es',
                bloque=_PARA_QUIEN,
            ),
            Dato(
                '4.12', 'Frase destacada',
                'Una frase que se ve en una fila propia, debajo de los datos de este apartado.',
                'Al terminar recibes un certificado con tu nombre.',
                False,
                campo='pages.HomePage.curso_dato_ancho_es',
                bloque=_PARA_QUIEN,
            ),
            Dato(
                '4.13', 'Valor del dato',
                'Este apartado muestra hasta 4 datos del curso. El valor es un número o una '
                'palabra muy corta, en letra grande.',
                '100 %',
                True,
                campo='pages.HomeFact.valor_es',
                bloque=_DATOS_PARA_QUIEN,
                copiar_por='dato, hasta 4',
            ),
            Dato(
                '4.14', 'Texto del dato',
                'Lo que explica el valor.',
                'en línea, desde el móvil o el ordenador',
                True,
                campo='pages.HomeFact.texto_es',
                bloque=_DATOS_PARA_QUIEN,
                copiar_por='dato, hasta 4',
            ),
            Dato(
                '4.15', 'Título',
                'El título del apartado que explica los pasos para hacer el curso.',
                'Empieza en pocos pasos',
                True,
                campo='pages.HomePage.pasos_titulo_es',
                bloque=_PASOS,
            ),
            Dato(
                '4.16', 'Texto',
                'Una o dos frases debajo del título.',
                'Te acompañamos desde el primer día hasta que terminas.',
                False,
                campo='pages.HomePage.pasos_texto_es',
                largo=True,
                bloque=_PASOS,
            ),
            Dato(
                '4.17', 'Título del paso',
                'Se muestran hasta 4 pasos, numerados. Este es el título de cada uno.',
                'Reserva tu plaza',
                True,
                campo='pages.HomeStep.titulo_es',
                bloque=_FICHA_PASO,
                copiar_por='paso, hasta 4',
            ),
            Dato(
                '4.18', 'Texto del paso',
                'Qué tiene que hacer la persona en este paso.',
                'Escríbenos y te contamos cómo hacer el pago.',
                True,
                campo='pages.HomeStep.texto_es',
                bloque=_FICHA_PASO,
                copiar_por='paso, hasta 4',
            ),
            Dato(
                '4.19', 'Pie del paso',
                'Una o dos palabras que se leen debajo, después del número del paso.',
                '«Reserva» se lee como «Paso 01 · Reserva».',
                False,
                campo='pages.HomeStep.pie_es',
                bloque=_FICHA_PASO,
                copiar_por='paso, hasta 4',
            ),
            Dato(
                '4.20', 'Título',
                'El título de la lista de módulos.',
                'Qué vas a aprender',
                True,
                campo='pages.HomePage.modulos_titulo_es',
                bloque=_MODULOS,
            ),
            Dato(
                '4.21', 'Texto',
                'Una o dos frases que presentan la lista.',
                'Cada módulo trata un tema concreto y termina con material para practicar.',
                False,
                campo='pages.HomePage.modulos_texto_es',
                largo=True,
                bloque=_MODULOS,
            ),
            Dato(
                '4.22', 'Resumen común',
                'La frase que se muestra en los módulos que no tienen un resumen propio (dato 3.3).',
                'Incluye vídeo, lectura y material para descargar.',
                False,
                campo='pages.HomePage.modulos_resumen_comun_es',
                bloque=_MODULOS,
            ),
            Dato(
                '4.23', 'Nota para quien no ha entrado',
                'Se lee debajo de la lista cuando la persona no ha entrado con su cuenta.',
                '¿Ya eres alumno? Entra para ver los módulos.',
                False,
                campo='pages.HomePage.modulos_nota_anonimo_es',
                bloque=_MODULOS,
            ),
            Dato(
                '4.24', 'Nota para quien no tiene matrícula',
                'Se lee debajo de la lista cuando la persona tiene cuenta, pero no un acceso activo '
                'al curso.',
                'Tu cuenta aún no tiene acceso al curso. Escríbenos y te ayudamos.',
                False,
                campo='pages.HomePage.modulos_nota_sin_acceso_es',
                bloque=_MODULOS,
            ),
            Dato(
                '4.25', 'Antetítulo',
                _ANTETITULO,
                'Experiencias',
                False,
                campo='pages.HomePage.opiniones_antetitulo_es',
                bloque=_OPINIONES,
            ),
            Dato(
                '4.26', 'Título',
                'El título del apartado con las opiniones de los alumnos. Las opiniones no hay que '
                'enviarlas: las escriben ellos en la web.',
                'Así lo cuentan nuestros alumnos',
                True,
                campo='pages.HomePage.opiniones_titulo_es',
                bloque=_OPINIONES,
            ),
            Dato(
                '4.27', 'Antetítulo',
                _ANTETITULO,
                'Dudas habituales',
                False,
                campo='pages.HomePage.faq_antetitulo_es',
                bloque=_FAQ,
            ),
            Dato(
                '4.28', 'Título',
                'El título del apartado de preguntas frecuentes.',
                'Resolvemos tus dudas',
                True,
                campo='pages.HomePage.faq_titulo_es',
                bloque=_FAQ,
            ),
            Dato(
                '4.29', 'Pregunta',
                'Una duda habitual, escrita como la haría un alumno. Envía todas las que quieras.',
                '¿Puedo hacer el curso desde el móvil?',
                True,
                campo='pages.FaqItem.pregunta_es',
                bloque=_FICHA_FAQ,
                copiar_por='pregunta',
            ),
            Dato(
                '4.30', 'Respuesta',
                'La respuesta, clara y breve.',
                'Sí. Funciona en el móvil, en la tableta y en el ordenador.',
                True,
                campo='pages.FaqItem.respuesta_es',
                largo=True,
                bloque=_FICHA_FAQ,
                copiar_por='pregunta',
            ),
            Dato(
                '4.31', '¿Sale en la página de inicio?',
                'Todas las preguntas salen en la página de preguntas frecuentes. '
                'Indica si esta debe salir también en la página de inicio.',
                'Sí.',
                True,
                campo='pages.FaqItem.mostrar_en_home',
                bloque=_FICHA_FAQ,
                copiar_por='pregunta',
            ),
            Dato(
                '4.32', 'Título, primera parte',
                'La página termina con un título grande en dos partes. Esta es la primera.',
                'Da el siguiente',
                True,
                campo='pages.HomePage.cierre_titulo_inicio_es',
                bloque=_CIERRE,
            ),
            Dato(
                '4.33', 'Título, parte destacada',
                'La segunda parte del título. Se ve en letra más gruesa.',
                'paso',
                True,
                campo='pages.HomePage.cierre_titulo_destacado_es',
                bloque=_CIERRE,
            ),
            Dato(
                '4.34', 'Foto de cierre',
                f'Ocupa todo el fondo del final de la página. {_FOTO_FONDO_AVISO}',
                'Archivo inicio-cierre.jpg, en la carpeta 03-inicio.',
                True,
                campo='pages.HomePage.cierre_imagen',
                limite=_FOTO_FONDO,
                bloque=_CIERRE,
            ),
        ),
    ),
    Seccion(
        numero=5,
        titulo='Contacto',
        introduccion='Para que los visitantes puedan escribirte por WhatsApp desde la web.',
        datos=(
            Dato(
                '5.1', 'Número de WhatsApp',
                'El número que atenderá los mensajes, con el prefijo del país.',
                '+34 600 000 000',
                True,
                campo='contact.DatosContacto.whatsapp_numero',
                limite='Entre 8 y 15 cifras, contando el prefijo',
            ),
            Dato(
                '5.2', 'Texto inicial del mensaje',
                'Aparece ya escrito cuando alguien abre el chat. La persona puede cambiarlo.',
                'Hola, me gustaría recibir información sobre el curso.',
                False,
                campo='contact.DatosContacto.whatsapp_texto',
            ),
        ),
    ),
    Seccion(
        numero=6,
        titulo='Certificado',
        introduccion=(
            'El certificado que descarga el alumno al completar el curso. Hoy no muestra la firma '
            'ni el logotipo: añadirlos es un cambio aparte. Te los pedimos ahora para tenerlos '
            'preparados.'
        ),
        datos=(
            Dato(
                '6.1', 'Nombre de quien firma',
                'Nombre completo de la persona que firma los certificados.',
                'Nombre y apellidos.',
                False,
            ),
            Dato(
                '6.2', 'Cargo de quien firma',
                'El cargo que debe leerse debajo del nombre.',
                'Directora de formación',
                False,
            ),
            Dato(
                '6.3', 'Imagen de la firma',
                'La firma escaneada o hecha en digital, sin nada más en la imagen.',
                'Archivo certificado-firma.png, en la carpeta 04-certificado.',
                False,
                limite='PNG con fondo transparente',
            ),
            Dato(
                '6.4', 'Logotipo',
                'El logotipo que debe llevar el certificado.',
                'Archivo certificado-logo.png, en la carpeta 04-certificado.',
                False,
                limite='PNG con fondo transparente',
            ),
        ),
    ),
    Seccion(
        numero=7,
        titulo='Datos para los textos legales',
        introduccion=(
            'Con estos datos preparamos los borradores de la política de privacidad, los términos '
            'y el consentimiento. Te los enviaremos, y tu abogado tiene que validarlos antes de '
            'publicarlos. No hace falta que redactes nada legal.'
        ),
        datos=(
            Dato(
                '7.1', 'Nombre o razón social del responsable',
                'La persona o la empresa que responde legalmente por el curso y por los datos de '
                'los alumnos.',
                'Empresa de Ejemplo, S. L.',
                True,
            ),
            Dato(
                '7.2', 'Identificación fiscal',
                'El número fiscal del responsable, con el nombre del documento en su país.',
                'NIF B00000000',
                True,
            ),
            Dato(
                '7.3', 'Domicilio',
                'La dirección completa del responsable, con ciudad y país.',
                'Calle de Ejemplo, 1, 28000 Madrid, España',
                True,
            ),
            Dato(
                '7.4', 'Representante legal',
                'La persona que firma en nombre del responsable, y su cargo.',
                'Nombre y apellidos, administradora única.',
                True,
            ),
            Dato(
                '7.5', 'Otro responsable para Latinoamérica o España',
                'Solo si el responsable no es el mismo en Latinoamérica y en España. Escribe sus '
                'mismos cuatro datos e indica a qué zona corresponde cada responsable.',
                'En Latinoamérica: Empresa de Ejemplo, S. A. S., su número fiscal, su domicilio y '
                'su representante.',
                False,
                largo=True,
            ),
            Dato(
                '7.6', 'Correo de privacidad para Latinoamérica',
                'A dónde escriben los alumnos de Latinoamérica para consultar o borrar sus datos.',
                'privacidad@ejemplo.com',
                True,
            ),
            Dato(
                '7.7', 'Correo de privacidad para España',
                'Lo mismo, para los alumnos de España. Puede ser el mismo correo.',
                'privacidad@ejemplo.com',
                True,
            ),
            Dato(
                '7.8', 'Países donde se vende el curso',
                'Todos los países donde aceptarás alumnos.',
                'Colombia, México y España.',
                True,
            ),
            Dato(
                '7.9', 'Precio del curso',
                'El precio y la moneda. Indica si incluye impuestos y si cambia según el país.',
                '100 €, impuestos incluidos, igual en todos los países.',
                True,
            ),
            Dato(
                '7.10', 'Forma de pago',
                'Cómo paga el alumno. El pago se hace fuera de la plataforma.',
                'Transferencia bancaria.',
                True,
            ),
            Dato(
                '7.11', 'Política de devoluciones',
                'En qué casos devuelves el dinero, en qué plazo y cómo se solicita.',
                'Se devuelve el importe completo si se pide por correo en los primeros 14 días.',
                True,
                largo=True,
            ),
            Dato(
                '7.12', 'Edad mínima para registrarse',
                'La edad a partir de la cual una persona puede crear su cuenta.',
                '18 años.',
                True,
            ),
            Dato(
                '7.13', 'Tiempo que se conservan los datos de los alumnos',
                'Cuánto tiempo guardas los datos de un alumno después de que termine su acceso.',
                '5 años desde el fin del acceso.',
                True,
            ),
            Dato(
                '7.14', 'Tiempo que se conservan los mensajes de contacto',
                'Cuánto tiempo guardas los mensajes que llegan por el formulario de la web.',
                '1 año desde que se responden.',
                True,
            ),
            Dato(
                '7.15', 'Ley y tribunales aplicables',
                'Solo si tu abogado ya los tiene definidos.',
                'Ley española y tribunales de Madrid.',
                False,
            ),
        ),
    ),
)


# Carpeta compartida donde el cliente deja todo: (carpeta, qué va dentro).
CARPETA_RAIZ = 'Suma Claridad — Contenido'
CARPETAS = (
    ('00-documento', ('plantilla-de-contenido.docx, rellenada',)),
    ('01-curso', ('curso.jpg',)),
    ('02-modulos/modulo-01', (
        'modulo-01-video.mp4', 'modulo-01-pdf-01.pdf', 'modulo-01-pdf-02.pdf',
    )),
    ('03-inicio', ('inicio-portada.jpg', 'inicio-para-quien-es.jpg', 'inicio-cierre.jpg')),
    ('04-certificado', ('certificado-firma.png', 'certificado-logo.png')),
)


# Campos de texto que se editan desde el admin y que no se piden, con su motivo.
EXCLUIDOS = {
    'contact.DatosContacto.correo_destino': 'Ya lo tenemos.',
    'pages.LegalSection.titulo_es': 'Los borradores legales los redactamos nosotros (SPEC 16b).',
    'pages.LegalSection.cuerpo_es': 'Los borradores legales los redactamos nosotros (SPEC 16b).',
}
