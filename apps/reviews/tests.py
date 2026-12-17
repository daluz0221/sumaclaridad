from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import Review, ReviewSettings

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
