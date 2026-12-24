from django.core.management.base import BaseCommand

from apps.catalog.models import Course, Module, Resource
from apps.pages.models import HomePage
from core.soft_delete import OperacionNoPermitida


def _restaurar_si_eliminado(modelo, **lookup):
    vivo = modelo.objects.filter(**lookup).first()
    if vivo is not None:
        return vivo
    eliminado = (
        modelo.all_objects
        .filter(**lookup, deleted_at__isnull=False)
        .order_by('-deleted_at', '-pk')
        .first()
    )
    if eliminado is not None:
        eliminado.restore()
        return eliminado
    return None


MODULES = [
    {
        'slug': 'bienvenida',
        'order': 1,
        'titulo_es': 'Bienvenida e introducción',
        'titulo_en': 'Welcome and introduction',
        'intro_es': 'STUB. Contenido pendiente del cliente. Módulo 1: panorama del curso.',
        'intro_en': 'STUB. Client content pending. Module 1 overview.',
    },
]


class Command(BaseCommand):
    help = (
        'Crea o actualiza el curso Suma Claridad con un módulo de ejemplo. '
        'No borra los módulos añadidos a mano.'
    )

    def handle(self, *args, **options):
        _restaurar_si_eliminado(Course, slug='suma-claridad')
        course, created = Course.objects.update_or_create(
            slug='suma-claridad',
            defaults={
                'titulo_es': 'Suma Claridad',
                'titulo_en': 'Suma Claridad',
                'descripcion_es': 'STUB. Curso virtual Suma Claridad. Contenido real pendiente del cliente.',
                'descripcion_en': 'STUB. Suma Claridad virtual course. Real content pending.',
                'is_published': True,
            },
        )
        verb = 'Creado' if created else 'Actualizado'
        self.stdout.write(f'{verb} curso {course.slug}')

        for data in MODULES:
            _restaurar_si_eliminado(Module, course=course, slug=data['slug'])
            module, _ = Module.objects.update_or_create(
                course=course,
                slug=data['slug'],
                defaults={
                    'order': data['order'],
                    'titulo_es': data['titulo_es'],
                    'titulo_en': data['titulo_en'],
                    'intro_es': data['intro_es'],
                    'intro_en': data['intro_en'],
                    'is_published': True,
                },
            )
            self._seed_resources(module)
            self.stdout.write(f'  Módulo {module.order}: {module.slug}')

        self._feature_on_home(course)
        self.stdout.write(self.style.SUCCESS('Seed OK'))

    def _feature_on_home(self, course):
        """Destaca el curso en la Home solo si el equipo aún no eligió otro."""
        home = HomePage.load()
        if home.curso_destacado_id is None:
            home.curso_destacado = course
            home.save(update_fields=['curso_destacado'])
            self.stdout.write(f'Curso destacado de la Home: {course.slug}')

    def _seed_resources(self, module):
        specs = [
            {
                'tipo': Resource.Tipo.VIDEO,
                'order': 1,
                'titulo_es': f'Vídeo principal — {module.titulo_es}',
                'titulo_en': f'Main video — {module.titulo_en}',
                'video_ref': f'pending://{module.slug}-video-1',
            },
            {
                'tipo': Resource.Tipo.TEXTO,
                'order': 2,
                'titulo_es': f'Notas del módulo — {module.titulo_es}',
                'titulo_en': f'Module notes — {module.titulo_en}',
                'texto_es': 'STUB. Texto de apoyo pendiente del cliente.',
                'texto_en': 'STUB. Support text pending.',
            },
            {
                'tipo': Resource.Tipo.PDF,
                'order': 3,
                'titulo_es': f'Guía PDF 1 — {module.titulo_es}',
                'titulo_en': f'PDF guide 1 — {module.titulo_en}',
                'pdf_ref': f'pending://{module.slug}-pdf-1',
            },
            {
                'tipo': Resource.Tipo.PDF,
                'order': 4,
                'titulo_es': f'Guía PDF 2 — {module.titulo_es}',
                'titulo_en': f'PDF guide 2 — {module.titulo_en}',
                'pdf_ref': f'pending://{module.slug}-pdf-2',
            },
        ]
        for spec in specs:
            lookup = {
                'module': module,
                'tipo': spec['tipo'],
                'order': spec['order'],
            }
            defaults = {
                'titulo_es': spec['titulo_es'],
                'titulo_en': spec.get('titulo_en', ''),
                'texto_es': spec.get('texto_es', ''),
                'texto_en': spec.get('texto_en', ''),
                'video_ref': spec.get('video_ref', ''),
                'pdf_ref': spec.get('pdf_ref', ''),
                'is_published': True,
            }
            try:
                _restaurar_si_eliminado(Resource, **lookup)
            except OperacionNoPermitida as error:
                # SPEC 14: sin restaurarlo ni crear otro en su lugar.
                self.stdout.write(self.style.WARNING(
                    f'  Recurso omitido «{spec["titulo_es"]}»: {error}'
                ))
                continue
            Resource.objects.update_or_create(**lookup, defaults=defaults)