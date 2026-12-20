"""
SPEC 10 · historial de consentimientos: un registro con origen "Anterior a la SPEC 10"
por cada usuario que ya había aceptado el consentimiento, con su última aceptación.

Incluye a los usuarios eliminados (borrado lógico): el historial es la prueba legal.
Los usuarios sin `consent_date` no reciben registro.
"""
from django.db import migrations

MIGRACION = 'migracion'


def crear_historial(apps, schema_editor):
    User = apps.get_model('accounts', 'User')
    ConsentimientoAceptado = apps.get_model('accounts', 'ConsentimientoAceptado')
    usuarios = (
        User._base_manager
        .filter(accepted_consent=True, consent_date__isnull=False)
        .values_list('pk', 'consent_scope', 'consent_version', 'consent_date')
    )
    ConsentimientoAceptado.objects.bulk_create([
        ConsentimientoAceptado(
            user_id=pk,
            ambito=ambito,
            version=version,
            aceptado_en=fecha,
            origen=MIGRACION,
        )
        for pk, ambito, version, fecha in usuarios
    ])


def borrar_historial(apps, schema_editor):
    ConsentimientoAceptado = apps.get_model('accounts', 'ConsentimientoAceptado')
    ConsentimientoAceptado.objects.filter(origen=MIGRACION).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0006_consentimientoaceptado'),
    ]

    operations = [
        migrations.RunPython(crear_historial, borrar_historial),
    ]
