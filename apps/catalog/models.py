from django.core.exceptions import ValidationError
from django.db import models, transaction

from core.soft_delete import SoftDeleteModel


VIDEO_YA_PUBLICADO = (
    'Este módulo ya tiene un vídeo publicado («{titulo}»). '
    'Desactívalo primero si quieres publicar este.'
)


class TranslatableMixin:
    """Elige campo *_es / *_en con fallback a español."""

    def pick(self, field_base, lang='es'):
        lang = lang if lang in ('es', 'en') else 'es'
        value = getattr(self, f'{field_base}_{lang}', None) or ''
        if not value and lang != 'es':
            value = getattr(self, f'{field_base}_es', None) or ''
        return value


class Course(TranslatableMixin, SoftDeleteModel):
    slug = models.SlugField(
        help_text='Identificador en la URL. No cambia con el idioma.',
    )
    titulo_es = models.CharField(max_length=255)
    titulo_en = models.CharField(max_length=255, blank=True)
    descripcion_es = models.TextField(blank=True)
    descripcion_en = models.TextField(blank=True)
    is_published = models.BooleanField(
        default=True,
        help_text='Si está desmarcado, el alumno no lo ve en /curso/.',
    )
    image = models.ImageField(
        upload_to='public/courses/',
        blank=True,
        help_text='Imagen de la tarjeta del curso y de la portada de curso completado.',
    )

    class Meta:
        ordering = ['titulo_es']
        constraints = [
            models.UniqueConstraint(
                fields=['slug'],
                condition=models.Q(deleted_at__isnull=True),
                name='unique_alive_course_slug',
            ),
        ]

    def _despues_de_eliminar(self):
        from apps.pages.models import HomePage
        HomePage.objects.filter(curso_destacado_id=self.pk).update(curso_destacado=None)

    def __str__(self):
        return self.titulo_es

    def localized_titulo(self, lang='es'):
        return self.pick('titulo', lang)

    def localized_descripcion(self, lang='es'):
        return self.pick('descripcion', lang)


class Module(TranslatableMixin, SoftDeleteModel):
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='modules',
    )
    slug = models.SlugField(
        help_text='Único dentro del curso, no a nivel global.',
    )
    order = models.PositiveSmallIntegerField(
        default=1,
        help_text='Solo define el orden de visualización. No bloquea módulos.',
    )
    titulo_es = models.CharField(max_length=255)
    titulo_en = models.CharField(max_length=255, blank=True)
    intro_es = models.TextField(blank=True)
    intro_en = models.TextField(blank=True)
    resumen_es = models.CharField(
        max_length=160,
        blank=True,
        help_text='Frase pública del módulo en la página de inicio. Vacío = resumen común.',
    )
    resumen_en = models.CharField(max_length=160, blank=True)
    is_published = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['course', 'slug'],
                condition=models.Q(deleted_at__isnull=True),
                name='unique_module_slug_per_course',
            ),
        ]

    def __str__(self):
        return f'{self.course.slug} / {self.titulo_es}'

    def localized_titulo(self, lang='es'):
        return self.pick('titulo', lang)

    def localized_intro(self, lang='es'):
        return self.pick('intro', lang)

    def localized_resumen(self, lang='es'):
        return self.pick('resumen', lang)

    def _despues_de_eliminar(self):
        # SPEC 09: al eliminar un módulo publicado, los alumnos vigentes que ya
        # tienen aprobados los demás publicados reciben su certificado.
        if not self.is_published:
            return
        from apps.enrollment.models import emitir_certificados_del_curso
        course_id = self.course_id
        transaction.on_commit(lambda: emitir_certificados_del_curso(course_id))


class Resource(TranslatableMixin, SoftDeleteModel):
    class Tipo(models.TextChoices):
        TEXTO = 'texto', 'Texto'
        VIDEO = 'video', 'Vídeo'
        PDF = 'pdf', 'PDF'

    module = models.ForeignKey(
        Module,
        on_delete=models.CASCADE,
        related_name='resources',
    )
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    order = models.PositiveSmallIntegerField(default=1)
    titulo_es = models.CharField(max_length=255)
    titulo_en = models.CharField(max_length=255, blank=True)
    texto_es = models.TextField(blank=True)
    texto_en = models.TextField(blank=True)
    video_ref = models.CharField(
        max_length=255,
        blank=True,
        help_text='Video ID de Bunny Stream (UUID). Vacío o pending:// = sin player.',
    )
    pdf_ref = models.CharField(
        max_length=255,
        blank=True,
        help_text='Key S3 del PDF base, p. ej. pdfs/jefes-a-punto/bienvenida/guia-1.pdf',
    )
    is_published = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f'{self.get_tipo_display()}: {self.titulo_es}'

    def localized_titulo(self, lang='es'):
        return self.pick('titulo', lang)

    def localized_texto(self, lang='es'):
        return self.pick('texto', lang)

    def is_published_video(self):
        return self.tipo == self.Tipo.VIDEO and self.is_published

    def was_published_video(self):
        """True si en la base de datos ya es un vídeo publicado."""
        if not self.pk:
            return False
        return Resource.objects.filter(
            pk=self.pk, tipo=self.Tipo.VIDEO, is_published=True,
        ).exists()

    def clean(self):
        super().clean()
        # En el inline del módulo valida el formset, que ve todas las filas a la vez.
        if getattr(self, '_video_rule_in_formset', False):
            return
        # Solo se valida al publicar: un vídeo ya publicado puede editarse aunque
        # existan duplicados anteriores a esta regla.
        if not self.is_published_video() or not self.module_id or self.was_published_video():
            return
        current = Resource.objects.filter(
            module_id=self.module_id, tipo=self.Tipo.VIDEO, is_published=True,
        ).exclude(pk=self.pk).first()
        if current:
            raise ValidationError({
                'is_published': VIDEO_YA_PUBLICADO.format(titulo=current.titulo_es),
            })