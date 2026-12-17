from datetime import datetime, timedelta, timezone as dt_timezone

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages import get_messages
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Course
from apps.enrollment.models import Certificate, Enrollment

from .models import Review, ReviewSettings
from .services import (
    aviso_sin_permiso,
    nombre_publico,
    puede_enviar,
    puede_opinar,
    ultima_opinion,
)

User = get_user_model()


def crear_usuario(email='alum@test.com', **extra):
    return User.objects.create_user(
        email=email,
        password='Secreta123!',
        name=extra.pop('name', 'Alumno'),
        phone='3001234567',
        position='Jefe',
        **extra,
    )


TEXTO = 'El módulo de delegación me ayudó a repartir mejor las tareas.'


class ReviewModelTests(TestCase):
    def setUp(self):
        self.user = crear_usuario()

    def test_una_opinion_nueva_nace_pendiente(self):
        review = Review.objects.create(user=self.user, texto=TEXTO)
        self.assertEqual(review.estado, Review.Estado.PENDIENTE)
        self.assertIsNone(review.revisada_por)
        self.assertIsNone(review.revisada_en)

    def test_pendientes_y_aprobadas_filtran_por_estado(self):
        pendiente = Review.objects.create(user=self.user, texto=TEXTO)
        aprobada = Review.objects.create(user=self.user, texto=TEXTO, estado=Review.Estado.APROBADA)
        rechazada = Review.objects.create(user=self.user, texto=TEXTO, estado=Review.Estado.RECHAZADA)

        self.assertEqual(list(Review.objects.pendientes()), [pendiente])
        self.assertEqual(list(Review.objects.aprobadas()), [aprobada])
        self.assertNotIn(rechazada, Review.objects.pendientes())
        self.assertNotIn(rechazada, Review.objects.aprobadas())


class ReviewSettingsTests(TestCase):
    def test_load_crea_el_registro_con_matricula_activada(self):
        self.assertFalse(ReviewSettings.objects.exists())
        config = ReviewSettings.load()
        self.assertEqual(config.pk, 1)
        self.assertEqual(
            config.quien_puede_opinar,
            ReviewSettings.QuienPuedeOpinar.MATRICULA_ACTIVADA,
        )

    def test_load_devuelve_siempre_el_mismo_registro(self):
        primero = ReviewSettings.load()
        primero.quien_puede_opinar = ReviewSettings.QuienPuedeOpinar.REGISTRADOS
        primero.save()

        segundo = ReviewSettings.load()
        self.assertEqual(segundo.pk, primero.pk)
        self.assertEqual(segundo.quien_puede_opinar, ReviewSettings.QuienPuedeOpinar.REGISTRADOS)
        self.assertEqual(ReviewSettings.objects.count(), 1)


Nivel = ReviewSettings.QuienPuedeOpinar


def fijar_nivel(nivel):
    config = ReviewSettings.load()
    config.quien_puede_opinar = nivel
    config.save()


class PuedeOpinarTests(TestCase):
    """Cada nivel de la configuración contra cada situación de matrícula."""

    @classmethod
    def setUpTestData(cls):
        cls.course = Course.objects.create(titulo_es='Curso', slug='curso')
        cls.sin_matricula = crear_usuario('sin-matricula@test.com')

        cls.sin_activar = crear_usuario('sin-activar@test.com')
        Enrollment.objects.create(user=cls.sin_activar, course=cls.course)

        cls.vigente = crear_usuario('vigente@test.com')
        cls._matricula_activada(cls.vigente)

        cls.caducada = crear_usuario('caducada@test.com')
        cls._caducar(cls._matricula_activada(cls.caducada))

        cls.desactivada = crear_usuario('desactivada@test.com')
        cls._matricula_activada(cls.desactivada).deactivate()

        # Con certificado y acceso ya caducado: terminó el curso, pero no está vigente.
        cls.certificado = crear_usuario('certificado@test.com')
        matricula = cls._matricula_activada(cls.certificado)
        cls._caducar(matricula)
        Certificate.objects.create(
            enrollment=matricula,
            idioma='es',
            codigo='abc123',
            generado_en=timezone.now(),
            s3_key='certificados/abc123.pdf',
        )

    @classmethod
    def _matricula_activada(cls, user):
        matricula = Enrollment.objects.create(user=user, course=cls.course)
        matricula.activate()
        return matricula

    @staticmethod
    def _caducar(matricula):
        Enrollment.objects.filter(pk=matricula.pk).update(
            expiration_date=timezone.now() - timedelta(days=1),
        )

    def assertPuedenOpinar(self, nivel, esperados):
        fijar_nivel(nivel)
        for nombre in (
            'sin_matricula', 'sin_activar', 'vigente', 'caducada', 'desactivada', 'certificado',
        ):
            with self.subTest(nivel=nivel, usuario=nombre):
                self.assertIs(puede_opinar(getattr(self, nombre)), nombre in esperados)

    def test_registrados(self):
        self.assertPuedenOpinar(Nivel.REGISTRADOS, {
            'sin_matricula', 'sin_activar', 'vigente', 'caducada', 'desactivada', 'certificado',
        })

    def test_matricula_activada(self):
        self.assertPuedenOpinar(
            Nivel.MATRICULA_ACTIVADA, {'vigente', 'caducada', 'certificado'},
        )

    def test_matricula_vigente(self):
        self.assertPuedenOpinar(Nivel.MATRICULA_VIGENTE, {'vigente'})

    def test_curso_terminado(self):
        self.assertPuedenOpinar(Nivel.CURSO_TERMINADO, {'certificado'})

    def test_un_anonimo_nunca_puede_opinar(self):
        fijar_nivel(Nivel.REGISTRADOS)
        self.assertFalse(puede_opinar(AnonymousUser()))

    def test_aviso_sin_permiso_segun_el_nivel(self):
        avisos = {
            Nivel.REGISTRADOS: '',
            Nivel.MATRICULA_ACTIVADA: 'Podrás dejar tu opinión cuando tengas acceso al curso.',
            Nivel.MATRICULA_VIGENTE:
                'Podrás dejar tu opinión mientras tengas acceso vigente al curso.',
            Nivel.CURSO_TERMINADO:
                'Podrás dejar tu opinión cuando completes el curso y recibas tu certificado.',
        }
        for nivel, texto in avisos.items():
            with self.subTest(nivel=nivel):
                fijar_nivel(nivel)
                self.assertEqual(aviso_sin_permiso(), texto)


class PuedeEnviarTests(TestCase):
    def setUp(self):
        fijar_nivel(Nivel.REGISTRADOS)
        self.user = crear_usuario()

    def test_sin_opiniones_puede_enviar(self):
        self.assertIsNone(ultima_opinion(self.user))
        self.assertTrue(puede_enviar(self.user))

    def test_con_una_pendiente_no_puede_enviar(self):
        Review.objects.create(user=self.user, texto=TEXTO, estado=Review.Estado.APROBADA)
        pendiente = Review.objects.create(user=self.user, texto=TEXTO)
        self.assertEqual(ultima_opinion(self.user), pendiente)
        self.assertFalse(puede_enviar(self.user))

    def test_con_la_ultima_aprobada_o_rechazada_puede_enviar(self):
        for estado in (Review.Estado.APROBADA, Review.Estado.RECHAZADA):
            with self.subTest(estado=estado):
                Review.objects.create(user=self.user, texto=TEXTO, estado=estado)
                self.assertTrue(puede_enviar(self.user))

    def test_la_pendiente_de_otro_usuario_no_afecta(self):
        Review.objects.create(user=crear_usuario('otro@test.com'), texto=TEXTO)
        self.assertIsNone(ultima_opinion(self.user))
        self.assertTrue(puede_enviar(self.user))

    def test_sin_permiso_no_puede_enviar(self):
        fijar_nivel(Nivel.MATRICULA_ACTIVADA)
        self.assertFalse(puede_enviar(self.user))


class ParaHomeTests(TestCase):
    def setUp(self):
        self.ahora = timezone.now()
        self.ana = crear_usuario('ana@test.com')
        self.luz = crear_usuario('luz@test.com')

    def crear(self, user, estado=Review.Estado.APROBADA, creada=0, revisada=0):
        """`creada` y `revisada`: hace cuántos días."""
        review = Review.objects.create(user=user, texto=TEXTO, estado=estado)
        Review.objects.filter(pk=review.pk).update(
            creada_en=self.ahora - timedelta(days=creada),
            revisada_en=self.ahora - timedelta(days=revisada),
        )
        return review

    def test_una_por_usuario_la_ultima_aprobada_por_fecha_de_creacion(self):
        # La antigua se revisó después: manda creada_en, no revisada_en ni el pk.
        reciente = self.crear(self.ana, creada=2, revisada=2)
        self.crear(self.ana, creada=9, revisada=1)
        self.assertEqual(list(Review.objects.para_home()), [reciente])

    def test_una_pendiente_o_rechazada_posterior_no_oculta_la_aprobada(self):
        aprobada = self.crear(self.ana, creada=5)
        self.crear(self.ana, Review.Estado.RECHAZADA, creada=3)
        self.crear(self.ana, Review.Estado.PENDIENTE, creada=1)
        self.assertEqual(list(Review.objects.para_home()), [aprobada])

    def test_no_incluye_pendientes_rechazadas_ni_usuarios_inactivos(self):
        self.crear(self.ana, Review.Estado.PENDIENTE)
        self.crear(self.luz, Review.Estado.RECHAZADA)
        self.crear(crear_usuario('baja@test.com', is_active=False))
        self.assertFalse(Review.objects.para_home().exists())

    def test_ordena_de_la_revision_mas_reciente_a_la_mas_antigua(self):
        de_ana = self.crear(self.ana, creada=1, revisada=4)
        de_luz = self.crear(self.luz, creada=8, revisada=2)
        self.assertEqual(list(Review.objects.para_home()), [de_luz, de_ana])


class ReviewAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            email='admin@test.com',
            password='Secreta123!',
            name='Admin',
            phone='3000000000',
            position='Admin',
        )
        self.user = crear_usuario()
        self.review = Review.objects.create(user=self.user, texto=TEXTO)
        self.lista_url = reverse('admin:reviews_review_changelist')
        self.detalle_url = reverse('admin:reviews_review_change', args=[self.review.pk])
        self.client.force_login(self.admin)

    def ejecutar(self, accion, *reviews):
        return self.client.post(
            self.lista_url,
            {'action': accion, '_selected_action': [r.pk for r in reviews]},
            follow=True,
        )

    def test_las_acciones_cambian_el_estado_y_guardan_quien_y_cuando(self):
        for accion, estado in (
            ('aprobar', Review.Estado.APROBADA),
            ('rechazar', Review.Estado.RECHAZADA),
        ):
            with self.subTest(accion=accion):
                una = Review.objects.create(user=self.user, texto=TEXTO)
                otra = Review.objects.create(user=self.user, texto=TEXTO)
                antes = timezone.now()
                response = self.ejecutar(accion, una, otra)
                self.assertContains(response, '2 opinión(es)')
                for review in (una, otra):
                    review.refresh_from_db()
                    self.assertEqual(review.estado, estado)
                    self.assertEqual(review.revisada_por, self.admin)
                    self.assertGreaterEqual(review.revisada_en, antes)

    def test_aprobar_una_ya_aprobada_conserva_su_revision(self):
        otro_admin = crear_usuario('otro-admin@test.com')
        cuando = timezone.now() - timedelta(days=3)
        Review.objects.filter(pk=self.review.pk).update(
            estado=Review.Estado.APROBADA, revisada_por=otro_admin, revisada_en=cuando,
        )
        self.ejecutar('aprobar', self.review)
        self.review.refresh_from_db()
        self.assertEqual(self.review.revisada_por, otro_admin)
        self.assertEqual(self.review.revisada_en, cuando)

    def test_el_formulario_guarda_quien_y_cuando_y_no_edita_texto_ni_autor(self):
        otro = crear_usuario('otro@test.com')
        response = self.client.post(self.detalle_url, {
            'estado': Review.Estado.APROBADA,
            'texto': 'Texto cambiado por el admin.',
            'user': otro.pk,
        })
        self.assertRedirects(response, self.lista_url)
        self.review.refresh_from_db()
        self.assertEqual(self.review.estado, Review.Estado.APROBADA)
        self.assertEqual(self.review.revisada_por, self.admin)
        self.assertIsNotNone(self.review.revisada_en)
        self.assertEqual(self.review.texto, TEXTO)
        self.assertEqual(self.review.user, self.user)

    def test_guardar_sin_cambiar_el_estado_no_registra_revision(self):
        self.client.post(self.detalle_url, {'estado': Review.Estado.PENDIENTE})
        self.review.refresh_from_db()
        self.assertIsNone(self.review.revisada_por)
        self.assertIsNone(self.review.revisada_en)

    def test_la_lista_filtra_busca_y_recorta_el_texto(self):
        larga = Review.objects.create(
            user=crear_usuario('larga@test.com'), texto='a' * 200, estado=Review.Estado.APROBADA,
        )
        response = self.client.get(self.lista_url, {'estado__exact': 'aprobada'})
        self.assertEqual(list(response.context['cl'].queryset), [larga])
        self.assertContains(response, 'a' * 59 + '…')
        self.assertNotContains(response, 'a' * 60)

        response = self.client.get(self.lista_url, {'q': 'alum@test.com'})
        self.assertEqual(list(response.context['cl'].queryset), [self.review])

    def test_no_se_pueden_anadir_opiniones(self):
        url = reverse('admin:reviews_review_add')
        self.assertNotContains(self.client.get(self.lista_url), url)
        self.assertEqual(self.client.get(url).status_code, 403)


class ReviewSettingsAdminTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser(
            email='admin@test.com',
            password='Secreta123!',
            name='Admin',
            phone='3000000000',
            position='Admin',
        ))
        self.add_url = reverse('admin:reviews_reviewsettings_add')

    def test_no_se_puede_crear_un_segundo_registro_ni_borrar_el_existente(self):
        config = ReviewSettings.load()
        self.assertEqual(self.client.get(self.add_url).status_code, 403)
        borrar = reverse('admin:reviews_reviewsettings_delete', args=[config.pk])
        self.assertEqual(self.client.post(borrar, {'post': 'yes'}).status_code, 403)
        self.assertEqual(ReviewSettings.objects.count(), 1)

    def test_crearlo_desde_el_admin_guarda_el_registro_que_lee_load(self):
        # Avanza la secuencia: sin fijar pk=1, el alta crearía otro registro.
        ReviewSettings.objects.create().delete()
        self.client.post(self.add_url, {'quien_puede_opinar': Nivel.CURSO_TERMINADO})
        self.assertEqual(ReviewSettings.load().quien_puede_opinar, Nivel.CURSO_TERMINADO)
        self.assertEqual(ReviewSettings.objects.count(), 1)

    def test_cambiar_el_nivel_se_aplica_al_momento(self):
        user = crear_usuario()
        config = ReviewSettings.load()
        self.assertFalse(puede_opinar(user))
        self.client.post(
            reverse('admin:reviews_reviewsettings_change', args=[config.pk]),
            {'quien_puede_opinar': Nivel.REGISTRADOS},
        )
        self.assertTrue(puede_opinar(user))


class OpinionViewTests(TestCase):
    def setUp(self):
        fijar_nivel(Nivel.REGISTRADOS)
        self.user = crear_usuario()
        self.url = reverse('reviews:opinion')
        self.perfil_url = reverse('accounts:profile') + '#opinion'
        self.client.force_login(self.user)

    def assertAvisos(self, response, *esperados):
        avisos = [(m.level_tag, str(m)) for m in get_messages(response.wsgi_request)]
        self.assertEqual(avisos, list(esperados))

    def test_url(self):
        self.assertEqual(self.url, '/accounts/opinion/')

    def test_un_anonimo_va_al_login(self):
        self.client.logout()
        for metodo in (self.client.get, self.client.post):
            response = metodo(self.url)
            self.assertRedirects(response, f"{reverse('accounts:login')}?next={self.url}")
        self.assertFalse(Review.objects.exists())

    def test_sin_permiso_y_sin_opiniones_va_al_perfil_con_el_aviso(self):
        fijar_nivel(Nivel.MATRICULA_ACTIVADA)
        response = self.client.get(self.url)
        self.assertRedirects(response, self.perfil_url, fetch_redirect_response=False)
        self.assertAvisos(
            response, ('info', 'Podrás dejar tu opinión cuando tengas acceso al curso.'),
        )

    def test_sin_permiso_pero_con_una_opinion_previa_ve_la_pantalla(self):
        Review.objects.create(user=self.user, texto=TEXTO, estado=Review.Estado.APROBADA)
        fijar_nivel(Nivel.MATRICULA_ACTIVADA)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['opinion_estado'], 'publicada')
        self.assertFalse(response.context['puede_enviar'])
        self.assertEqual(
            response.context['aviso_sin_permiso'],
            'Podrás dejar tu opinión cuando tengas acceso al curso.',
        )

    def test_un_post_valido_crea_una_pendiente_del_usuario(self):
        response = self.client.post(self.url, {
            'texto': f'  {TEXTO}  ',
            'estado': Review.Estado.APROBADA,  # el alumno no puede aprobarse a sí mismo
        })
        self.assertRedirects(response, self.url, fetch_redirect_response=False)
        self.assertAvisos(response, (
            'success', 'Recibimos tu opinión. El equipo la revisará antes de publicarla.',
        ))
        review = Review.objects.get()
        self.assertEqual(review.user, self.user)
        self.assertEqual(review.texto, TEXTO)
        self.assertEqual(review.estado, Review.Estado.PENDIENTE)

    def test_un_segundo_post_con_una_pendiente_no_crea_otra(self):
        Review.objects.create(user=self.user, texto=TEXTO)
        response = self.client.post(self.url, {'texto': TEXTO})
        self.assertRedirects(response, self.url, fetch_redirect_response=False)
        self.assertAvisos(response, ('error', 'Ya tienes una opinión en revisión.'))
        self.assertEqual(Review.objects.count(), 1)

    def test_un_post_sin_permiso_no_guarda_y_avisa_una_sola_vez(self):
        fijar_nivel(Nivel.MATRICULA_ACTIVADA)
        response = self.client.post(self.url, {'texto': TEXTO})
        self.assertRedirects(response, self.perfil_url, fetch_redirect_response=False)
        self.assertAvisos(
            response, ('error', 'Podrás dejar tu opinión cuando tengas acceso al curso.'),
        )
        self.assertFalse(Review.objects.exists())

    def test_textos_no_validos_muestran_su_error_y_no_se_guardan(self):
        casos = {
            '   ': 'Escribe tu opinión antes de enviarla.',
            f"   {'a' * 19}   ": 'Tu opinión debe tener al menos 20 caracteres.',
            'a' * 601: 'Tu opinión no puede pasar de 600 caracteres.',
        }
        for texto, error in casos.items():
            with self.subTest(error=error):
                response = self.client.post(self.url, {'texto': texto})
                self.assertFormError(response.context['form'], 'texto', error)
                self.assertContains(response, error)
        self.assertFalse(Review.objects.exists())

    def test_los_limites_son_validos_y_un_salto_de_linea_cuenta_como_uno(self):
        for texto in ('a' * 20, 'a' * 300 + '\r\n' + 'a' * 299):
            with self.subTest(largo=len(texto)):
                Review.objects.all().delete()
                self.client.post(self.url, {'texto': texto})
                self.assertEqual(Review.objects.get().texto, texto.replace('\r\n', '\n'))


class OpinionPlantillaTests(TestCase):
    EN_REVISION = '<span class="badge badge--en-revision">En revisión</span>'
    PUBLICADA = '<span class="badge badge--publicada">Publicada</span>'
    ENVIAR = '<button class="btn btn--primary btn--block" type="submit">Enviar opinión</button>'
    ENVIAR_DESHABILITADO = '<button class="btn btn--block" type="button" disabled>Enviar opinión</button>'
    NOTA = 'Podrás enviar otra opinión cuando el equipo revise la que está pendiente.'

    def setUp(self):
        fijar_nivel(Nivel.REGISTRADOS)
        self.user = crear_usuario()
        self.url = reverse('reviews:opinion')
        self.client.force_login(self.user)

    def ver(self, estado=None):
        if estado:
            review = Review.objects.create(user=self.user, texto=TEXTO, estado=estado)
            # Mediodía UTC: el mismo día en cualquier zona horaria de América o Europa.
            Review.objects.filter(pk=review.pk).update(
                creada_en=datetime(2026, 11, 8, 12, tzinfo=dt_timezone.utc),
                revisada_en=datetime(2026, 11, 10, 12, tzinfo=dt_timezone.utc),
            )
        return self.client.get(self.url)

    def test_no_enviada(self):
        response = self.ver()
        self.assertContains(response, '<title>Tu opinión · Suma Claridad</title>', html=True)
        self.assertContains(response, 'Aún no has enviado ninguna opinión.')
        self.assertContains(response, 'Escribe tu opinión</h2>')
        self.assertContains(response, self.ENVIAR, html=True)
        self.assertNotContains(response, 'class="badge')
        self.assertNotContains(response, '<blockquote>')

    def test_pendiente_deshabilita_el_formulario(self):
        response = self.ver(Review.Estado.PENDIENTE)
        self.assertContains(response, self.EN_REVISION, html=True)
        self.assertContains(response, f'<blockquote>{TEXTO}</blockquote>', html=True)
        self.assertContains(response, 'Enviada el 8 nov 2026. Pendiente de revisión.')
        self.assertContains(response, 'Nueva opinión</h2>')
        self.assertContains(response, self.NOTA)
        self.assertContains(response, self.ENVIAR_DESHABILITADO, html=True)
        self.assertNotContains(response, self.ENVIAR, html=True)
        self.assertIn(' disabled', str(response.context['form']['texto']))

    def test_publicada(self):
        response = self.ver(Review.Estado.APROBADA)
        self.assertContains(response, self.PUBLICADA, html=True)
        self.assertContains(response, 'Publicada en la página de inicio el 10 nov 2026.')
        self.assertContains(response, 'Nueva opinión</h2>')
        self.assertContains(response, self.ENVIAR, html=True)
        self.assertNotContains(response, self.NOTA)

    def test_rechazada_no_tiene_insignia(self):
        response = self.ver(Review.Estado.RECHAZADA)
        self.assertContains(response, 'El equipo revisó tu opinión y no se publicará.')
        self.assertContains(response, f'<blockquote>{TEXTO}</blockquote>', html=True)
        self.assertContains(response, self.ENVIAR, html=True)
        self.assertNotContains(response, 'class="badge')

    def test_sin_permiso_con_opinion_previa_ve_el_aviso_y_no_el_formulario(self):
        fijar_nivel(Nivel.MATRICULA_ACTIVADA)
        response = self.ver(Review.Estado.APROBADA)
        self.assertContains(response, TEXTO)
        self.assertContains(response, 'Podrás dejar tu opinión cuando tengas acceso al curso.')
        self.assertNotContains(response, 'id="opinion-form"')

    def test_el_texto_del_alumno_se_escapa(self):
        Review.objects.create(user=self.user, texto='<script>alert(1)</script> y más texto')
        response = self.client.get(self.url)
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertNotContains(response, '<script>alert(1)')

    def test_el_campo_enlaza_ayuda_contador_y_error(self):
        response = self.ver()
        self.assertContains(response, 'data-counter="id_texto_count"')
        self.assertContains(response, 'id="id_texto_count"')
        self.assertContains(response, 'aria-describedby="id_texto_helptext id_texto_count"')
        self.assertContains(
            response, 'data-msg-minlength="Tu opinión debe tener al menos 20 caracteres."',
        )
        response = self.client.post(self.url, {'texto': 'corto'})
        self.assertContains(
            response, 'aria-describedby="id_texto_helptext id_texto_error id_texto_count"',
        )

    def test_marca_mi_cuenta_en_la_cabecera(self):
        self.assertEqual(self.ver().context['nav_current'], 'cuenta')

    def test_los_avisos_tienen_boton_de_cerrar(self):
        response = self.client.post(self.url, {'texto': TEXTO}, follow=True)
        self.assertContains(response, 'sysmsg--success')
        self.assertContains(response, 'data-dismiss aria-label="Cerrar mensaje"')


class TarjetaOpinionPerfilTests(TestCase):
    AVISO = 'Podrás dejar tu opinión cuando tengas acceso al curso.'
    SIN_ENVIAR = 'Aún no has enviado ninguna opinión sobre el curso.'
    RECHAZADA = 'El equipo revisó tu opinión y no se publicará.'
    DEJAR = '<a class="btn btn--outline" href="/accounts/opinion/">Dejar una opinión</a>'
    VER = '<a class="btn btn--outline" href="/accounts/opinion/">Ver mi opinión</a>'

    def setUp(self):
        fijar_nivel(Nivel.REGISTRADOS)
        self.user = crear_usuario()
        self.client.force_login(self.user)

    def ver(self, estado=None):
        if estado:
            Review.objects.create(user=self.user, texto=TEXTO, estado=estado)
        response = self.client.get(reverse('accounts:profile'))
        self.assertContains(response, 'id="opinion"', count=1)
        return response

    def assertBoton(self, response, boton):
        """Solo aparece el botón indicado; con None, ninguno."""
        for otro in (self.DEJAR, self.VER):
            self.assertContains(response, otro, count=int(otro == boton), html=True)

    def test_no_enviada_con_permiso(self):
        response = self.ver()
        self.assertContains(response, self.SIN_ENVIAR)
        self.assertNotContains(response, 'badge--en-revision')
        self.assertNotContains(response, 'badge--publicada')
        self.assertBoton(response, self.DEJAR)

    def test_pendiente(self):
        response = self.ver(Review.Estado.PENDIENTE)
        self.assertContains(response, 'badge--en-revision')
        self.assertContains(
            response,
            'Tu opinión está pendiente de revisión. '
            'Se publicará en la página de inicio cuando el equipo la apruebe.',
        )
        self.assertBoton(response, self.VER)

    def test_publicada(self):
        response = self.ver(Review.Estado.APROBADA)
        self.assertContains(response, 'badge--publicada')
        self.assertContains(response, 'Tu opinión está publicada en la página de inicio.')
        self.assertBoton(response, self.VER)

    def test_publicada_sin_permiso_conserva_el_boton(self):
        fijar_nivel(Nivel.MATRICULA_ACTIVADA)
        self.assertBoton(self.ver(Review.Estado.APROBADA), self.VER)

    def test_rechazada_con_permiso(self):
        response = self.ver(Review.Estado.RECHAZADA)
        self.assertContains(response, self.RECHAZADA)
        self.assertNotContains(response, 'badge--publicada')
        self.assertNotContains(response, 'badge--en-revision')
        self.assertBoton(response, self.DEJAR)

    def test_rechazada_sin_permiso_muestra_el_aviso_en_lugar_del_boton(self):
        fijar_nivel(Nivel.MATRICULA_ACTIVADA)
        response = self.ver(Review.Estado.RECHAZADA)
        self.assertContains(response, self.RECHAZADA)
        self.assertContains(response, self.AVISO)
        self.assertBoton(response, None)

    def test_sin_permiso_y_sin_opiniones(self):
        fijar_nivel(Nivel.MATRICULA_ACTIVADA)
        response = self.ver()
        self.assertContains(response, self.AVISO)
        self.assertNotContains(response, self.SIN_ENVIAR)
        self.assertBoton(response, None)


class NombrePublicoTests(SimpleTestCase):
    """SPEC 05 · paso 4: firma de las opiniones en la Home."""

    def test_firma(self):
        casos = {
            'Ana Torres': 'Ana T.',
            'Ana María Torres': 'Ana M.',
            'Ana': 'Ana',
            '  Ana   Torres  ': 'Ana T.',
            'ana torres': 'Ana T.',
            'McCarthy león': 'McCarthy L.',
            'álvaro ávila': 'Álvaro Á.',
            '': '',
        }
        for nombre, firma in casos.items():
            with self.subTest(nombre=nombre):
                user = User(name=nombre, email='privado@test.com')
                self.assertEqual(nombre_publico(user), firma)
