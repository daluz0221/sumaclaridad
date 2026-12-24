from django.core.exceptions import ValidationError
from django.db import models, transaction

from core.soft_delete import OperacionNoPermitida, SoftDeleteModel


VIDEO_YA_PUBLICADO = (
    'Este módulo ya tiene un vídeo publicado («{titulo}»). '
    'Desactívalo primero si quieres publicar este.'
)

# SPEC 09: reglas de publicación, borrado y restauración del curso.
CURSO_SIN_MODULOS = 'Un curso necesita al menos un módulo publicado para publicarse.'
ULTIMO_MODULO_PUBLICADO = (
    'Es el último módulo publicado de un curso publicado. Primero despublica el curso.'
)
CURSO_CON_MATRICULAS = (
    'El curso tiene {n} matrícula(s) vigente(s). No se puede despublicar ni eliminar '
    'hasta que caduquen o se desactiven.'
)
SLUG_EN_USO = 'Ya hay un curso activo con el slug «{slug}». Cámbialo antes de restaurar este.'
# SPEC 14
SLUG_DE_MODULO_EN_USO = (
    'Ya hay un módulo activo con el slug «{slug}» en este curso. '
    'Cámbialo antes de restaurar «{titulo}».'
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

    def matriculas_vigentes(self):
        """Número de matrículas vigentes del curso (Enrollment.objects.in_effect())."""
        if self.pk is None:
            return 0
        from apps.enrollment.models import Enrollment
        return Enrollment.objects.in_effect().filter(course_id=self.pk).count()

    def clean(self):
        super().clean()
        if self.is_published or self.pk is None:
            return
        estaba_publicado = Course.all_objects.filter(pk=self.pk, is_published=True).exists()
        if not estaba_publicado:
            return
        vigentes = self.matriculas_vigentes()
        if vigentes:
            raise ValidationError({'is_published': CURSO_CON_MATRICULAS.format(n=vigentes)})

    def delete(self, using=None, keep_parents=False, deleted_by=None):
        if self.deleted_at is None:
            vigentes = self.matriculas_vigentes()
            if vigentes:
                raise OperacionNoPermitida(CURSO_CON_MATRICULAS.format(n=vigentes))
        return super().delete(using=using, keep_parents=keep_parents, deleted_by=deleted_by)

    def _mensaje_conflicto(self, campos, otro):
        return SLUG_EN_USO.format(slug=self.slug)

    def _campos_al_eliminar(self):
        # Un curso eliminado queda sin publicar, y al restaurarlo sigue así.
        self.is_published = False
        return ['is_published']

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

    def _es_ultimo_publicado_de_curso_publicado(self):
        """Sin contar este módulo, ¿el curso publicado se quedaría sin módulos publicados?"""
        if not self.course_id or not self.course.is_published:
            return False
        otros = Module.objects.filter(course_id=self.course_id, is_published=True)
        if self.pk is not None:
            otros = otros.exclude(pk=self.pk)
        return not otros.exists()

    def clean(self):
        super().clean()
        # En el inline del curso, la regla la aplica ModuleInlineFormSet con todas las filas.
        if getattr(self, '_publicacion_en_formset', False):
            return
        if self.is_published or self.pk is None:
            return
        estaba_publicado = Module.all_objects.filter(pk=self.pk, is_published=True).exists()
        if estaba_publicado and self._es_ultimo_publicado_de_curso_publicado():
            raise ValidationError({'is_published': ULTIMO_MODULO_PUBLICADO})

    def delete(self, using=None, keep_parents=False, deleted_by=None):
        # La regla va aquí y no en la cascada: eliminar el curso arrastra todos sus módulos.
        # En el inline del curso, ModuleInlineFormSet ya validó el estado final del envío.
        if (
            self.deleted_at is None
            and not getattr(self, '_publicacion_en_formset', False)
            and self.is_published
            and self._es_ultimo_publicado_de_curso_publicado()
        ):
            raise OperacionNoPermitida(ULTIMO_MODULO_PUBLICADO)
        return super().delete(using=using, keep_parents=keep_parents, deleted_by=deleted_by)

    def _mensaje_conflicto(self, campos, otro):
        return SLUG_DE_MODULO_EN_USO.format(slug=self.slug, titulo=self.titulo_es)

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
        help_text='Key S3 del PDF base, p. ej. pdfs/suma-claridad/bienvenida/guia-1.pdf',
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

    def _otro_video_publicado(self):
        return Resource.objects.filter(
            module_id=self.module_id, tipo=self.Tipo.VIDEO, is_published=True,
        ).exclude(pk=self.pk).first()

    def conflictos_al_restaurar(self):
        # SPEC 14: restaurar tampoco puede dejar dos vídeos publicados en el módulo.
        motivos = super().conflictos_al_restaurar()
        if self.is_published_video():
            otro = self._otro_video_publicado()
            if otro is not None:
                motivos.append(VIDEO_YA_PUBLICADO.format(titulo=otro.titulo_es))
        return motivos

    def clean(self):
        super().clean()
        # En el inline del módulo valida el formset, que ve todas las filas a la vez.
        if getattr(self, '_video_rule_in_formset', False):
            return
        # Solo se valida al publicar: un vídeo ya publicado puede editarse aunque
        # existan duplicados anteriores a esta regla.
        if not self.is_published_video() or not self.module_id or self.was_published_video():
            return
        current = self._otro_video_publicado()
        if current:
            raise ValidationError({
                'is_published': VIDEO_YA_PUBLICADO.format(titulo=current.titulo_es),
            })