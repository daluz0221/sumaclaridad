from django.test import TestCase

from apps.catalog.models import Course, Module
from apps.pages.models import HomePage


class ContenidoInicialTests(TestCase):
    """SPEC 05 · paso 1: la Home sale completa tras migrar."""

    def test_la_migracion_crea_el_registro_y_las_listas(self):
        home = HomePage.objects.get()
        self.assertEqual(home.pk, 1)
        self.assertIsNone(home.curso_destacado)
        self.assertEqual(home.hero_facts.count(), 4)
        self.assertEqual(home.facts.count(), 4)
        self.assertEqual(home.steps.count(), 4)
        self.assertEqual(home.faqs.filter(activa=True).count(), 5)

    def test_load_devuelve_siempre_el_mismo_registro(self):
        self.assertEqual(HomePage.load(), HomePage.load())
        self.assertEqual(HomePage.objects.count(), 1)

    def test_load_crea_el_registro_con_los_textos_por_defecto_si_falta(self):
        HomePage.objects.all().delete()
        home = HomePage.load()
        self.assertEqual(home.pk, 1)
        self.assertEqual(home.hero_titulo_destacado_es, 'Claridad')
        self.assertEqual(home.modulos_titulo_es, '[El módulo|Los {modulos} módulos]')
        self.assertTrue(home.mostrar_opiniones)

    def test_resumen_del_modulo_con_respaldo_en_espanol(self):
        course = Course.objects.create(slug='c', titulo_es='C')
        module = Module.objects.create(
            course=course, slug='m', titulo_es='M', resumen_es='Resumen',
        )
        self.assertEqual(module.localized_resumen('en'), 'Resumen')
        module.resumen_en = 'Summary'
        self.assertEqual(module.localized_resumen('en'), 'Summary')
