from django.db import transaction
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from apps.catalog.models import Module
from apps.enrollment.models import Enrollment, ModuleCompletion, emitir_certificados_del_curso


# Solo se disparan con save() (admin, update_or_create del seed).
# Module.objects.bulk_create() y .update() NO emiten señales: si algún día se usan,
# hay que llamar a mano a Enrollment.ensure_module_completions() o a
# emitir_certificados_del_curso().
# El borrado lógico no emite post_delete: la emisión al eliminar un módulo está en
# Module._despues_de_eliminar() (SPEC 09).


@receiver(post_save, sender=Module, dispatch_uid='enrollment_module_completions_on_new_module')
def create_completions_for_new_module(sender, instance, created, **kwargs):
    """
    Al crear un módulo, crea su ModuleCompletion "pendiente" en cada matrícula
    vigente del curso.
    """
    if not created:
        return

    enrollments = Enrollment.objects.in_effect().filter(course_id=instance.course_id)
    for enrollment in enrollments:
        enrollment.ensure_module_completions()


@receiver(pre_save, sender=Module, dispatch_uid='enrollment_module_remember_published')
def remember_module_published(sender, instance, update_fields=None, **kwargs):
    """Guarda en la instancia si el módulo estaba publicado antes de este save()."""
    instance._estaba_publicado = False
    if instance.pk is None:
        return
    if update_fields is not None and 'is_published' not in update_fields:
        return
    instance._estaba_publicado = Module.all_objects.filter(
        pk=instance.pk, is_published=True,
    ).exists()


@receiver(post_save, sender=Module, dispatch_uid='enrollment_certificates_on_module_unpublished')
def issue_certificates_on_module_unpublished(sender, instance, created, **kwargs):
    """
    SPEC 09: al despublicar un módulo, los alumnos vigentes que ya tienen aprobados
    todos los módulos publicados reciben su certificado (después del commit).
    """
    if created or instance.is_published or not getattr(instance, '_estaba_publicado', False):
        return
    course_id = instance.course_id
    transaction.on_commit(lambda: emitir_certificados_del_curso(course_id))
