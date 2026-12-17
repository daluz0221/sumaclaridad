from django.db import migrations

# Textos de maqueta_sumaclaridad/01-home.html, con el marcador {modulos} y la
# forma [con uno|con varios]. Los de HomePage son los valores por defecto del modelo.

HERO_FACTS = [
    ('Formato', 'Curso virtual'),
    ('Contenido', '[1 módulo|{modulos} módulos]'),
    ('Recursos', 'Vídeo, texto y PDF'),
    ('Acceso', '6 meses'),
]

FACTS = [
    ('{modulos}', '[módulo|módulos, con un orden de lectura sugerido]'),
    ('≈25′', 'de vídeo por módulo, como máximo'),
    ('PDF', 'texto de apoyo y documentos descargables'),
    ('6 m', 'de acceso desde la activación'),
]

STEPS = [
    ('Regístrate', 'Crea tu cuenta con tus datos.', 'Cuenta'),
    (
        'El equipo activa tu acceso',
        'Cuando se confirma el pago, un administrador activa tu matrícula durante seis meses.',
        'Activación',
    ),
    (
        'Recorres los módulos',
        'Vídeo, texto y PDF en cada módulo, en el orden que prefieras.',
        'Curso',
    ),
    (
        'Descargas el certificado',
        'Se habilita cuando [el módulo figura como completado'
        '|los {modulos} módulos figuran como completados].',
        'Cierre',
    ),
]

FAQS = [
    (
        '¿Qué incluye el acceso?',
        '[El módulo del curso. Tiene|Los {modulos} módulos del curso. Cada uno tiene] '
        'una introducción, un vídeo, un texto de apoyo y documentos PDF descargables.',
    ),
    (
        '¿Cuánto dura el acceso?',
        'Seis meses desde el día en que se activa tu matrícula. La fecha de caducidad '
        'aparece en tu cuenta y en la ficha del curso.',
    ),
    (
        '¿Cómo se activa el acceso tras el pago?',
        'El pago se gestiona fuera de esta plataforma. Cuando el equipo lo confirma, un '
        'administrador activa tu acceso y lo verás como «Vigente» en tu cuenta.',
    ),
    (
        '¿Cómo obtengo el certificado?',
        'El equipo marca cada módulo como completado. Cuando [lo esté|los {modulos} lo estén], '
        'podrás descargar el certificado desde la ficha del curso.',
    ),
    (
        '¿Tengo que seguir los módulos en orden?',
        'No. El número indica un orden de lectura sugerido, pero puedes abrir cualquier '
        'módulo en cualquier momento mientras tu acceso esté vigente.',
    ),
]


def crear_contenido(apps, schema_editor):
    Course = apps.get_model('catalog', 'Course')
    HomePage = apps.get_model('pages', 'HomePage')
    HomeHeroFact = apps.get_model('pages', 'HomeHeroFact')
    HomeFact = apps.get_model('pages', 'HomeFact')
    HomeStep = apps.get_model('pages', 'HomeStep')
    FaqItem = apps.get_model('pages', 'FaqItem')

    home = HomePage.objects.create(
        pk=1,
        curso_destacado=Course.objects.filter(slug='suma-claridad').first(),
    )
    for order, (etiqueta, valor) in enumerate(HERO_FACTS, start=1):
        HomeHeroFact.objects.create(home=home, order=order, etiqueta_es=etiqueta, valor_es=valor)
    for order, (valor, texto) in enumerate(FACTS, start=1):
        HomeFact.objects.create(home=home, order=order, valor_es=valor, texto_es=texto)
    for order, (titulo, texto, pie) in enumerate(STEPS, start=1):
        HomeStep.objects.create(
            home=home, order=order, titulo_es=titulo, texto_es=texto, pie_es=pie,
        )
    for order, (pregunta, respuesta) in enumerate(FAQS, start=1):
        FaqItem.objects.create(
            home=home, order=order, pregunta_es=pregunta, respuesta_es=respuesta,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('catalog', '0006_module_resumen'),
        ('pages', '0001_initial'),
    ]

    operations = [
        # Al revertir, 0001 borra las tablas: no hay nada que deshacer aquí.
        migrations.RunPython(crear_contenido, migrations.RunPython.noop),
    ]
