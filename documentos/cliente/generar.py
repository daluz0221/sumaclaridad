"""
Crea los documentos para pedir el contenido al cliente (SPEC 16).

    python documentos/cliente/generar.py            modelo, sin datos personales
    python documentos/cliente/generar.py --enlace-drive "https://…"

Con el enlace, los documentos quedan en envio/, que git ignora. Se pueden añadir
--fecha-limite 2027-01-15, --contacto-nombre "…" y --contacto-correo "…".
"""
import argparse
import io
import os
import sys
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Flowable,
    Frame,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent.parent
if str(RAIZ) not in sys.path:  # al ejecutarlo como script solo está su propia carpeta
    sys.path.insert(0, str(RAIZ))

from documentos.cliente.contenido import (  # noqa: E402
    CARPETA_RAIZ,
    CARPETAS,
    SECCIONES,
    limite_de,
)

NOMBRE_PDF = 'solicitud-de-contenido.pdf'
NOMBRE_WORD = 'plantilla-de-contenido.docx'
TITULO = 'Solicitud de contenido'

MESES = (
    'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
    'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
)


# --- Parámetros ---------------------------------------------------------------

@dataclass(frozen=True)
class Envio:
    """Datos del envío. Sin ellos, el documento es el modelo del repositorio."""

    fecha_limite: date | None = None
    contacto_nombre: str = ''
    contacto_correo: str = ''
    enlace_drive: str = ''

    @property
    def es_modelo(self):
        return not self.enlace_drive

    @property
    def carpeta(self):
        return AQUI if self.es_modelo else AQUI / 'envio'

    @property
    def fecha_texto(self):
        fecha = self.fecha_limite
        return f'{fecha.day} de {MESES[fecha.month - 1]} de {fecha.year}'

    @property
    def rotulos(self):
        """(rótulo, texto) de lo que se indicó. El enlace va aparte."""
        contacto = ' · '.join(filter(None, (self.contacto_nombre, self.contacto_correo)))
        rotulos = [('Fecha límite', self.fecha_texto)] if self.fecha_limite else []
        return rotulos + ([('Contacto', contacto)] if contacto else [])


def leer_parametros(argv=None):
    """Sin parámetros, el modelo. Con alguno, el enlace es obligatorio."""
    parser = argparse.ArgumentParser(
        description='Crea los documentos para pedir el contenido al cliente.',
        allow_abbrev=False,
    )
    parser.add_argument('--fecha-limite', help='AAAA-MM-DD')
    parser.add_argument('--contacto-nombre')
    parser.add_argument('--contacto-correo')
    parser.add_argument('--enlace-drive')
    args = parser.parse_args(argv)

    if all(valor is None for valor in vars(args).values()):
        return Envio()

    valores = {nombre: (valor or '').strip() for nombre, valor in vars(args).items()}
    if not valores['enlace_drive']:
        parser.error('falta --enlace-drive: los demás parámetros solo se usan con él')

    texto_fecha = valores.pop('fecha_limite')
    if not texto_fecha:
        return Envio(**valores)
    try:
        fecha = datetime.strptime(texto_fecha, '%Y-%m-%d').date()
    except ValueError:
        parser.error('--fecha-limite debe ser una fecha con el formato AAAA-MM-DD')
    if fecha < date.today():
        parser.error('--fecha-limite no puede ser una fecha pasada')
    return Envio(fecha_limite=fecha, **valores)


# --- PDF ----------------------------------------------------------------------

MUSGO = HexColor('#2C3328')
LIMA = HexColor('#97D45C')
PAPEL = HexColor('#F7F4EE')
TINTA = HexColor('#1A1A1A')
GRIS = HexColor('#5C6157')
LINEA = HexColor('#D9D5CB')

MARGEN = 20 * mm
ANCHO = A4[0] - 2 * MARGEN


def _estilo(nombre, tamano, interlinea, **extra):
    opciones = {'fontName': 'Helvetica', 'textColor': TINTA, **extra}
    return ParagraphStyle(nombre, fontSize=tamano, leading=interlinea, **opciones)


CUERPO = _estilo('cuerpo', 10, 14.5)
CUERPO_CLARO = _estilo('cuerpo_claro', 11.5, 17, textColor=white)
PORTADA_MARCA = _estilo('portada_marca', 11, 14, textColor=LIMA, fontName='Helvetica-Bold')
PORTADA_TITULO = _estilo('portada_titulo', 34, 39, textColor=white, fontName='Helvetica-Bold')
TITULO_SECCION = _estilo(
    'titulo_seccion', 20, 25, fontName='Helvetica-Bold', textColor=MUSGO, spaceAfter=6,
)
TITULO_BLOQUE = _estilo(
    'titulo_bloque', 13, 17, fontName='Helvetica-Bold', textColor=MUSGO,
    spaceBefore=12, spaceAfter=5, keepWithNext=1,
)
AVISO_FICHA = _estilo(
    'aviso_ficha', 9.5, 13, fontName='Helvetica-Bold', textColor=MUSGO, backColor=PAPEL,
    borderPadding=(5, 7, 5, 7), leftIndent=7, rightIndent=7,
    spaceBefore=6, spaceAfter=11, keepWithNext=1,
)
NOMBRE_DATO = _estilo('nombre_dato', 11, 14.5, fontName='Helvetica-Bold')
DETALLE = _estilo('detalle', 9, 12.5, textColor=GRIS, spaceBefore=2)
ETIQUETA = _estilo('etiqueta', 8, 10, alignment=TA_CENTER, fontName='Helvetica-Bold')
ETIQUETA_OPCIONAL = _estilo('etiqueta_opcional', 8, 10, alignment=TA_CENTER, textColor=GRIS)
RESUMEN = _estilo('resumen', 8.5, 10.5)
RESUMEN_SECCION = _estilo(
    'resumen_seccion', 9.5, 12, fontName='Helvetica-Bold', textColor=MUSGO,
)


class Casilla(Flowable):
    """Cuadro vacío para marcar a mano."""

    def __init__(self, lado=11):
        super().__init__()
        self.width = self.height = lado

    def draw(self):
        self.canv.setStrokeColor(MUSGO)
        self.canv.setLineWidth(1)
        self.canv.roundRect(0, 0, self.width, self.height, 2, stroke=1, fill=0)


def _parrafo(texto, estilo=CUERPO):
    return Paragraph(escape(texto), estilo)


def _detalle(etiqueta, texto):
    return Paragraph(f'<b>{etiqueta}:</b> {escape(texto)}', DETALLE)


def _tabla(filas, anchos, *estilos):
    tabla = Table(filas, colWidths=anchos)
    tabla.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        *estilos,
    ]))
    return tabla


def _datos_del_envio(envio):
    """Recuadro de la portada con el enlace y, si se indican, la fecha y el contacto."""
    if envio.es_modelo:
        return []
    destino = escape(envio.enlace_drive, {'"': '&quot;'})
    enlace = f'<link href="{destino}"><u>{escape(envio.enlace_drive)}</u></link>'
    datos = [
        *((rotulo, escape(texto)) for rotulo, texto in envio.rotulos),
        ('Carpeta compartida', enlace),
    ]
    filas = [
        [Paragraph(f'<b>{nombre}</b>', CUERPO), Paragraph(valor, CUERPO)]
        for nombre, valor in datos
    ]
    return [
        Spacer(1, 10 * mm),
        _tabla(
            filas, [44 * mm, ANCHO - 44 * mm],
            ('BACKGROUND', (0, 0), (-1, -1), PAPEL),
            ('LEFTPADDING', (0, 0), (-1, -1), 12),
            ('RIGHTPADDING', (0, 0), (-1, -1), 12),
            ('TOPPADDING', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 9),
            ('LINEBELOW', (0, 0), (-1, -2), 0.5, LINEA),
        ),
    ]


def _portada(envio):
    pasos = [
        'Lee este PDF. Explica qué necesitamos, con un ejemplo de cada dato.',
        f'Rellena el Word «{NOMBRE_WORD}». Tiene los mismos datos, con los '
        'mismos números.',
        f'{"Envíanos" if envio.es_modelo else "Sube a la carpeta compartida"} el Word, las '
        'fotos, los vídeos y los demás archivos, ordenados como se explica en la página '
        'siguiente.',
    ]
    return [
        Spacer(1, 22 * mm),
        _parrafo('SUMA CLARIDAD', PORTADA_MARCA),
        Spacer(1, 5 * mm),
        _parrafo('Lo que necesitamos de ti para publicar el curso', PORTADA_TITULO),
        Spacer(1, 7 * mm),
        _parrafo(
            'Esta es la lista completa de textos, fotos, vídeos y datos que faltan para '
            'abrir la web. Con un solo envío tendremos todo.',
            CUERPO_CLARO,
        ),
        Spacer(1, 9 * mm),
        *(
            _tabla(
                [[_parrafo(str(n), PORTADA_MARCA), _parrafo(paso, CUERPO_CLARO)]],
                [9 * mm, ANCHO - 9 * mm],
            )
            for n, paso in enumerate(pasos, start=1)
        ),
        *_datos_del_envio(envio),
    ]


def _instrucciones():
    puntos = [
        'Cada dato tiene un número. Es el mismo en este PDF y en el Word.',
        '«Obligatorio» quiere decir que no podemos publicar sin ese dato. «Opcional», que '
        'puedes dejarlo vacío.',
        'El límite de caracteres cuenta también los espacios.',
        'Los ejemplos son inventados: solo muestran el tipo de respuesta que esperamos.',
        'Marca la casilla de cada dato cuando lo tengas listo. La última página reúne los '
        'obligatorios.',
        'No hace falta terminarlo todo de una vez. Empieza por la sección 1, que es la que '
        'más nos frena.',
    ]
    carpetas = [
        [_parrafo(carpeta, NOMBRE_DATO), [_parrafo(archivo) for archivo in archivos]]
        for carpeta, archivos in CARPETAS
    ]
    return [
        _parrafo('Cómo usar este documento', TITULO_SECCION),
        *(
            _tabla([[_parrafo('·', NOMBRE_DATO), _parrafo(punto)]], [5 * mm, ANCHO - 5 * mm])
            for punto in puntos
        ),
        _parrafo('Dónde va cada archivo', TITULO_BLOQUE),
        _parrafo(
            f'Ordena los archivos en una carpeta llamada «{CARPETA_RAIZ}», con estas carpetas '
            'dentro:'
        ),
        Spacer(1, 3 * mm),
        _tabla(
            carpetas, [58 * mm, ANCHO - 58 * mm],
            ('TOPPADDING', (0, 0), (-1, -1), 7),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
            ('LINEBELOW', (0, 0), (-1, -1), 0.5, LINEA),
        ),
        Spacer(1, 4 * mm),
        _parrafo(
            'Usa esos nombres, sin tildes ni espacios. Crea una carpeta por módulo y cambia el '
            'número: modulo-02, modulo-03. El título de cada vídeo y de cada PDF se escribe en '
            'el Word. Las fotos también pueden ser PNG.'
        ),
        Spacer(1, 3 * mm),
        _parrafo(
            'Comparte la carpeta solo con quien tenga que usarla: contiene datos personales y '
            'el contenido de pago del curso.'
        ),
    ]


def _dato(dato):
    contenido = [
        _parrafo(f'{dato.numero}  {dato.nombre}', NOMBRE_DATO),
        _parrafo(dato.explicacion),
        _detalle('Ejemplo', dato.ejemplo),
    ]
    limite = limite_de(dato)
    if limite:
        contenido.append(_detalle('Límite', limite))
    if dato.obligatorio:
        etiqueta, fondo = _parrafo('Obligatorio', ETIQUETA), LIMA
    else:
        etiqueta, fondo = _parrafo('Opcional', ETIQUETA_OPCIONAL), PAPEL
    marca = _tabla(
        [[etiqueta]], [23 * mm],
        ('BACKGROUND', (0, 0), (-1, -1), fondo),
        ('ROUNDEDCORNERS', [6, 6, 6, 6]),
        ('TOPPADDING', (0, 0), (-1, -1), 2),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    )
    return _tabla(
        [[Casilla(), contenido, marca]], [8 * mm, ANCHO - 36 * mm, 28 * mm],
        ('ALIGN', (2, 0), (2, 0), 'RIGHT'),
        ('TOPPADDING', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LINEBELOW', (0, 0), (-1, -1), 0.5, LINEA),
        ('NOSPLIT', (0, 0), (-1, -1)),
    )


def _seccion(seccion):
    partes = [
        _parrafo(f'{seccion.numero}. {seccion.titulo}', TITULO_SECCION),
        _parrafo(seccion.introduccion),
        Spacer(1, 3 * mm),
    ]
    if seccion.repetible:
        partes.append(_parrafo('En el Word, copia esta ficha por cada módulo.', AVISO_FICHA))
    bloque = ''
    for dato in seccion.datos:
        if dato.bloque != bloque:
            bloque = dato.bloque
            partes.append(_parrafo(bloque, TITULO_BLOQUE))
            if dato.copiar_por:
                partes.append(_parrafo(
                    f'En el Word, copia esta ficha por cada {dato.copiar_por}.', AVISO_FICHA,
                ))
        partes.append(_dato(dato))
    return partes


def _resumen():
    """Una página, en dos columnas, con los datos obligatorios."""
    lineas = []
    for seccion in SECCIONES:
        obligatorios = [dato for dato in seccion.datos if dato.obligatorio]
        if not obligatorios:
            continue
        lineas.append(('', _parrafo(f'{seccion.numero}. {seccion.titulo}', RESUMEN_SECCION)))
        for dato in obligatorios:
            bloque = dato.bloque.split(':')[0]
            nombre = f'{bloque}: {dato.nombre[0].lower()}{dato.nombre[1:]}' if bloque else dato.nombre
            lineas.append((Casilla(7), _parrafo(f'{dato.numero}  {nombre}', RESUMEN)))
    mitad = (len(lineas) + 1) // 2
    ancho = (ANCHO - 8 * mm) / 2
    columnas = [
        _tabla(
            [list(linea) for linea in columna], [5 * mm, ancho - 5 * mm],
            ('TOPPADDING', (0, 0), (-1, -1), 2.5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
        )
        for columna in (lineas[:mitad], lineas[mitad:])
    ]
    return [
        _parrafo('Resumen: datos obligatorios', TITULO_SECCION),
        _parrafo(
            'Antes de enviarlo, comprueba que no falta ninguno. Los de la sección 3 se repiten '
            'en cada módulo.'
        ),
        Spacer(1, 4 * mm),
        _tabla([[columnas[0], '', columnas[1]]], [ancho, 8 * mm, ancho]),
    ]


def _fondo_portada(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(MUSGO)
    canvas.rect(0, 0, *A4, stroke=0, fill=1)
    canvas.setFillColor(LIMA)
    canvas.rect(0, A4[1] - 5 * mm, A4[0], 5 * mm, stroke=0, fill=1)
    canvas.restoreState()
    _numero_de_pagina(canvas, white)


def _pie(canvas, doc):
    _numero_de_pagina(canvas, GRIS)


def _numero_de_pagina(canvas, color):
    canvas.saveState()
    canvas.setFillColor(color)
    canvas.setFont('Helvetica', 8.5)
    canvas.drawString(MARGEN, 11 * mm, f'Suma Claridad · {TITULO}')
    canvas.drawRightString(A4[0] - MARGEN, 11 * mm, f'Página {canvas.getPageNumber()}')
    canvas.restoreState()


def crear_pdf(destino, envio):
    """`destino`: ruta o archivo abierto para escribir."""
    doc = BaseDocTemplate(
        str(destino) if isinstance(destino, Path) else destino,
        pagesize=A4,
        title=f'{TITULO} · Suma Claridad',
        author='Suma Claridad',
        lang='es',
        invariant=1,  # sin fecha dentro: si nada cambia, git tampoco ve cambios
    )
    marco = {
        'x1': MARGEN, 'y1': 20 * mm, 'width': ANCHO, 'height': A4[1] - 38 * mm,
        'leftPadding': 0, 'rightPadding': 0, 'topPadding': 0, 'bottomPadding': 0,
    }
    doc.addPageTemplates([
        PageTemplate('portada', [Frame(**marco)], onPage=_fondo_portada),
        PageTemplate('interior', [Frame(**marco)], onPage=_pie),
    ])
    historia = [*_portada(envio), NextPageTemplate('interior'), PageBreak(), *_instrucciones()]
    historia.append(PageBreak())
    for seccion in SECCIONES:
        # Seguidas, salvo que quede poco sitio para el título y los primeros datos.
        historia += [CondPageBreak(90 * mm), *_seccion(seccion), Spacer(1, 10 * mm)]
    historia += [PageBreak(), *_resumen()]
    doc.build(historia)


# --- Word ---------------------------------------------------------------------
# python-docx se importa dentro de las funciones: la web y los tests no lo necesitan.

INSTALAR_DOCX = 'pip install -r documentos/cliente/requirements.txt'
FUENTE_WORD = 'Arial'


def _propiedad(padre, etiqueta, **atributos):
    """Añade un elemento de Word que python-docx no ofrece (fondos, idioma…)."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    elemento = OxmlElement(etiqueta)
    for nombre, valor in atributos.items():
        elemento.set(qn(f'w:{nombre}'), valor)
    padre.append(elemento)
    return elemento


def _fijar_fuente(fuentes):
    """Quita la fuente del tema, que en algunos programas manda sobre la elegida."""
    from docx.oxml.ns import qn

    for atributo in ('asciiTheme', 'hAnsiTheme', 'eastAsiaTheme', 'cstheme'):
        fuentes.attrib.pop(qn(f'w:{atributo}'), None)
    for atributo in ('ascii', 'hAnsi', 'cs'):
        fuentes.set(qn(f'w:{atributo}'), FUENTE_WORD)


def _preparar_estilos(documento):
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    musgo = RGBColor(0x2C, 0x33, 0x28)
    tamanos = {'Normal': 10.5, 'Title': 26, 'Heading 1': 18, 'Heading 2': 13}
    for nombre, tamano in tamanos.items():
        estilo = documento.styles[nombre]
        estilo.font.size = Pt(tamano)
        estilo.font.name = FUENTE_WORD
        _fijar_fuente(estilo.element.rPr.rFonts)
        if nombre != 'Normal':
            estilo.font.bold = True
            estilo.font.color.rgb = musgo
    por_defecto = documento.styles.element.find(qn('w:docDefaults'))
    _fijar_fuente(next(por_defecto.iter(qn('w:rFonts'))))
    linea = next(documento.styles['Title'].element.iter(qn('w:bottom')))  # azul en la plantilla
    linea.attrib.pop(qn('w:themeColor'), None)
    linea.set(qn('w:color'), '97D45C')
    documento.styles['Normal'].paragraph_format.space_after = Pt(6)
    documento.styles['Heading 1'].paragraph_format.page_break_before = True
    documento.styles['Heading 1'].paragraph_format.space_after = Pt(6)
    documento.styles['Heading 2'].paragraph_format.space_before = Pt(14)
    documento.styles['Heading 2'].paragraph_format.space_after = Pt(6)
    # La plantilla de python-docx viene en inglés: el corrector marcaría todo el texto.
    for idioma in documento.styles.element.iter(qn('w:lang')):
        idioma.set(qn('w:val'), 'es-ES')


def _aviso_word(documento, texto):
    parrafo = documento.add_paragraph()
    parrafo.add_run(texto).bold = True
    parrafo.paragraph_format.keep_with_next = True


def _dato_word(documento, dato):
    """Tabla de dos filas: qué se pide y, debajo, el hueco para responder."""
    from docx.enum.table import WD_ROW_HEIGHT_RULE
    from docx.shared import Mm, Pt, RGBColor

    tabla = documento.add_table(rows=2, cols=1, style='Table Grid')
    cabecera, hueco = tabla.rows
    _propiedad(cabecera._tr.get_or_add_trPr(), 'w:cantSplit')
    celda = cabecera.cells[0]
    _propiedad(celda._tc.get_or_add_tcPr(), 'w:shd', val='clear', color='auto', fill='F7F4EE')

    titulo = celda.paragraphs[0]
    titulo.add_run(f'{dato.numero}  {dato.nombre}').bold = True
    estado = titulo.add_run(f'   {"Obligatorio" if dato.obligatorio else "Opcional"}')
    estado.font.size = Pt(9)
    lineas = [titulo]
    limite = limite_de(dato)
    if limite:
        linea = celda.add_paragraph()
        texto = linea.add_run(f'Límite: {limite}')
        texto.font.size = Pt(9)
        texto.font.color.rgb = RGBColor(0x5C, 0x61, 0x57)
        lineas.append(linea)
    titulo.paragraph_format.space_before = Pt(3)
    for linea in lineas:
        linea.paragraph_format.space_after = Pt(3)
        linea.paragraph_format.keep_with_next = True  # no separar la pregunta de su hueco

    hueco.height = Mm(38 if dato.largo else 11)
    hueco.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
    separador = documento.add_paragraph()
    separador.paragraph_format.space_after = Pt(0)


def _seccion_word(documento, seccion):
    documento.add_heading(f'{seccion.numero}. {seccion.titulo}', level=1)
    documento.add_paragraph(seccion.introduccion)
    if seccion.repetible:
        _aviso_word(documento, 'Copia esta ficha por cada módulo.')
        documento.add_heading('Módulo número: ____', level=2)
    bloque = ''
    for dato in seccion.datos:
        if dato.bloque != bloque:
            bloque = dato.bloque
            documento.add_heading(bloque, level=2)
            if dato.copiar_por:
                _aviso_word(documento, f'Copia esta ficha por cada {dato.copiar_por}.')
        _dato_word(documento, dato)


def _guardar_word(documento, destino):
    """Guarda sin la hora dentro: si nada cambia, git tampoco ve cambios."""
    memoria = io.BytesIO()
    documento.save(memoria)
    with zipfile.ZipFile(memoria) as origen, \
            zipfile.ZipFile(destino, 'w', zipfile.ZIP_DEFLATED) as copia:
        for nombre in origen.namelist():
            info = zipfile.ZipInfo(nombre, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            copia.writestr(info, origen.read(nombre))


def crear_word(destino, envio):
    """`destino`: ruta o archivo abierto para escribir. Necesita python-docx."""
    from docx import Document
    from docx.shared import Mm

    documento = Document()
    pagina = documento.sections[0]
    pagina.page_width, pagina.page_height = Mm(210), Mm(297)
    pagina.left_margin = pagina.right_margin = Mm(20)
    pagina.top_margin = pagina.bottom_margin = Mm(18)
    _preparar_estilos(documento)
    propiedades = documento.core_properties
    propiedades.title = 'Plantilla de contenido · Suma Claridad'
    propiedades.author = 'Suma Claridad'
    propiedades.comments = ''
    propiedades.language = 'es'

    documento.add_heading('Plantilla de contenido', level=0)
    documento.add_paragraph(
        f'Aquí escribes tus respuestas. El PDF «{NOMBRE_PDF}» explica cada dato, con un ejemplo. '
        'Los números son los mismos en los dos documentos.'
    )
    for paso in (
        'Escribe en el recuadro vacío que hay debajo de cada dato. Crece solo si necesitas '
        'más espacio.',
        'El límite de caracteres cuenta también los espacios.',
        'En las fotos, los vídeos y los demás archivos, escribe solo el nombre del archivo.',
        'Si pone «Copia esta ficha», selecciona sus recuadros, cópialos y pégalos debajo, '
        'tantas veces como haga falta.',
    ):
        documento.add_paragraph(paso, style='List Bullet')
    if not envio.es_modelo:
        for nombre, valor in (*envio.rotulos, ('Carpeta compartida', envio.enlace_drive)):
            parrafo = documento.add_paragraph()
            parrafo.add_run(f'{nombre}: ').bold = True
            parrafo.add_run(valor)
    for seccion in SECCIONES:
        _seccion_word(documento, seccion)
    _guardar_word(documento, destino)


# --- Script -------------------------------------------------------------------

def main(argv=None):
    envio = leer_parametros(argv)
    try:
        import docx  # noqa: F401
    except ImportError:
        sys.exit(f'Falta python-docx. Instálalo con:\n  {INSTALAR_DOCX}')

    # Solo para leer los límites de los modelos: no se consulta la base de datos.
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
    import django
    django.setup()

    envio.carpeta.mkdir(exist_ok=True)
    for nombre, crear in ((NOMBRE_PDF, crear_pdf), (NOMBRE_WORD, crear_word)):
        ruta = envio.carpeta / nombre
        crear(ruta, envio)
        # Solo la ruta: ni el enlace ni el correo salen por pantalla.
        print(f'Creado: {ruta.relative_to(RAIZ)}')


if __name__ == '__main__':
    main()
