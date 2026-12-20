from django.db import models

from core.soft_delete import SoftDeleteModel

from . import legal


class HomePage(models.Model):
    """
    Contenido de la Home pública (pantalla 01). Un único registro (pk=1).

    Los textos admiten el marcador {modulos} y la forma [con uno|con varios]
    (apps/pages/services.py).
    """

    # Curso
    curso_destacado = models.ForeignKey(
        'catalog.Course',
        verbose_name='curso destacado',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='+',
    )

    # 1. Portada
    hero_titulo_inicio_es = models.CharField(
        'título, primera parte', max_length=40, default='Suma',
    )
    hero_titulo_destacado_es = models.CharField(
        'título, parte destacada', max_length=40, default='Claridad',
        help_text='Sale en letra más gruesa.',
    )
    hero_texto_es = models.CharField(
        'texto', max_length=220,
        default=(
            'Un curso virtual para quienes dirigen equipos: comunicar, delegar, '
            'dar feedback y ordenar prioridades, a tu ritmo.'
        ),
    )
    hero_imagen = models.ImageField('foto de fondo', upload_to='public/home/', blank=True)

    # 2. Para quién es
    curso_antetitulo_es = models.CharField(
        'antetítulo', max_length=60, blank=True, default='El curso',
    )
    curso_titulo_es = models.CharField('título', max_length=80, default='Para quién es')
    curso_texto_es = models.TextField(
        'texto',
        default=(
            'Para personas que dirigen equipos, o que acaban de empezar a hacerlo, '
            'y quieren herramientas claras para el día a día.\n\n'
            'Recorres los módulos en el orden que prefieras, desde cualquier dispositivo, '
            'durante seis meses a partir de la activación de tu acceso.'
        ),
        help_text='Deja una línea en blanco entre párrafos.',
    )
    curso_imagen = models.ImageField('imagen', upload_to='public/home/', blank=True)
    curso_imagen_alt_es = models.CharField(
        'texto alternativo de la imagen', max_length=160, blank=True,
        help_text='Describe la imagen para quien no puede verla.',
    )
    curso_dato_ancho_es = models.CharField(
        'fila ancha (✦)', max_length=160, blank=True,
        default='Certificado descargable al completar [el módulo|los {modulos} módulos].',
    )

    # 3. Cómo funciona
    pasos_titulo_es = models.CharField('título', max_length=80, default='Cómo funciona')
    pasos_texto_es = models.TextField(
        'texto', blank=True,
        default=(
            'Cuatro pasos, desde crear tu cuenta hasta descargar el certificado. '
            'El pago se gestiona fuera de esta plataforma.'
        ),
    )

    # 4. Índice de módulos
    modulos_titulo_es = models.CharField(
        'título', max_length=80, default='[El módulo|Los {modulos} módulos]',
    )
    modulos_texto_es = models.TextField(
        'texto', blank=True,
        default=(
            'Un índice para que veas el recorrido completo. '
            'Cuando tu acceso esté activo, los abres en cualquier orden.'
        ),
    )
    modulos_resumen_comun_es = models.CharField(
        'resumen común', max_length=160, blank=True,
        default='Introducción, vídeo, texto y PDF.',
        help_text='Se usa en los módulos que no tienen resumen propio.',
    )
    modulos_nota_anonimo_es = models.CharField(
        'nota para quien no ha entrado', max_length=160, blank=True,
        default='Para abrir un módulo necesitas entrar con tu cuenta.',
    )
    modulos_nota_sin_acceso_es = models.CharField(
        'nota para quien no tiene matrícula vigente', max_length=160, blank=True,
        default='Para abrir un módulo necesitas una matrícula vigente.',
    )

    # 5. Opiniones
    mostrar_opiniones = models.BooleanField('mostrar opiniones', default=True)
    opiniones_antetitulo_es = models.CharField(
        'antetítulo', max_length=60, blank=True, default='Opiniones',
    )
    opiniones_titulo_es = models.CharField('título', max_length=80, default='Lo que cuentan')

    # 6. Preguntas frecuentes
    faq_antetitulo_es = models.CharField(
        'antetítulo', max_length=60, blank=True, default='Preguntas frecuentes',
    )
    faq_titulo_es = models.CharField('título', max_length=80, default='Antes de empezar')

    # 7. Cierre
    cierre_titulo_inicio_es = models.CharField(
        'título, primera parte', max_length=40, default='Tu equipo,',
    )
    cierre_titulo_destacado_es = models.CharField(
        'título, parte destacada', max_length=40, default='a punto',
        help_text='Sale en letra más gruesa.',
    )
    cierre_imagen = models.ImageField('foto de fondo', upload_to='public/home/', blank=True)

    class Meta:
        verbose_name = 'página de inicio'
        verbose_name_plural = 'página de inicio'

    def __str__(self):
        return 'Página de inicio'

    @classmethod
    def load(cls):
        """Devuelve el único registro y lo crea con los textos por defecto si no existe."""
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class HomeHeroFact(SoftDeleteModel):
    """Dato de la portada. Máximo 4 (lo valida el admin)."""

    home = models.ForeignKey(HomePage, on_delete=models.CASCADE, related_name='hero_facts')
    order = models.PositiveSmallIntegerField('orden', default=1)
    etiqueta_es = models.CharField('etiqueta', max_length=40)
    valor_es = models.CharField('valor', max_length=60)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'dato de la portada'
        verbose_name_plural = 'datos de la portada'

    def __str__(self):
        return self.etiqueta_es


class HomeFact(SoftDeleteModel):
    """Dato del curso en "Para quién es". Máximo 4 (lo valida el admin)."""

    home = models.ForeignKey(HomePage, on_delete=models.CASCADE, related_name='facts')
    order = models.PositiveSmallIntegerField('orden', default=1)
    valor_es = models.CharField('valor', max_length=10)
    texto_es = models.CharField('texto', max_length=120)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'dato del curso'
        verbose_name_plural = 'datos del curso'

    def __str__(self):
        return f'{self.valor_es} {self.texto_es}'


class HomeStep(SoftDeleteModel):
    """Paso de "Cómo funciona". Máximo 4 (lo valida el admin)."""

    home = models.ForeignKey(HomePage, on_delete=models.CASCADE, related_name='steps')
    order = models.PositiveSmallIntegerField('orden', default=1)
    titulo_es = models.CharField('título', max_length=60)
    texto_es = models.CharField('texto', max_length=200)
    pie_es = models.CharField(
        'pie', max_length=40, blank=True,
        help_text='"Cuenta" se muestra como "Paso 01 · Cuenta".',
    )

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'paso'
        verbose_name_plural = 'pasos'

    def __str__(self):
        return self.titulo_es


class FaqItem(SoftDeleteModel):
    """Pregunta frecuente. Sin máximo."""

    home = models.ForeignKey(HomePage, on_delete=models.CASCADE, related_name='faqs')
    order = models.PositiveSmallIntegerField('orden', default=1)
    pregunta_es = models.CharField('pregunta', max_length=200)
    respuesta_es = models.TextField('respuesta')
    activa = models.BooleanField(
        'activa',
        default=True,
        help_text='Si está desmarcada, la pregunta se guarda pero no se publica en ningún sitio.',
    )
    mostrar_en_home = models.BooleanField(
        'mostrar en home',
        default=True,
        help_text='Sale en la página de inicio, si además está activa.',
    )

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'pregunta frecuente'
        verbose_name_plural = 'preguntas frecuentes'

    def __str__(self):
        return self.pregunta_es


class LegalDocument(models.Model):
    """
    Texto legal de un documento en un ámbito (SPEC 05b).

    Hay exactamente seis (3 documentos × 2 ámbitos), creados por la migración
    0005. El admin solo los edita: no se añaden ni se borran.
    """

    DOCUMENTOS = legal.DOCUMENTOS
    AMBITOS = legal.AMBITOS

    documento = models.CharField('documento', max_length=20, choices=DOCUMENTOS)
    ambito = models.CharField('ámbito', max_length=10, choices=AMBITOS)
    publicado = models.BooleanField('publicado', default=False)
    vigente_desde = models.DateField(
        'vigente desde', null=True, blank=True,
        help_text=(
            'Cámbiala cuando el cambio sea relevante. Los usuarios nuevos guardan '
            'esta fecha como la versión que aceptaron. Una errata no la cambia.'
        ),
    )
    # SPEC 10: por ámbito, porque LATAM y España pueden tener responsables distintos.
    correo_contacto = models.EmailField(
        'correo de contacto',
        blank=True,
        help_text='Solo se usa en el consentimiento: a dónde escribe quien no acepta la versión vigente.',
    )
    actualizado_en = models.DateTimeField('actualizado en', auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['documento', 'ambito'], name='legal_documento_ambito_unico',
            ),
        ]
        ordering = ['documento', 'ambito']
        verbose_name = 'texto legal'
        verbose_name_plural = 'textos legales'

    def __str__(self):
        return f'{self.get_documento_display()} · {self.get_ambito_display()}'


class LegalSection(SoftDeleteModel):
    """Sección de un texto legal. El número lo pone el sistema según su posición."""

    documento = models.ForeignKey(
        LegalDocument, on_delete=models.CASCADE, related_name='secciones',
    )
    orden = models.PositiveSmallIntegerField('orden', default=0)
    titulo_es = models.CharField(
        'título', max_length=120,
        help_text='Sin número: "Responsable". El número se pone solo.',
    )
    cuerpo_es = models.TextField('cuerpo', help_text='Deja una línea en blanco entre párrafos.')

    class Meta:
        ordering = ['orden', 'pk']
        verbose_name = 'sección'
        verbose_name_plural = 'secciones'

    def __str__(self):
        return self.titulo_es
