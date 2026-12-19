from django.db import migrations

# SPEC 05b: los seis textos legales (3 documentos × 2 ámbitos), sin publicar y
# sin secciones. Los textos los escribe el cliente en el admin.
# Las claves se copian aquí para que la migración no dependa del código actual.

DOCUMENTOS = ['privacidad', 'terminos', 'consentimiento']
AMBITOS = ['latam', 'espana']


def crear_documentos(apps, schema_editor):
    LegalDocument = apps.get_model('pages', 'LegalDocument')
    for documento in DOCUMENTOS:
        for ambito in AMBITOS:
            LegalDocument.objects.get_or_create(documento=documento, ambito=ambito)


def borrar_documentos(apps, schema_editor):
    LegalDocument = apps.get_model('pages', 'LegalDocument')
    LegalDocument.objects.filter(documento__in=DOCUMENTOS, ambito__in=AMBITOS).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('pages', '0004_legaldocument_legalsection'),
    ]

    operations = [
        migrations.RunPython(crear_documentos, borrar_documentos),
    ]
