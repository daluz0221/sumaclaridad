"""SPEC 14, paso 1: restaurar comprueba antes los conflictos con los registros activos."""
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from apps.catalog.models import (
    SLUG_DE_MODULO_EN_USO,
    VIDEO_YA_PUBLICADO,
    Course,
    Module,
    OperacionNoPermitida,
    Resource,
)
from apps.catalog.tests_soft_delete import caducar_matriculas, crear_usuario
from apps.enrollment.models import Enrollment, ModuleCompletion
from core.soft_delete_admin import RESTAURAR_CHOCA

User = get_user_model()


class RestaurarBase(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            email='admin@test.com', password='Secreta123!', name='Admin',
            phone='3000000000', position='Admin',
        )
        self.client.force_login(self.admin)
        self.course = Course.objects.create(slug='curso', titulo_es='Curso')
        self.module = Module.objects.create(
            course=self.course, slug='m1', order=1, titulo_es='Módulo uno',
        )
        # Para poder eliminar `self.module` con el curso publicado.
        self.base = Module.objects.create(
            course=self.course, slug='base', order=9, titulo_es='Base',
        )

    def restaurar(self, *objs):
        meta = objs[0]._meta
        return self.client.post(
            reverse(f'admin:{meta.app_label}_{meta.model_name}_changelist') + '?eliminado=si',
            {
                'action': 'restaurar_seleccionados',
                '_selected_action': [str(obj.pk) for obj in objs],
            },
            follow=True,
        )

    def assertEliminado(self, obj):
        self.assertIsNotNone(type(obj).all_objects.get(pk=obj.pk).deleted_at)

    def assertActivo(self, obj):
        self.assertIsNone(type(obj).all_objects.get(pk=obj.pk).deleted_at)

    def video(self, titulo, **extra):
        return Resource.objects.create(
            module=self.module, tipo=Resource.Tipo.VIDEO, titulo_es=titulo, **extra,
        )


class RestaurarUnicidadTests(RestaurarBase):
    def test_modulo_con_el_slug_en_uso_avisa_y_restaura_los_demas(self):
        libre = Module.objects.create(
            course=self.course, slug='libre', order=2, titulo_es='Libre',
        )
        self.module.delete()
        libre.delete()
        Module.objects.create(course=self.course, slug='m1', order=1, titulo_es='Nuevo')

        response = self.restaurar(self.module, libre)

        self.assertContains(
            response, SLUG_DE_MODULO_EN_USO.format(slug='m1', titulo='Módulo uno'),
        )
        self.assertEliminado(self.module)
        self.assertActivo(libre)

    def test_el_mismo_slug_en_otro_curso_no_choca(self):
        self.module.delete()
        otro = Course.objects.create(slug='otro', titulo_es='Otro')
        Module.objects.create(course=otro, slug='m1', order=1, titulo_es='Nuevo')
        Module.all_objects.get(pk=self.module.pk).restore()
        self.assertActivo(self.module)

    def test_matricula_repetida_avisa(self):
        user = crear_usuario()
        vieja = Enrollment.objects.create(user=user, course=self.course)
        vieja.delete()
        nueva = Enrollment.objects.create(user=user, course=self.course)

        response = self.restaurar(vieja)

        self.assertContains(response, 'ya hay otro activo con igual usuario y curso')
        self.assertEliminado(vieja)
        self.assertActivo(nueva)

    def test_avance_repetido_avisa(self):
        enrollment = Enrollment.objects.create(user=crear_usuario(), course=self.course)
        viejo = ModuleCompletion.objects.create(enrollment=enrollment, module=self.module)
        viejo.delete()
        nuevo = ModuleCompletion.objects.create(enrollment=enrollment, module=self.module)

        response = self.restaurar(viejo)

        self.assertContains(response, 'ya hay otro activo con igual matrícula y módulo')
        self.assertEliminado(viejo)
        self.assertActivo(nuevo)

    def test_un_integrity_error_se_muestra_como_mensaje(self):
        libre = Module.objects.create(
            course=self.course, slug='libre', order=2, titulo_es='Libre',
        )
        self.module.delete()
        libre.delete()
        Module.objects.create(course=self.course, slug='m1', order=1, titulo_es='Nuevo')

        # Sin la comprobación previa, es la base de datos quien rechaza el cambio.
        with patch.object(Module, 'conflictos_al_restaurar', return_value=[]):
            response = self.restaurar(self.module, libre)

        # La plantilla del admin pone en mayúscula la primera letra del mensaje.
        mensaje = RESTAURAR_CHOCA.format(registro=self.module)
        self.assertContains(response, mensaje[0].upper() + mensaje[1:])
        self.assertEliminado(self.module)
        self.assertActivo(libre)


class RestaurarCascadaTests(RestaurarBase):
    def test_si_choca_un_hijo_no_se_restaura_nada(self):
        recurso = Resource.objects.create(
            module=self.module, tipo=Resource.Tipo.TEXTO, titulo_es='Notas',
        )
        self.course.delete()
        # Un módulo activo con el mismo slug, creado con el curso ya eliminado.
        Module.objects.create(course=self.course, slug='m1', order=1, titulo_es='Nuevo')

        response = self.restaurar(self.course)

        self.assertContains(
            response, SLUG_DE_MODULO_EN_USO.format(slug='m1', titulo='Módulo uno'),
        )
        for obj in (self.course, self.module, self.base, recurso):
            self.assertEliminado(obj)

    def test_el_error_reune_todos_los_motivos(self):
        self.course.delete()
        for slug in ('m1', 'base'):
            Module.objects.create(course=self.course, slug=slug, titulo_es='Nuevo')
        with self.assertRaises(OperacionNoPermitida) as ctx:
            Course.all_objects.get(pk=self.course.pk).restore()
        self.assertIn('Módulo uno', str(ctx.exception))
        self.assertIn('Base', str(ctx.exception))

    def test_un_hijo_por_dos_caminos_vuelve_una_vez(self):
        """El avance cuelga de la matrícula y del módulo: la cascada del curso llega por los dos."""
        enrollment = Enrollment.objects.create(user=crear_usuario(), course=self.course)
        enrollment.activate()
        caducar_matriculas(self.course)
        self.course.delete()
        Course.all_objects.get(pk=self.course.pk).restore()
        self.assertEqual(ModuleCompletion.objects.filter(enrollment=enrollment).count(), 2)


class RestaurarVideoTests(RestaurarBase):
    def test_no_quedan_dos_videos_publicados(self):
        viejo = self.video('Viejo')
        viejo.delete()
        self.video('Actual')

        response = self.restaurar(viejo)

        self.assertContains(response, VIDEO_YA_PUBLICADO.format(titulo='Actual'))
        self.assertEliminado(viejo)

    def test_sin_publicar_se_restaura(self):
        viejo = self.video('Viejo', is_published=False)
        viejo.delete()
        self.video('Actual')
        self.restaurar(viejo)
        self.assertActivo(viejo)

    def test_se_restaura_si_el_otro_no_esta_publicado(self):
        viejo = self.video('Viejo')
        viejo.delete()
        self.video('Borrador', is_published=False)
        self.restaurar(viejo)
        self.assertActivo(viejo)

    def test_el_seed_avisa_y_no_crea_un_segundo_video(self):
        call_command('seed_suma_claridad', stdout=StringIO())
        module = Module.objects.get(course__slug='suma-claridad', slug='bienvenida')
        eliminado = module.resources.get(tipo=Resource.Tipo.VIDEO)
        eliminado.delete()
        actual = Resource.objects.create(
            module=module, tipo=Resource.Tipo.VIDEO, order=7, titulo_es='Vídeo del cliente',
        )

        salida = StringIO()
        call_command('seed_suma_claridad', stdout=salida)

        self.assertIn(VIDEO_YA_PUBLICADO.format(titulo='Vídeo del cliente'), salida.getvalue())
        self.assertIn('Seed OK', salida.getvalue())
        self.assertEqual(
            list(Resource.objects.filter(module=module, tipo=Resource.Tipo.VIDEO)), [actual],
        )
        self.assertEliminado(eliminado)
