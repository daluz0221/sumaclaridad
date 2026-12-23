import re

from django.contrib import admin
from django.db import models
from django.test import SimpleTestCase

from apps.contact.models import DatosContacto

from .contenido import EXCLUIDOS, SECCIONES, campo_del_modelo, limite_de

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
