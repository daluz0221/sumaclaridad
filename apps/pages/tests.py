import re
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.db import IntegrityError
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Course, Module
from apps.enrollment.models import Enrollment
from apps.pages.models import HomePage, LegalDocument, LegalSection
from apps.pages.services import (
    ambito_del_visitante,
    con_marcadores,
    curso_de_la_home,
    estado_visitante,
)
from apps.reviews.models import Review


def crear_curso(slug, modulos=1, **kwargs):
    """Curso publicado con `modulos` módulos publicados."""
    course = Course.objects.create(slug=slug, titulo_es=kwargs.pop('titulo_es', slug), **kwargs)
    for n in range(1, modulos + 1):
        Module.objects.create(course=course, slug=f'm{n}', order=n, titulo_es=f'Módulo {n}')
    return course


def crear_usuario(email='alumno@test.com', **kwargs):
    datos = {'name': 'Ana Torres', 'phone': '3001112233', 'position': 'Jefa', **kwargs}
    return get_user_model().objects.create_user(email=email, password='Secreta123!', **datos)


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


class CursoDeLaHomeTests(TestCase):
    """SPEC 05 · paso 4 (adelantado al 3): qué curso presenta la Home."""

    def setUp(self):
        self.primero = crear_curso('a-primero')
        self.destacado = crear_curso('z-destacado')
        self.home = HomePage.load()
        self.home.curso_destacado = self.destacado

    def test_destacado_publicado(self):
        self.assertEqual(curso_de_la_home(self.home), self.destacado)

    def test_destacado_despublicado_usa_el_primero(self):
        self.destacado.is_published = False
        self.destacado.save()
        self.assertEqual(curso_de_la_home(self.home), self.primero)

    def test_destacado_sin_modulos_publicados_usa_el_primero(self):
        self.destacado.modules.update(is_published=False)
        self.assertEqual(curso_de_la_home(self.home), self.primero)

    def test_sin_elegir_usa_el_primero_y_salta_los_vacios(self):
        crear_curso('a-antes-vacio', modulos=0)
        self.home.curso_destacado = None
        self.assertEqual(curso_de_la_home(self.home), self.primero)

    def test_sin_ningun_curso_que_mostrar(self):
        Module.objects.update(is_published=False)
        self.assertIsNone(curso_de_la_home(self.home))
        Course.objects.all().delete()
        self.home.curso_destacado = None
        self.assertIsNone(curso_de_la_home(self.home))


class HomePageAdminTests(TestCase):
    """SPEC 05 · paso 3: "Página de inicio" en el admin."""

    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            email='admin-home@test.com',
            password='Secreta123!',
            name='Admin',
            phone='3000000000',
            position='Admin',
        )
        self.client.force_login(self.admin)
        self.home = HomePage.load()
        self.url = reverse('admin:pages_homepage_change', args=[1])

    def _payload(self):
        """Los mismos datos que enviaría el navegador al guardar sin cambios."""
        context = self.client.get(self.url).context
        forms = [context['adminform'].form]
        for inline in context['inline_admin_formsets']:
            forms += [inline.formset.management_form, *inline.formset.forms]
        data = {}
        for form in forms:
            for bound in form:
                value = bound.value()
                if value is None or value is False or value == '':
                    continue
                if bound.field.widget.needs_multipart_form:
                    continue
                data[bound.html_name] = 'on' if value is True else value
        return data

    def test_guardar_con_cuatro_pasos(self):
        data = self._payload()
        data['steps-0-titulo_es'] = 'Apúntate'
        data['hero_titulo_inicio_es'] = 'Más'
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 302)
        self.home.refresh_from_db()
        self.assertEqual(self.home.hero_titulo_inicio_es, 'Más')
        self.assertEqual(self.home.steps.first().titulo_es, 'Apúntate')
        self.assertEqual(self.home.steps.count(), 4)

    def test_un_quinto_elemento_no_se_guarda(self):
        extras = {
            'hero_facts': {'etiqueta_es': 'Extra', 'valor_es': 'Extra'},
            'facts': {'valor_es': 'X', 'texto_es': 'Extra'},
            'steps': {'titulo_es': 'Extra', 'texto_es': 'Extra'},
        }
        for prefix, campos in extras.items():
            with self.subTest(lista=prefix):
                data = self._payload()
                data[f'{prefix}-TOTAL_FORMS'] = 5
                data[f'{prefix}-4-home'] = 1
                data[f'{prefix}-4-order'] = 5
                data.update({f'{prefix}-4-{k}': v for k, v in campos.items()})
                response = self.client.post(self.url, data)
                self.assertEqual(response.status_code, 200)
                formset = next(
                    i.formset for i in response.context['inline_admin_formsets']
                    if i.formset.prefix == prefix
                )
                self.assertTrue(formset.non_form_errors())
                self.assertContains(response, formset.non_form_errors()[0])
                self.assertEqual(getattr(self.home, prefix).count(), 4)

    def test_las_preguntas_no_tienen_maximo(self):
        data = self._payload()
        data['faqs-TOTAL_FORMS'] = 6
        data.update({
            'faqs-5-home': 1, 'faqs-5-order': 6, 'faqs-5-activa': 'on',
            'faqs-5-mostrar_en_home': 'on',
            'faqs-5-pregunta_es': '¿Otra?', 'faqs-5-respuesta_es': 'Sí.',
        })
        self.assertEqual(self.client.post(self.url, data).status_code, 302)
        self.assertEqual(self.home.faqs.count(), 6)

    def test_desmarcar_mostrar_en_home_quita_la_pregunta(self):
        self.assertContains(self.client.get(self.url), 'Mostrar en home')
        self.assertContains(self.client.get('/'), '¿Cuánto dura el acceso?')
        data = self._payload()
        del data['faqs-1-mostrar_en_home']
        self.assertEqual(self.client.post(self.url, data).status_code, 302)
        self.assertEqual(self.home.faqs.count(), 5)
        self.assertNotContains(self.client.get('/'), '¿Cuánto dura el acceso?')

    def test_la_advertencia_y_los_marcadores_estan_a_la_vista(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'máximo 4: con más se rompe el diseño', count=3)
        self.assertContains(response, '[con uno|con varios]')

    def test_todos_los_campos_se_pueden_editar(self):
        form = self.client.get(self.url).context['adminform'].form
        campos = {f.name for f in HomePage._meta.fields if f.name != 'id'}
        self.assertEqual(set(form.fields), campos)

    def test_la_ayuda_dice_que_curso_se_esta_usando(self):
        def ayuda():
            form = self.client.get(self.url).context['adminform'].form
            return form.fields['curso_destacado'].help_text

        self.assertIn('Ahora no hay ninguno', ayuda())
        crear_curso('respaldo', titulo_es='Respaldo')
        self.assertIn('No hay curso elegido: ahora se está usando «Respaldo»', ayuda())
        vacio = crear_curso('vacio', modulos=0)
        HomePage.objects.update(curso_destacado=vacio)
        self.assertIn('El curso elegido no se puede mostrar: ahora se está usando «Respaldo»', ayuda())
        Module.objects.create(course=vacio, slug='m', titulo_es='M')
        self.assertNotIn('ahora se está usando', ayuda())

    def test_no_se_puede_duplicar_ni_borrar(self):
        self.assertEqual(self.client.get(reverse('admin:pages_homepage_add')).status_code, 403)
        borrar = reverse('admin:pages_homepage_delete', args=[1])
        self.assertEqual(self.client.post(borrar, {'post': 'yes'}).status_code, 403)
        self.assertEqual(HomePage.objects.count(), 1)

    def test_el_modulo_permite_editar_el_resumen(self):
        module = crear_curso('c').modules.get()
        form = self.client.get(
            reverse('admin:catalog_module_change', args=[module.pk]),
        ).context['adminform'].form
        self.assertIn('resumen_es', form.fields)
        self.assertIn('resumen_en', form.fields)


class ConMarcadoresTests(SimpleTestCase):
    """SPEC 05 · paso 4: {modulos} y [con uno|con varios]."""

    def test_marcador_con_seis_con_cero_y_con_dos_cifras(self):
        self.assertEqual(con_marcadores('Los {modulos} módulos', 6), 'Los 6 módulos')
        self.assertEqual(con_marcadores('Los {modulos} módulos', 0), 'Los módulos')
        self.assertEqual(con_marcadores('{modulos}', 6, dos_cifras=True), '06')
        self.assertEqual(con_marcadores('{modulos}', 12, dos_cifras=True), '12')
        self.assertEqual(con_marcadores('{modulos}', 0, dos_cifras=True), '')

    def test_otras_llaves_quedan_igual(self):
        self.assertEqual(con_marcadores('{otro} {} {modulos} {', 6), '{otro} {} 6 {')

    def test_con_cero_se_conservan_los_parrafos(self):
        self.assertEqual(
            con_marcadores('Los {modulos} módulos.\n\nOtro.', 0), 'Los módulos.\n\nOtro.',
        )

    def test_singular_y_plural(self):
        texto = '[El módulo|Los {modulos} módulos]'
        self.assertEqual(con_marcadores(texto, 0), 'Los módulos')
        self.assertEqual(con_marcadores(texto, 1), 'El módulo')
        self.assertEqual(con_marcadores(texto, 6), 'Los 6 módulos')
        self.assertEqual(con_marcadores('[Hay {modulos}|Son {modulos}]', 1), 'Hay 1')

    def test_singular_y_plural_dos_veces(self):
        texto = '[Uno|Varios] y [este|estos {modulos}]'
        self.assertEqual(con_marcadores(texto, 1), 'Uno y este')
        self.assertEqual(con_marcadores(texto, 6), 'Varios y estos 6')

    def test_corchetes_sin_una_unica_barra_quedan_igual(self):
        for texto in ['[nota]', '[a|b|c]', '[sin cerrar|', 'a|b']:
            with self.subTest(texto=texto):
                self.assertEqual(con_marcadores(texto, 1), texto)


class TextosInicialesTests(TestCase):
    """SPEC 05 · paso 4: los textos de la migración concuerdan con un solo módulo."""

    def _textos(self, modulos):
        home = HomePage.load()
        objetos = [
            home, *home.hero_facts.all(), *home.facts.all(), *home.steps.all(), *home.faqs.all(),
        ]
        return [
            con_marcadores(getattr(obj, field.name), modulos)
            for obj in objetos
            for field in obj._meta.fields
            if field.name.endswith('_es')
        ]

    def test_con_un_modulo(self):
        textos = self._textos(1)
        for texto in textos:
            self.assertNotIn('1 módulos', texto)
            self.assertNotIn('Los 1', texto)
            self.assertNotIn('los 1', texto)
        self.assertIn('1 módulo', textos)
        self.assertIn('El módulo', textos)

    def test_ningun_texto_deja_marcas_sin_resolver(self):
        for modulos in (0, 1, 6):
            for texto in self._textos(modulos):
                self.assertNotRegex(texto, r'[\[\]|{}]')


class EstadoVisitanteTests(TestCase):
    """SPEC 05 · paso 4: situación del visitante respecto al curso de la Home."""

    def setUp(self):
        self.course = crear_curso('suma-claridad')
        self.user = crear_usuario()

    def test_anonimo(self):
        self.assertEqual(estado_visitante(AnonymousUser(), self.course), 'anonimo')
        self.assertEqual(estado_visitante(AnonymousUser(), None), 'anonimo')

    def test_sin_matricula_o_sin_activar(self):
        self.assertEqual(estado_visitante(self.user, self.course), 'sin-acceso')
        Enrollment.objects.create(user=self.user, course=self.course)
        self.assertEqual(estado_visitante(self.user, self.course), 'sin-acceso')

    def test_matricula_vigente_y_caducada(self):
        enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        enrollment.activate()
        self.assertEqual(estado_visitante(self.user, self.course), 'con-acceso')
        Enrollment.objects.filter(pk=enrollment.pk).update(
            expiration_date=timezone.now() - timedelta(days=1),
        )
        self.assertEqual(estado_visitante(self.user, self.course), 'sin-acceso')

    def test_matricula_vigente_en_otro_curso(self):
        Enrollment.objects.create(user=self.user, course=crear_curso('otro')).activate()
        self.assertEqual(estado_visitante(self.user, self.course), 'sin-acceso')
        self.assertEqual(estado_visitante(self.user, None), 'sin-acceso')

    def test_staff_y_superusuario(self):
        staff = crear_usuario('staff@test.com', is_staff=True)
        superuser = crear_usuario('super@test.com', is_superuser=True)
        for user in (staff, superuser):
            self.assertEqual(estado_visitante(user, self.course), 'con-acceso')
            self.assertEqual(estado_visitante(user, None), 'con-acceso')


class HomeTestCase(TestCase):
    """Base para probar la Home con los cuatro visitantes."""

    def setUp(self):
        self.course = crear_curso('suma-claridad', modulos=6)
        self.home = HomePage.load()
        self.alumno = crear_usuario('alumno@test.com')
        Enrollment.objects.create(user=self.alumno, course=self.course).activate()
        self.sin_matricula = crear_usuario('sin@test.com')
        self.staff = crear_usuario('staff@test.com', is_staff=True)

    def get_home(self, user=None):
        self.client.logout()
        if user:
            self.client.force_login(user)
        return self.client.get('/')


class HomePortadaTests(HomeTestCase):
    """SPEC 05 · paso 5: ruta, portada y "Para quién es"."""

    def assertBotones(self, response, *botones):
        html = response.content.decode()
        inicio = html.index('hero__actions')
        acciones = html[inicio:html.index('</div>', inicio)]
        self.assertEqual(
            re.findall(r'href="([^"]+)">([^<]+)</a>', acciones), list(botones),
        )

    def test_responde_200_a_cualquier_visitante(self):
        for user in (None, self.alumno, self.sin_matricula, self.staff):
            with self.subTest(user=user):
                response = self.get_home(user)
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, 'pages/home.html')

    def test_botones_de_cada_visitante(self):
        perfil = reverse('accounts:profile')
        curso = reverse('curso:module_list', args=[self.course.slug])
        self.assertBotones(
            self.get_home(),
            (reverse('accounts:register'), 'Crear cuenta'), (reverse('accounts:login'), 'Entrar'),
        )
        for user in (self.alumno, self.staff):
            self.assertBotones(
                self.get_home(user), (curso, 'Ir al curso'), (perfil, 'Mi cuenta'),
            )
        self.assertBotones(
            self.get_home(self.sin_matricula),
            (f'{perfil}#matricula', 'Ver mi matrícula'), (perfil, 'Mi cuenta'),
        )

    def test_sin_ningun_curso(self):
        # SPEC 09: un curso con matrículas vigentes no se elimina. Se caducan antes.
        Enrollment.objects.update(expiration_date=timezone.now() - timedelta(days=1))
        Course.objects.all().delete()
        for user in (None, self.sin_matricula, self.staff):
            response = self.get_home(user)
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, '{modulos}')
            self.assertNotRegex(response.content.decode(), r'\[[^\[\]<]*\|[^\[\]<]*\]')
        # El último visitante es el staff.
        self.assertBotones(
            response,
            (reverse('curso:home'), 'Ir al curso'), (reverse('accounts:profile'), 'Mi cuenta'),
        )
        # El dato del curso cuyo valor era solo {modulos} no se muestra.
        self.assertEqual(len(response.context['facts']), 3)

    def test_titulo_y_enlace_inicio_marcado(self):
        response = self.get_home()
        self.assertContains(
            response,
            '<title>Suma Claridad · Curso virtual para quienes dirigen equipos</title>',
        )
        self.assertContains(response, 'href="/" aria-current="page">Inicio</a>', count=2)
        self.assertContains(response, 'site-header--dark')
        login = self.client.get(reverse('accounts:login'))
        self.assertNotContains(login, 'href="/" aria-current="page"')

    def test_cifras_segun_los_modulos_publicados(self):
        response = self.get_home()
        self.assertContains(response, '<dd>6 módulos</dd>')
        self.assertContains(response, '<span class="fact__value">06</span>')
        self.assertContains(response, 'al completar los 6 módulos.')
        self.course.modules.exclude(slug='m1').update(is_published=False)
        response = self.get_home()
        self.assertContains(response, '<dd>1 módulo</dd>')
        self.assertContains(response, '<span class="fact__value">01</span>')
        self.assertContains(response, 'al completar el módulo.')

    def test_un_cambio_de_texto_se_ve_y_se_escapa(self):
        self.home.hero_texto_es = 'Texto nuevo con {modulos} módulos'
        self.home.curso_texto_es = 'Uno <b>x</b>\n\nDos'
        self.home.save()
        response = self.get_home()
        self.assertContains(response, 'Texto nuevo con 6 módulos')
        self.assertContains(response, '<p>Uno &lt;b&gt;x&lt;/b&gt;</p>')
        self.assertContains(response, '<p>Dos</p>')

    def test_sin_imagenes_no_hay_rotulos_pendientes(self):
        response = self.get_home()
        self.assertNotContains(response, 'pendiente del cliente')
        self.assertNotContains(response, 'ph-tag')
        self.assertContains(response, '<div class="ph arch" aria-hidden="true"></div>')

    def test_con_imagenes(self):
        # Sin archivo real: la plantilla solo necesita la URL.
        HomePage.objects.filter(pk=1).update(
            hero_imagen='public/home/hero.jpg',
            curso_imagen='public/home/equipo.jpg',
            curso_imagen_alt_es='Un equipo reunido',
        )
        response = self.get_home()
        self.assertContains(response, "url('/media/public/home/hero.jpg')")
        self.assertContains(
            response, '<img src="/media/public/home/equipo.jpg" alt="Un equipo reunido"',
        )
        self.assertNotContains(response, 'class="ph arch"')


class HomePasosYModulosTests(HomeTestCase):
    """SPEC 05 · paso 6: "Cómo funciona" e índice de módulos."""

    def test_pasos_numerados_por_posicion(self):
        self.home.steps.filter(order=1).delete()
        self.home.steps.filter(order=3).update(pie_es='')
        response = self.get_home()
        self.assertContains(response, '<p class="step__foot">Paso 01 · Activación</p>')
        self.assertContains(response, '<p class="step__foot">Paso 02</p>')
        self.assertContains(response, 'los 6 módulos figuran como completados.')

    def test_solo_modulos_publicados_tambien_para_el_staff(self):
        self.course.modules.filter(slug='m2').update(is_published=False)
        for user in (None, self.alumno, self.sin_matricula, self.staff):
            response = self.get_home(user)
            self.assertContains(response, 'aria-label="Módulo 01: Módulo 1"')
            self.assertNotContains(response, 'Módulo 02: Módulo 2')
            self.assertContains(response, 'Los 5 módulos</h2>')

    def test_enlace_y_nota_segun_el_visitante(self):
        detalle = reverse('curso:module_detail', args=[self.course.slug, 'm1'])
        nota_anonimo = self.home.modulos_nota_anonimo_es
        nota_sin_acceso = self.home.modulos_nota_sin_acceso_es
        casos = [
            (None, f"{reverse('accounts:login')}?next={detalle}", nota_anonimo),
            (self.alumno, detalle, ''),
            (self.staff, detalle, ''),
            (self.sin_matricula, f"{reverse('accounts:profile')}#matricula", nota_sin_acceso),
        ]
        for user, url, nota in casos:
            with self.subTest(user=user):
                response = self.get_home(user)
                self.assertContains(response, f'<a class="module-row__link" href="{url}"')
                for texto in (nota_anonimo, nota_sin_acceso):
                    self.assertContains(response, texto, count=int(texto == nota))

    def test_del_modulo_al_login_y_de_vuelta_al_modulo(self):
        url = self.get_home().context['modules'][0]['url']
        response = self.client.post(
            url, {'username': 'alumno@test.com', 'password': 'Secreta123!'}, follow=True,
        )
        self.assertEqual(
            response.redirect_chain[-1][0],
            reverse('curso:module_detail', args=[self.course.slug, 'm1']),
        )
        self.assertEqual(response.status_code, 200)

    def test_resumen_propio_o_comun(self):
        self.course.modules.filter(slug='m1').update(resumen_es='Resumen propio')
        resumenes = [m['resumen'] for m in self.get_home().context['modules']]
        self.assertEqual(
            resumenes, ['Resumen propio'] + ['Introducción, vídeo, texto y PDF.'] * 5,
        )

    def test_sin_pasos_o_sin_modulos_no_hay_seccion(self):
        self.home.steps.all().delete()
        self.course.modules.update(is_published=False)
        response = self.get_home()
        self.assertNotContains(response, 'id="how-title"')
        self.assertNotContains(response, 'id="modulos"')


class HomeOpinionesFaqYCierreTests(HomeTestCase):
    """SPEC 05 · paso 7: opiniones, preguntas frecuentes y cierre."""

    def _opinion(self, n, estado=Review.Estado.APROBADA, texto=None, **user):
        user.setdefault('name', f'Alumno{n} Apellido{n}')
        return Review.objects.create(
            user=crear_usuario(f'privado{n}@test.com', **user),
            texto=texto or f'Opinión número {n}',
            estado=estado,
            revisada_en=timezone.now() + timedelta(minutes=n),
        )

    def test_salen_las_seis_de_revision_mas_reciente(self):
        for n in range(1, 8):
            self._opinion(n)
        self._opinion(8, estado=Review.Estado.PENDIENTE)
        self._opinion(9, estado=Review.Estado.RECHAZADA)
        response = self.get_home()
        self.assertEqual(
            [o['texto'] for o in response.context['opiniones']],
            [f'Opinión número {n}' for n in (7, 6, 5, 4, 3, 2)],
        )
        self.assertContains(response, 'data-carousel-slide', count=6)

    def test_sin_aprobadas_o_con_el_interruptor_apagado_no_hay_seccion(self):
        self._opinion(1, estado=Review.Estado.PENDIENTE)
        self.assertNotContains(self.get_home(), 'id="op-title"')
        self._opinion(2)
        self.assertContains(self.get_home(), 'id="op-title"')
        HomePage.objects.update(mostrar_opiniones=False)
        self.assertNotContains(self.get_home(), 'id="op-title"')
        self.assertNotContains(self.get_home(), 'Opinión número 2')

    def test_firma_sin_apellido_ni_email(self):
        self._opinion(1, name='Ana Torrealba', position='Jefa de ventas')
        response = self.get_home()
        self.assertContains(response, '<strong>Ana T.</strong> Jefa de ventas')
        self.assertNotContains(response, 'Torrealba')
        self.assertNotContains(response, 'privado1@test.com')

    def test_el_html_de_una_opinion_se_escapa(self):
        self._opinion(1, texto='<script>alert(1)</script>')
        response = self.get_home()
        self.assertNotContains(response, '<script>alert(1)')
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')

    def test_preguntas_activas_con_la_primera_abierta(self):
        self.home.faqs.filter(order=1).update(activa=False)
        response = self.get_home()
        self.assertNotContains(response, '¿Qué incluye el acceso?')
        self.assertContains(response, '<details class="faq-item"', count=4)
        self.assertContains(
            response, '<details class="faq-item" open>\n          <summary>¿Cuánto dura el acceso?',
        )
        self.assertContains(response, 'Cuando los 6 lo estén, podrás descargar')

    def test_solo_salen_las_activas_con_mostrar_en_home(self):
        self.home.faqs.filter(order=1).update(activa=False, mostrar_en_home=True)
        self.home.faqs.filter(order=2).update(activa=True, mostrar_en_home=False)
        self.home.faqs.filter(order=3).update(activa=False, mostrar_en_home=False)
        self.assertEqual(
            [faq['pregunta'] for faq in self.get_home().context['faqs']],
            ['¿Cómo obtengo el certificado?', '¿Tengo que seguir los módulos en orden?'],
        )
        self.home.faqs.update(activa=True, mostrar_en_home=False)
        self.assertNotContains(self.get_home(), 'id="faq"')

    def test_sin_preguntas_activas_no_hay_seccion(self):
        self.home.faqs.update(activa=False)
        self.assertNotContains(self.get_home(), 'id="faq"')

    def test_boton_de_cierre_segun_el_visitante(self):
        casos = [
            (None, reverse('accounts:register'), 'Crear cuenta'),
            (self.alumno, reverse('curso:module_list', args=[self.course.slug]), 'Ir al curso'),
            (
                self.sin_matricula,
                f"{reverse('accounts:profile')}#matricula",
                'Ver mi matrícula',
            ),
        ]
        for user, url, texto in casos:
            with self.subTest(user=user):
                html = self.get_home(user).content.decode()
                cierre = html[html.index('finale__inner'):]
                self.assertIn(f'<a class="btn btn--light" href="{url}">{texto}</a>', cierre)

    def test_foto_de_cierre_y_pie(self):
        response = self.get_home()
        self.assertContains(response, '<div class="finale__media" aria-hidden="true"></div>')
        self.assertContains(response, '--from:var(--exhibicion);--to:var(--silver)')
        HomePage.objects.update(cierre_imagen='public/home/cierre.jpg')
        self.assertContains(self.get_home(), "url('/media/public/home/cierre.jpg')")


class EnlacesPreguntasFrecuentesTests(TestCase):
    """SPEC 05 · paso 8, y SPEC 11 · paso 2: enlaces a /preguntas-frecuentes/ en el menú lámina y en el pie."""

    def test_en_la_home_y_en_el_login(self):
        for url in ('/', reverse('accounts:login'), reverse('legal', args=['privacidad', 'latam'])):
            with self.subTest(url=url):
                response = self.client.get(url)
                enlace = '<a href="/preguntas-frecuentes/">Preguntas frecuentes</a>'
                self.assertContains(response, f'<p class="sheet__foot">{enlace} · ')
                self.assertContains(response, f'<li>{enlace}</li>')
                self.assertNotContains(response, '/#faq')

    def test_en_la_propia_pagina_el_enlace_es_el_actual(self):
        response = self.client.get('/preguntas-frecuentes/')
        self.assertEqual(response.context['nav_current'], 'faq')
        enlace = '<a href="/preguntas-frecuentes/" aria-current="page">Preguntas frecuentes</a>'
        self.assertContains(response, f'<p class="sheet__foot">{enlace} · ')
        self.assertContains(response, f'<li>{enlace}</li>')
        self.assertNotContains(response, '/#faq')


class PreguntasFrecuentesPageTests(HomeTestCase):
    """SPEC 11 · paso 1: página /preguntas-frecuentes/ y enlace "Ver todas las preguntas"."""

    url = '/preguntas-frecuentes/'

    def preguntas(self, response):
        return [faq['pregunta'] for faq in response.context['faqs']]

    def test_lista_las_activas_con_y_sin_mostrar_en_home_en_su_orden(self):
        faqs = list(self.home.faqs.order_by('order'))
        faqs[0].activa = False
        faqs[0].save()
        faqs[1].mostrar_en_home = False
        faqs[1].save()
        faqs[2].delete()
        # El orden manda, no el id.
        faqs[4].order = 0
        faqs[4].save()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            self.preguntas(response),
            [faqs[4].pregunta_es, faqs[1].pregunta_es, faqs[3].pregunta_es],
        )
        self.assertNotContains(response, faqs[0].pregunta_es)
        self.assertNotContains(response, faqs[2].pregunta_es)
        self.assertContains(response, '<details class="faq-item"', count=3)
        self.assertContains(response, f'<details class="faq-item" open>\n          <summary>{faqs[4].pregunta_es}')
        self.assertContains(response, '<h1 class="display display--m">Preguntas frecuentes</h1>')
        self.assertContains(response, '¿No encuentras tu respuesta?')

    def test_las_respuestas_pasan_por_los_marcadores(self):
        self.assertContains(self.client.get(self.url), 'Cuando los 6 lo estén, podrás descargar')

    def test_sin_preguntas_activas_muestra_el_texto_vacio(self):
        self.home.faqs.update(activa=False)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Todavía no hay preguntas publicadas.')
        self.assertNotContains(response, 'class="faq-item"')
        self.assertContains(response, '¿No encuentras tu respuesta?')

    def test_ver_todas_solo_si_hay_alguna_activa_fuera_de_la_home(self):
        enlace = f'href="{self.url}">Ver todas las preguntas</a>'
        self.assertNotContains(self.get_home(), enlace)
        self.assertFalse(self.get_home().context['faq_ver_todas'])
        # Una inactiva fuera de la Home no cuenta.
        self.home.faqs.filter(order=2).update(activa=False, mostrar_en_home=False)
        self.assertNotContains(self.get_home(), enlace)
        self.home.faqs.filter(order=3).update(mostrar_en_home=False)
        self.assertContains(self.get_home(), enlace)
        # Una borrada fuera de la Home tampoco.
        self.home.faqs.get(order=3).delete()
        self.assertNotContains(self.get_home(), enlace)

    def test_solo_la_home_y_la_pagina_cargan_faq_js(self):
        script = '<script src="/static/js/faq.js" defer></script>'
        for url in ('/', self.url):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), script, count=1)
        for url in (reverse('accounts:login'), reverse('legal', args=['privacidad', 'latam'])):
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), 'faq.js')
        # Sin preguntas no hay acordeón que animar.
        self.home.faqs.update(activa=False)
        self.assertNotContains(self.client.get(self.url), 'faq.js')

    def test_el_acordeon_mantiene_data_single_para_app_js_sin_faq_js(self):
        # faq.js lo cambia por data-faq-suave en el navegador; sin JS, queda el <details> nativo.
        for url in ('/', self.url):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), '<div class="faq" data-single>', count=1)

    def test_la_home_sigue_mostrando_las_mismas_preguntas(self):
        esperadas = list(
            self.home.faqs.filter(activa=True, mostrar_en_home=True).values_list('pregunta_es', flat=True)
        )
        response = self.get_home()
        self.assertEqual(self.preguntas(response), esperadas)
        self.assertContains(response, '<details class="faq-item"', count=len(esperadas))
        self.assertContains(response, '<section class="band band--silk" id="faq"')


class TextosLegalesInicialesTests(TestCase):
    """SPEC 05b · paso 1: los seis textos legales tras migrar."""

    def test_tras_migrar_hay_seis_documentos_sin_publicar(self):
        documentos = LegalDocument.objects.all()
        self.assertEqual(documentos.count(), 6)
        self.assertFalse(documentos.filter(publicado=True).exists())
        self.assertFalse(documentos.exclude(vigente_desde=None).exists())
        self.assertEqual(
            {(d.documento, d.ambito) for d in documentos},
            {
                (documento, ambito)
                for documento in ('privacidad', 'terminos', 'consentimiento')
                for ambito in ('latam', 'espana')
            },
        )
        self.assertFalse(any(d.secciones.exists() for d in documentos))

    def test_no_se_repite_documento_y_ambito(self):
        with self.assertRaises(IntegrityError):
            LegalDocument.objects.create(documento='privacidad', ambito='latam')


class LegalDocumentAdminTests(TestCase):
    """SPEC 05b · paso 2: "Textos legales" en el admin."""

    MENSAJE = 'Para publicar, indica la fecha de vigencia y añade al menos una sección.'

    def setUp(self):
        self.client.force_login(crear_usuario('admin-legal@test.com', is_staff=True, is_superuser=True))
        self.documento = LegalDocument.objects.get(documento='privacidad', ambito='latam')
        self.url = reverse('admin:pages_legaldocument_change', args=[self.documento.pk])

    def _payload(self, publicado=True, vigente_desde='2026-12-18', secciones=(), borrar=()):
        """Formulario del documento con las secciones existentes y las nuevas de `secciones`."""
        existentes = list(self.documento.secciones.all())
        data = {
            'secciones-TOTAL_FORMS': len(existentes) + len(secciones),
            'secciones-INITIAL_FORMS': len(existentes),
            'secciones-MIN_NUM_FORMS': 0,
            'secciones-MAX_NUM_FORMS': 1000,
        }
        if publicado:
            data['publicado'] = 'on'
        if vigente_desde:
            data['vigente_desde'] = vigente_desde
        filas = [(s.pk, s.orden, s.titulo_es, s.cuerpo_es) for s in existentes]
        filas += [(None, orden, titulo, cuerpo) for orden, titulo, cuerpo in secciones]
        for i, (pk, orden, titulo, cuerpo) in enumerate(filas):
            data.update({
                f'secciones-{i}-documento': self.documento.pk,
                f'secciones-{i}-orden': orden,
                f'secciones-{i}-titulo_es': titulo,
                f'secciones-{i}-cuerpo_es': cuerpo,
            })
            if pk:
                data[f'secciones-{i}-id'] = pk
            if pk in borrar:
                data[f'secciones-{i}-DELETE'] = 'on'
        return data

    def test_publicar_sin_fecha_o_sin_secciones_no_guarda(self):
        casos = {
            'sin fecha': self._payload(vigente_desde='', secciones=[(1, 'Responsable', 'Texto.')]),
            'sin secciones': self._payload(),
        }
        for caso, data in casos.items():
            with self.subTest(caso=caso):
                response = self.client.post(self.url, data)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, self.MENSAJE)
                self.documento.refresh_from_db()
                self.assertFalse(self.documento.publicado)
                self.assertFalse(self.documento.secciones.exists())

    def test_publicar_con_fecha_y_una_seccion_guarda(self):
        data = self._payload(secciones=[(1, 'Responsable', 'Texto.')])
        self.assertEqual(self.client.post(self.url, data).status_code, 302)
        self.documento.refresh_from_db()
        self.assertTrue(self.documento.publicado)
        self.assertEqual(self.documento.vigente_desde, date(2026, 12, 18))
        self.assertEqual(self.documento.secciones.get().titulo_es, 'Responsable')

    def test_sin_publicar_se_guarda_sin_fecha_ni_secciones(self):
        data = self._payload(publicado=False, vigente_desde='')
        self.assertEqual(self.client.post(self.url, data).status_code, 302)

    def test_borrar_la_ultima_seccion_de_un_publicado_no_guarda(self):
        seccion = LegalSection.objects.create(
            documento=self.documento, orden=1, titulo_es='Responsable', cuerpo_es='Texto.',
        )
        LegalDocument.objects.filter(pk=self.documento.pk).update(
            publicado=True, vigente_desde=date(2026, 12, 18),
        )
        response = self.client.post(self.url, self._payload(borrar=[seccion.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.MENSAJE)
        self.assertTrue(LegalSection.objects.filter(pk=seccion.pk).exists())

    def test_no_se_puede_anadir_ni_borrar(self):
        lista = self.client.get(reverse('admin:pages_legaldocument_changelist'))
        self.assertEqual(lista.status_code, 200)
        self.assertNotContains(lista, reverse('admin:pages_legaldocument_add'))
        self.assertNotContains(lista, 'delete_selected')
        self.assertEqual(self.client.get(reverse('admin:pages_legaldocument_add')).status_code, 403)
        borrar = reverse('admin:pages_legaldocument_delete', args=[self.documento.pk])
        self.assertEqual(self.client.post(borrar, {'post': 'yes'}).status_code, 403)
        self.assertNotContains(self.client.get(self.url), borrar)
        self.assertEqual(LegalDocument.objects.count(), 6)

    def test_correo_de_contacto_se_guarda_desde_el_admin(self):
        """SPEC 10 · paso 8."""
        self.assertContains(self.client.get(self.url), 'name="correo_contacto"')
        data = self._payload(publicado=False, vigente_desde='')
        data['correo_contacto'] = 'privacidad@sumaclaridad.com'
        self.assertEqual(self.client.post(self.url, data).status_code, 302)
        self.documento.refresh_from_db()
        self.assertEqual(self.documento.correo_contacto, 'privacidad@sumaclaridad.com')

    def test_correo_de_contacto_puede_quedar_vacio(self):
        """SPEC 10 · paso 8."""
        LegalDocument.objects.filter(pk=self.documento.pk).update(correo_contacto='antes@sumaclaridad.com')
        data = self._payload(publicado=False, vigente_desde='')
        data['correo_contacto'] = ''
        self.assertEqual(self.client.post(self.url, data).status_code, 302)
        self.documento.refresh_from_db()
        self.assertEqual(self.documento.correo_contacto, '')

    def test_correo_de_contacto_invalido_no_guarda(self):
        """SPEC 10 · paso 8."""
        data = self._payload(publicado=False, vigente_desde='')
        data['correo_contacto'] = 'no-es-un-correo'
        self.assertEqual(self.client.post(self.url, data).status_code, 200)
        self.documento.refresh_from_db()
        self.assertEqual(self.documento.correo_contacto, '')

    def test_documento_y_ambito_son_de_solo_lectura(self):
        form = self.client.get(self.url).context['adminform'].form
        self.assertEqual(set(form.fields), {'publicado', 'vigente_desde', 'correo_contacto'})

    def test_el_usuario_muestra_ambito_y_version_de_solo_lectura(self):
        usuario = crear_usuario('consentimiento@test.com')
        response = self.client.get(reverse('admin:accounts_user_change', args=[usuario.pk]))
        form = response.context['adminform'].form
        self.assertNotIn('consent_scope', form.fields)
        self.assertNotIn('consent_version', form.fields)
        self.assertContains(response, 'field-consent_scope')
        self.assertContains(response, 'field-consent_version')


class AmbitoDelVisitanteTests(SimpleTestCase):
    """SPEC 05b · paso 3: cookie ambito_legal y, sin ella, Accept-Language."""

    def ambito(self, idioma=None, cookie=None):
        request = RequestFactory().get('/')
        if idioma is not None:
            request.META['HTTP_ACCEPT_LANGUAGE'] = idioma
        if cookie is not None:
            request.COOKIES['ambito_legal'] = cookie
        return ambito_del_visitante(request)

    def test_sin_cookie_es_es_da_espana(self):
        for idioma in ('es-ES', 'es-es', 'es-ES,es;q=0.9,en;q=0.8', 'es-ES;q=0.9'):
            with self.subTest(idioma=idioma):
                self.assertEqual(self.ambito(idioma), 'espana')

    def test_sin_cookie_lo_demas_da_latam(self):
        for idioma in ('es-MX', 'es', 'en-US', '', None, 'en-US,es-ES;q=0.9'):
            with self.subTest(idioma=idioma):
                self.assertEqual(self.ambito(idioma), 'latam')

    def test_la_cookie_valida_manda_y_la_invalida_se_ignora(self):
        self.assertEqual(self.ambito('es-ES', cookie='latam'), 'latam')
        self.assertEqual(self.ambito('es-MX', cookie='espana'), 'espana')
        self.assertEqual(self.ambito('es-ES', cookie='usa'), 'espana')
        self.assertEqual(self.ambito('es-MX', cookie=''), 'latam')


class CambiarAmbitoTests(TestCase):
    """SPEC 05b · paso 3: el selector del pie guarda la cookie y vuelve a la página."""

    url = '/legal/ambito/'

    def test_la_url_tiene_nombre(self):
        self.assertEqual(reverse('legal_ambito'), self.url)

    def test_el_post_guarda_la_cookie_y_vuelve_a_next(self):
        response = self.client.post(self.url, {'ambito': 'espana', 'next': '/accounts/login/?x=1'})
        self.assertRedirects(response, '/accounts/login/?x=1', fetch_redirect_response=False)
        cookie = response.cookies['ambito_legal']
        self.assertEqual(cookie.value, 'espana')
        self.assertEqual(cookie['max-age'], 60 * 60 * 24 * 365)
        self.assertEqual(cookie['samesite'], 'Lax')
        self.assertTrue(cookie['httponly'])

    def test_un_next_externo_o_vacio_vuelve_a_la_portada(self):
        for destino in ('https://otro.com/', '//otro.com/', 'javascript:alert(1)', ''):
            with self.subTest(next=destino):
                response = self.client.post(self.url, {'ambito': 'latam', 'next': destino})
                self.assertRedirects(response, '/', fetch_redirect_response=False)
                self.assertEqual(response.cookies['ambito_legal'].value, 'latam')

    def test_un_ambito_invalido_no_cambia_la_cookie(self):
        self.client.cookies['ambito_legal'] = 'espana'
        response = self.client.post(self.url, {'ambito': 'usa', 'next': '/'})
        self.assertRedirects(response, '/', fetch_redirect_response=False)
        self.assertNotIn('ambito_legal', response.cookies)
        self.assertEqual(self.client.cookies['ambito_legal'].value, 'espana')

    def test_un_get_responde_405(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_las_plantillas_reciben_el_ambito(self):
        response = self.client.get('/', HTTP_ACCEPT_LANGUAGE='es-ES')
        self.assertEqual(response.context['ambito_legal'], 'espana')
        self.client.cookies['ambito_legal'] = 'latam'
        self.assertEqual(self.client.get('/').context['ambito_legal'], 'latam')


class LegalPageTests(TestCase):
    """SPEC 05b · paso 4: pantalla 11, /legal/<documento>/<ambito>/."""

    PENDIENTE = 'Texto legal pendiente'
    BORRADOR = 'Borrador: no publicado'

    def setUp(self):
        self.documento = LegalDocument.objects.get(documento='privacidad', ambito='latam')
        self.url = reverse('legal', args=['privacidad', 'latam'])

    def con_secciones(self, publicado=False):
        # El orden manda sobre la creación: "Datos" va primero aunque se cree después.
        LegalSection.objects.create(
            documento=self.documento, orden=20, titulo_es='Responsable',
            cuerpo_es='Primer párrafo.\n\nSegundo párrafo.',
        )
        LegalSection.objects.create(
            documento=self.documento, orden=10, titulo_es='Datos que se piden',
            cuerpo_es='Nombre y email.',
        )
        if publicado:
            LegalDocument.objects.filter(pk=self.documento.pk).update(
                publicado=True, vigente_desde=date(2026, 12, 18),
            )

    def test_los_seis_documentos_responden_200(self):
        usuarios = {
            'sin sesión': None,
            'con sesión': crear_usuario('alumno-legal@test.com'),
            'staff': crear_usuario('staff-legal@test.com', is_staff=True),
        }
        for caso, usuario in usuarios.items():
            if usuario:
                self.client.force_login(usuario)
            for legal in LegalDocument.objects.all():
                url = f'/legal/{legal.documento}/{legal.ambito}/'
                with self.subTest(caso=caso, url=url):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, 200)
                    titulo = f'{legal.get_documento_display()} · {legal.get_ambito_display()} · Suma Claridad'
                    self.assertContains(response, f'<title>{titulo}</title>')
                    self.assertContains(
                        response, f'<h1 class="display display--m">{legal.get_documento_display()}</h1>',
                    )
                    self.assertContains(
                        response, f'Ámbito: <strong>{legal.get_ambito_display()}</strong>', html=True,
                    )

    def test_documento_o_ambito_inexistente_responde_404(self):
        for url in ('/legal/terminos/usa/', '/legal/cookies/latam/', '/legal/privacidad/'):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_legal_redirige_segun_cookie_y_accept_language(self):
        self.assertEqual(reverse('legal_index'), '/legal/')
        casos = [
            ({'HTTP_ACCEPT_LANGUAGE': 'es-ES'}, None, '/legal/privacidad/espana/'),
            ({'HTTP_ACCEPT_LANGUAGE': 'es-MX'}, None, '/legal/privacidad/latam/'),
            ({'HTTP_ACCEPT_LANGUAGE': 'es-MX'}, 'espana', '/legal/privacidad/espana/'),
            ({'HTTP_ACCEPT_LANGUAGE': 'es-ES'}, 'latam', '/legal/privacidad/latam/'),
        ]
        for cabeceras, cookie, destino in casos:
            with self.subTest(cabeceras=cabeceras, cookie=cookie):
                self.client.cookies.clear()
                if cookie:
                    self.client.cookies['ambito_legal'] = cookie
                response = self.client.get('/legal/', **cabeceras)
                self.assertRedirects(response, destino, fetch_redirect_response=False)

    def test_la_url_manda_sobre_la_cookie(self):
        self.client.cookies['ambito_legal'] = 'espana'
        response = self.client.get(self.url)
        self.assertContains(response, 'Ámbito: <strong>LATAM</strong>', html=True)

    def test_publicado_numera_por_posicion_y_separa_parrafos(self):
        self.con_secciones(publicado=True)
        response = self.client.get(self.url)
        self.assertContains(response, '<li><a href="#seccion-1">1. Datos que se piden</a></li>', html=True)
        self.assertContains(response, '<li><a href="#seccion-2">2. Responsable</a></li>', html=True)
        self.assertContains(response, '<section class="legal-section" id="seccion-1" aria-labelledby="seccion-1-titulo">')
        self.assertContains(response, '<h2 id="seccion-2-titulo">2. Responsable</h2>', html=True)
        self.assertContains(response, '<p>Primer párrafo.</p>', html=True)
        self.assertContains(response, '<p>Segundo párrafo.</p>', html=True)
        self.assertContains(response, 'Última actualización: 18 de diciembre de 2026.')
        self.assertNotContains(response, self.PENDIENTE)
        self.assertNotContains(response, self.BORRADOR)
        self.assertNotContains(response, 'class="skeleton"')

    def test_sin_publicar_el_visitante_ve_titulos_y_aviso_sin_cuerpo(self):
        self.con_secciones()
        LegalDocument.objects.filter(pk=self.documento.pk).update(vigente_desde=date(2026, 12, 18))
        response = self.client.get(self.url)
        self.assertContains(response, self.PENDIENTE)
        self.assertContains(response, 'para el ámbito <strong>LATAM</strong> está pendiente', html=False)
        self.assertContains(response, '<li><a href="#seccion-1">1. Datos que se piden</a></li>', html=True)
        self.assertContains(response, '<h2 id="seccion-2-titulo">2. Responsable</h2>', html=True)
        self.assertContains(response, '<div class="skeleton" aria-hidden="true">', count=2)
        self.assertContains(response, 'Última actualización: pendiente.')
        self.assertNotContains(response, 'Primer párrafo')
        self.assertNotContains(response, 'Nombre y email')
        self.assertNotContains(response, self.BORRADOR)

    def test_sin_publicar_y_sin_secciones_solo_el_aviso(self):
        response = self.client.get(self.url)
        self.assertContains(response, self.PENDIENTE)
        self.assertNotContains(response, 'class="toc"')
        self.assertNotContains(response, 'class="legal-layout"')
        self.assertNotContains(response, 'legal-section')
        self.assertNotContains(response, 'Última actualización')

    def test_el_staff_ve_el_borrador_completo(self):
        self.con_secciones()
        self.client.force_login(crear_usuario('staff-borrador@test.com', is_staff=True))
        response = self.client.get(self.url)
        self.assertContains(response, self.BORRADOR)
        self.assertContains(response, 'Solo el equipo ve este texto.')
        self.assertNotContains(response, self.PENDIENTE)
        self.assertContains(response, '<p>Primer párrafo.</p>', html=True)
        self.assertNotContains(response, 'class="skeleton"')

    def test_un_alumno_no_ve_el_borrador(self):
        self.con_secciones()
        self.client.force_login(crear_usuario('alumno-borrador@test.com'))
        response = self.client.get(self.url)
        self.assertContains(response, self.PENDIENTE)
        self.assertNotContains(response, 'Primer párrafo')

    def test_el_html_del_cuerpo_se_escapa(self):
        LegalSection.objects.create(
            documento=self.documento, orden=1, titulo_es='<b>Título</b>',
            cuerpo_es='<script>alert(1)</script> y <a href="x">enlace</a>',
        )
        LegalDocument.objects.filter(pk=self.documento.pk).update(
            publicado=True, vigente_desde=date(2026, 12, 18),
        )
        response = self.client.get(self.url)
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertContains(response, '&lt;a href=&quot;x&quot;&gt;enlace&lt;/a&gt;')
        self.assertContains(response, '1. &lt;b&gt;Título&lt;/b&gt;')
        self.assertNotContains(response, '<script>alert(1)')
        self.assertNotContains(response, '<b>Título</b>')

    def test_las_pestanas_enlazan_bien_y_solo_la_actual_lleva_aria_current(self):
        response = self.client.get(reverse('legal', args=['terminos', 'espana']))
        html = response.content.decode()
        pestanas = re.findall(r'<a class="tab" href="([^"]+)"( aria-current="page")?[^>]*>([^<]+)</a>', html)
        self.assertEqual(
            pestanas,
            [
                ('/legal/privacidad/espana/', '', 'Privacidad'),
                ('/legal/terminos/espana/', ' aria-current="page"', 'Términos'),
                ('/legal/consentimiento/espana/', '', 'Consentimiento'),
                ('/legal/terminos/latam/', '', 'LATAM'),
                ('/legal/terminos/espana/', ' aria-current="page"', 'España'),
            ],
        )
        self.assertNotIn('aria-pressed', html.split('legal-controls')[1].split('legal-layout')[0])


class PieLegalTests(TestCase):
    """SPEC 05b · paso 5: grupo "Legal" y selector de ámbito en el pie."""

    PAGINAS = ('/', '/accounts/login/', '/legal/terminos/latam/')

    def pie(self, url, **cabeceras):
        html = self.client.get(url, **cabeceras).content.decode()
        return html[html.index('<footer class="site-footer">'):]

    def assertEnlacesDelAmbito(self, pie, ambito):
        # Etiquetas cortas de la maqueta (renderFooter: privacy, terms, consent).
        for documento, nombre in (
            ('privacidad', 'Privacidad'),
            ('terminos', 'Términos'),
            ('consentimiento', 'Consentimiento'),
        ):
            self.assertIn(f'<li><a href="/legal/{documento}/{ambito}/">{nombre}</a></li>', pie)

    def test_el_pie_tiene_los_enlaces_del_ambito_vigente(self):
        casos = [
            ({'HTTP_ACCEPT_LANGUAGE': 'es-MX'}, None, 'latam'),
            ({'HTTP_ACCEPT_LANGUAGE': 'es-ES'}, None, 'espana'),
            ({'HTTP_ACCEPT_LANGUAGE': 'es-ES'}, 'latam', 'latam'),
            ({'HTTP_ACCEPT_LANGUAGE': 'es-MX'}, 'espana', 'espana'),
        ]
        for url in self.PAGINAS:
            for cabeceras, cookie, ambito in casos:
                with self.subTest(url=url, cabeceras=cabeceras, cookie=cookie):
                    self.client.cookies.clear()
                    if cookie:
                        self.client.cookies['ambito_legal'] = cookie
                    pie = self.pie(url, **cabeceras)
                    self.assertIn('<h2 class="footer-title">Legal</h2>', pie)
                    self.assertEnlacesDelAmbito(pie, ambito)
                    self.assertIn('<li><a href="/preguntas-frecuentes/">Preguntas frecuentes</a></li>', pie)

    def test_el_selector_marca_el_ambito_vigente_y_vuelve_a_la_pagina(self):
        for url in self.PAGINAS:
            for ambito, otro in (('latam', 'espana'), ('espana', 'latam')):
                with self.subTest(url=url, ambito=ambito):
                    self.client.cookies['ambito_legal'] = ambito
                    pie = self.pie(url)
                    self.assertIn('<form method="post" action="/legal/ambito/">', pie)
                    self.assertIn('name="csrfmiddlewaretoken"', pie)
                    self.assertIn(f'<input type="hidden" name="next" value="{url}">', pie)
                    self.assertIn('<label class="footer-label" for="footer-ambito">Ámbito legal</label>', pie)
                    self.assertIn('data-scope-select', pie)
                    self.assertIn(f'<option value="{ambito}" selected>', pie)
                    self.assertNotIn(f'<option value="{otro}" selected>', pie)
                    self.assertIn('<noscript><button class="btn btn--outline" type="submit"', pie)

    def test_el_next_conserva_la_consulta(self):
        pie = self.pie('/accounts/login/?next=/curso/')
        self.assertIn('name="next" value="/accounts/login/?next=/curso/"', pie)

    def test_el_selector_cambia_los_enlaces_sin_js(self):
        self.client.get('/accounts/login/', HTTP_ACCEPT_LANGUAGE='es-MX')
        response = self.client.post('/legal/ambito/', {'ambito': 'espana', 'next': '/accounts/login/'})
        self.assertRedirects(response, '/accounts/login/', fetch_redirect_response=False)
        self.assertEnlacesDelAmbito(self.pie('/accounts/login/', HTTP_ACCEPT_LANGUAGE='es-MX'), 'espana')


class PaginasDeErrorTests(TestCase):
    """SPEC 11 · paso 7: páginas de error 400, 403, 403 (CSRF), 404 y 500. Los tests corren con DEBUG=False."""

    def peticion(self, url='/algo/'):
        request = RequestFactory().get(url)
        request.user = AnonymousUser()
        return request

    def assertPantalla05(self, html, codigo, titulo, texto):
        self.assertIn('<section class="denied finale on-dark" aria-labelledby="error-title">', html)
        self.assertIn(f'<p class="eyebrow" style="margin:0">Error {codigo}</p>', html)
        self.assertIn(f'<h1 id="error-title" class="display display--l">{titulo}</h1>', html)
        self.assertIn(f'<p class="lead">{texto}</p>', html)
        self.assertIn('<a class="btn btn--light" href="/">Ir al inicio</a>', html)

    def test_una_url_inexistente_responde_404_con_la_cabecera_de_la_plataforma(self):
        response = self.client.get('/no-existe/')
        self.assertEqual(response.status_code, 404)
        html = response.content.decode()
        self.assertPantalla05(html, '404', 'Página no encontrada', 'La dirección no existe o ya no está disponible.')
        self.assertIn('<a class="btn btn--outline-light" href="/contacto/">Contacto</a>', html)
        self.assertIn('<header class="site-header site-header--dark on-dark">', html)
        self.assertIn('<footer class="site-footer">', html)
        self.assertIn('<title>Página no encontrada · Suma Claridad</title>', html)
        self.assertNotIn('Not Found', html)

    def test_permission_denied_muestra_su_plantilla(self):
        from django.core.exceptions import PermissionDenied
        from django.views.defaults import permission_denied
        response = permission_denied(self.peticion(), PermissionDenied('motivo interno'))
        self.assertEqual(response.status_code, 403)
        html = response.content.decode()
        self.assertPantalla05(html, '403', 'Acceso no disponible', 'No tienes permiso para ver esta página.')
        self.assertIn('<header class="site-header site-header--dark on-dark">', html)
        self.assertNotIn('motivo interno', html)

    def test_bad_request_muestra_su_plantilla(self):
        from django.views.defaults import bad_request
        response = bad_request(self.peticion(), Exception('detalle'))
        self.assertEqual(response.status_code, 400)
        self.assertPantalla05(
            response.content.decode(), '400', 'Solicitud no válida',
            'No pudimos procesar esta solicitud. Vuelve a intentarlo desde el inicio.',
        )

    def test_la_500_se_muestra_sin_contexto_ni_consultas(self):
        from django.template.loader import render_to_string
        with self.assertNumQueries(0):
            html = render_to_string('500.html')
        self.assertIn('<p class="eyebrow" style="margin:0">Error 500</p>', html)
        self.assertIn('<h1 id="error-title" class="display display--l">Algo ha fallado</h1>', html)
        self.assertIn('Hemos tenido un problema. Inténtalo de nuevo en unos minutos.', html)
        self.assertIn('<a class="btn btn--light" href="/">Ir al inicio</a>', html)
        self.assertIn('href="/static/css/styles.css"', html)
        self.assertIn('<section class="denied finale on-dark"', html)

    def test_la_500_con_el_manejador_de_django(self):
        from django.views.defaults import server_error
        with self.assertNumQueries(0):
            response = server_error(self.peticion())
        self.assertEqual(response.status_code, 500)
        self.assertIn('Algo ha fallado', response.content.decode())

    def test_un_post_sin_token_csrf_muestra_la_pagina_caducada_sin_consultas(self):
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        with self.assertNumQueries(0):
            response = client.post('/contacto/', {'nombre': 'Ana'})
        self.assertEqual(response.status_code, 403)
        html = response.content.decode()
        self.assertIn('<h1 id="error-title" class="display display--l">La página ha caducado</h1>', html)
        self.assertIn('Vuelve a la página anterior, recárgala y envíalo de nuevo.', html)
        self.assertIn('<a class="btn btn--light" href="/">Ir al inicio</a>', html)
        self.assertIn('<a class="btn btn--outline-light" href="/contacto/">Contacto</a>', html)
        self.assertIn('<section class="denied finale on-dark"', html)
        # Ni la página de Django ni el motivo técnico.
        self.assertNotIn('CSRF verification failed', html)
        self.assertNotIn('CSRF cookie not set', html)
