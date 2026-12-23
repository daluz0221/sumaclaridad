import io
import re
import zipfile
from contextlib import redirect_stderr
from datetime import date, timedelta
from importlib.util import find_spec
from unittest import mock, skipUnless
from xml.etree import ElementTree

from django.contrib import admin
from django.db import models
from django.test import SimpleTestCase
from pypdf import PdfReader

from apps.contact.models import DatosContacto

from .contenido import EXCLUIDOS, SECCIONES, campo_del_modelo, limite_de
from .generar import AQUI, INSTALAR_DOCX, Envio, crear_pdf, crear_word, leer_parametros, main

# SPEC 16, 3.7: el cliente no tiene por qué conocerlos.
TERMINOS_PROHIBIDOS = ('slug', 'seed', 'S3', 'admin', 'Bunny', 'backend')

DATOS = [dato for seccion in SECCIONES for dato in seccion.datos]


def ruta(modelo, campo):
    return f'{modelo._meta.app_label}.{modelo.__name__}.{campo.name}'


def es_texto(campo):
    """Texto que escribe una persona. Los archivos y las relaciones no lo son."""
    return isinstance(campo, (models.CharField, models.TextField))


def campos_editables():
    """Los textos *_es de los modelos del admin y todos los datos de contacto."""
    rutas = {
        ruta(modelo, campo)
        for modelo in admin.site._registry
        for campo in modelo._meta.concrete_fields
        if es_texto(campo) and campo.name.endswith('_es')
    }
    rutas |= {
        ruta(DatosContacto, campo)
        for campo in DatosContacto._meta.concrete_fields
        if not campo.primary_key
    }
    return rutas


class InventarioTests(SimpleTestCase):
    def test_cada_campo_existe_en_su_modelo(self):
        for dato in DATOS:
            if dato.campo:
                with self.subTest(dato=dato.numero):
                    campo_del_modelo(dato.campo)
        for campo in EXCLUIDOS:
            with self.subTest(excluido=campo):
                campo_del_modelo(campo)

    def test_los_numeros_siguen_el_orden_de_las_secciones(self):
        self.assertEqual(
            [seccion.numero for seccion in SECCIONES],
            list(range(1, len(SECCIONES) + 1)),
        )
        for seccion in SECCIONES:
            with self.subTest(seccion=seccion.numero):
                self.assertEqual(
                    [dato.numero for dato in seccion.datos],
                    [f'{seccion.numero}.{n}' for n in range(1, len(seccion.datos) + 1)],
                )

    def test_cada_dato_tiene_explicacion_y_ejemplo(self):
        for dato in DATOS:
            with self.subTest(dato=dato.numero):
                self.assertTrue(dato.nombre.strip())
                self.assertTrue(dato.explicacion.strip())
                self.assertTrue(dato.ejemplo.strip())

    def test_los_textos_del_admin_se_piden_o_estan_excluidos(self):
        pedidos = {dato.campo for dato in DATOS if dato.campo}
        self.assertEqual(campos_editables() - pedidos - set(EXCLUIDOS), set())
        self.assertEqual(pedidos & set(EXCLUIDOS), set())
        for campo, motivo in EXCLUIDOS.items():
            with self.subTest(excluido=campo):
                self.assertTrue(motivo.strip())

    def test_los_bloques_y_las_fichas_van_seguidos(self):
        """Un bloque partido repetiría su subtítulo en los documentos."""
        for seccion in SECCIONES:
            bloques = [dato.bloque for dato in seccion.datos]
            cambios = [b for i, b in enumerate(bloques) if i == 0 or b != bloques[i - 1]]
            with self.subTest(seccion=seccion.numero):
                self.assertEqual(len(cambios), len(set(cambios)))
            for bloque in set(bloques):
                fichas = {d.copiar_por for d in seccion.datos if d.bloque == bloque}
                with self.subTest(seccion=seccion.numero, bloque=bloque):
                    self.assertEqual(len(fichas), 1)

    def test_no_se_muestran_los_textos_actuales(self):
        for dato in DATOS:
            if dato.campo:
                with self.subTest(dato=dato.numero):
                    self.assertNotEqual(dato.ejemplo, campo_del_modelo(dato.campo).default)

    def test_ningun_texto_usa_terminos_tecnicos(self):
        patron = re.compile(rf'\b({"|".join(TERMINOS_PROHIBIDOS)})\b', re.IGNORECASE)
        textos = []
        for seccion in SECCIONES:
            textos += [seccion.titulo, seccion.introduccion]
            for dato in seccion.datos:
                textos += [
                    dato.nombre, dato.explicacion, dato.ejemplo,
                    dato.bloque, dato.copiar_por, limite_de(dato),
                ]
        for texto in textos:
            with self.subTest(texto=texto):
                self.assertIsNone(patron.search(texto))


class LimiteTests(SimpleTestCase):
    def dato(self, numero):
        return next(dato for dato in DATOS if dato.numero == numero)

    def test_el_limite_de_los_textos_sale_del_modelo(self):
        for dato in DATOS:
            if not dato.campo or not dato.campo.endswith('_es'):
                continue
            with self.subTest(dato=dato.numero):
                self.assertEqual(dato.limite, '', 'El límite de un texto no se escribe a mano.')
                maximo = campo_del_modelo(dato.campo).max_length
                esperado = f'Máximo {maximo} caracteres' if maximo else ''
                self.assertEqual(limite_de(dato), esperado)

    def test_los_archivos_muestran_su_limite_y_no_el_de_la_ruta_guardada(self):
        for numero in ('2.3', '3.5', '3.9', '4.4'):
            with self.subTest(dato=numero):
                dato = self.dato(numero)
                self.assertTrue(dato.limite)
                self.assertEqual(limite_de(dato), dato.limite)

    def test_un_dato_sin_campo_ni_limite_no_muestra_limite(self):
        self.assertEqual(limite_de(self.dato('1.1')), '')


class ParametrosTests(SimpleTestCase):
    def parametros(self, **cambios):
        valores = {
            'fecha-limite': (date.today() + timedelta(days=30)).isoformat(),
            'contacto-nombre': 'Ana Pérez',
            'contacto-correo': 'ana@ejemplo.com',
            'enlace-drive': 'https://ejemplo.com/carpeta',
            **cambios,
        }
        return [f'--{nombre}={valor}' for nombre, valor in valores.items() if valor is not None]

    def error(self, argv):
        salida = io.StringIO()
        with redirect_stderr(salida), self.assertRaises(SystemExit) as contexto:
            leer_parametros(argv)
        self.assertNotEqual(contexto.exception.code, 0)
        return salida.getvalue()

    def test_sin_parametros_es_el_modelo(self):
        envio = leer_parametros([])
        self.assertTrue(envio.es_modelo)
        self.assertEqual(envio.carpeta, AQUI)

    def test_con_el_enlace_va_a_la_carpeta_de_envio(self):
        for argv in (['--enlace-drive=https://ejemplo.com/carpeta'], self.parametros()):
            with self.subTest(argv=argv):
                envio = leer_parametros(argv)
                self.assertFalse(envio.es_modelo)
                self.assertEqual(envio.carpeta, AQUI / 'envio')

    def test_sin_el_enlace_da_error(self):
        for enlace in (None, ' '):
            with self.subTest(enlace=enlace):
                error = self.error(self.parametros(**{'enlace-drive': enlace}))
                self.assertIn('falta --enlace-drive', error)

    def test_fecha_mal_escrita_o_pasada(self):
        ayer = (date.today() - timedelta(days=1)).isoformat()
        for fecha in ('15/01/2027', '2027-02-30', ayer):
            with self.subTest(fecha=fecha):
                self.assertIn('--fecha-limite', self.error(self.parametros(**{'fecha-limite': fecha})))

    def test_hoy_es_una_fecha_valida(self):
        hoy = date.today()
        envio = leer_parametros(self.parametros(**{'fecha-limite': hoy.isoformat()}))
        self.assertEqual(envio.fecha_limite, hoy)


class PdfTests(SimpleTestCase):
    def paginas(self, envio):
        archivo = io.BytesIO()
        crear_pdf(archivo, envio)
        return [pagina.extract_text() for pagina in PdfReader(archivo).pages]

    def test_el_modelo_tiene_todos_los_datos_y_nada_personal(self):
        paginas = self.paginas(Envio())
        for rotulo in ('Fecha límite', 'Contacto', 'Carpeta compartida'):
            with self.subTest(rotulo=rotulo):
                self.assertNotIn(rotulo, paginas[0])
        texto = '\n'.join(paginas[2:-1])
        for dato in DATOS:
            with self.subTest(dato=dato.numero):
                self.assertRegex(texto, rf'(?m)^{re.escape(dato.numero)}\s')

    def test_la_primera_pagina_lleva_los_datos_del_envio(self):
        portada = self.paginas(Envio(
            fecha_limite=date(2027, 1, 15),
            contacto_nombre='Ana & Pérez',
            contacto_correo='ana@ejemplo.com',
            enlace_drive='https://ejemplo.com/carpeta?a=1&b=2',
        ))[0]
        for texto in (
            '15 de enero de 2027', 'Ana & Pérez', 'ana@ejemplo.com',
            'https://ejemplo.com/carpeta?a=1&b=2',
        ):
            with self.subTest(texto=texto):
                self.assertIn(texto, portada)

    def test_solo_con_el_enlace_no_salen_la_fecha_ni_el_contacto(self):
        portada = self.paginas(Envio(enlace_drive='https://ejemplo.com/carpeta'))[0]
        self.assertIn('https://ejemplo.com/carpeta', portada)
        self.assertIn('Sube a la carpeta compartida', portada)
        self.assertNotIn('Fecha límite', portada)
        self.assertNotIn('Contacto', portada)

    def test_el_resumen_cabe_en_la_ultima_pagina(self):
        ultima = self.paginas(Envio())[-1]
        self.assertIn('Resumen', ultima)
        for dato in DATOS:
            with self.subTest(dato=dato.numero):
                patron = rf'(?m)^{re.escape(dato.numero)}\s'
                (self.assertRegex if dato.obligatorio else self.assertNotRegex)(ultima, patron)

    def test_la_letra_del_pdf_tiene_todos_los_caracteres(self):
        """Helvetica solo cubre cp1252: lo demás saldría como un cuadro negro."""
        for dato in DATOS:
            with self.subTest(dato=dato.numero):
                ' '.join(
                    [dato.nombre, dato.explicacion, dato.ejemplo, dato.bloque, limite_de(dato)]
                ).encode('cp1252')


class SinPythonDocxTests(SimpleTestCase):
    def test_dice_como_instalarlo_y_no_crea_nada(self):
        with (
            mock.patch.dict('sys.modules', {'docx': None}),
            mock.patch('documentos.cliente.generar.crear_pdf') as pdf,
            self.assertRaises(SystemExit) as contexto,
        ):
            main([])
        self.assertIn(INSTALAR_DOCX, str(contexto.exception.code))
        pdf.assert_not_called()


@skipUnless(find_spec('docx'), 'python-docx no está instalado: la web no lo necesita.')
class WordTests(SimpleTestCase):
    W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'

    def cuerpo(self, envio):
        archivo = io.BytesIO()
        crear_word(archivo, envio)
        with zipfile.ZipFile(archivo) as word:
            return ElementTree.fromstring(word.read('word/document.xml'))

    def texto(self, elemento):
        return ''.join(t.text or '' for t in elemento.iter(f'{self.W}t'))

    def test_una_tabla_por_dato_con_un_hueco_vacio(self):
        tablas = list(self.cuerpo(Envio()).iter(f'{self.W}tbl'))
        self.assertEqual(len(tablas), len(DATOS))
        for dato, tabla in zip(DATOS, tablas):
            with self.subTest(dato=dato.numero):
                cabecera, hueco = tabla.iter(f'{self.W}tr')
                self.assertTrue(
                    self.texto(cabecera).startswith(f'{dato.numero}  {dato.nombre}')
                )
                self.assertIn(limite_de(dato), self.texto(cabecera))
                self.assertEqual(self.texto(hueco), '')

    def test_las_fichas_dicen_que_se_copian(self):
        texto = self.texto(self.cuerpo(Envio()))
        self.assertEqual(texto.count('Copia esta ficha por cada módulo.'), 1)
        self.assertEqual(texto.count('Copia esta ficha por cada pregunta.'), 1)

    def test_los_datos_del_envio_solo_salen_con_parametros(self):
        self.assertNotIn('Fecha límite', self.texto(self.cuerpo(Envio())))
        texto = self.texto(self.cuerpo(Envio(
            fecha_limite=date(2027, 1, 15),
            contacto_nombre='Ana Pérez',
            contacto_correo='ana@ejemplo.com',
            enlace_drive='https://ejemplo.com/carpeta',
        )))
        for dato in ('15 de enero de 2027', 'Ana Pérez · ana@ejemplo.com', 'https://ejemplo.com/carpeta'):
            with self.subTest(dato=dato):
                self.assertIn(dato, texto)


class GuiaDeCargaTests(SimpleTestCase):
    def test_dice_donde_va_cada_dato(self):
        guia = (AQUI / 'guia-de-carga.md').read_text(encoding='utf-8')
        filas = re.findall(r'(?m)^\| (\d+\.\d+) \| ([^|]+) \| [^|]+ \| [^|]+ \|$', guia)
        self.assertEqual(filas, [(dato.numero, dato.nombre) for dato in DATOS])
