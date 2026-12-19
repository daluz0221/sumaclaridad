from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.catalog.models import Module
from apps.enrollment.models import Enrollment, ModuleCompletion


@receiver(post_save, sender=Module, dispatch_uid='enrollment_module_completions_on_new_module')
def create_completions_for_new_module(sender, instance, created, **kwargs):
    """
    Al crear un módulo, crea su ModuleCompletion "pendiente" en cada matrícula
    vigente del curso.

    Solo se dispara con save() (admin, update_or_create del seed).
    Module.objects.bulk_create() NO emite post_save: si algún día se usa,
    hay que llamar a Enrollment.ensure_module_completions() a mano.
    """
    if not created:
        return

    enrollments = Enrollment.objects.in_effect().filter(course_id=instance.course_id)
    for enrollment in enrollments:
        enrollment.ensure_module_completions()
