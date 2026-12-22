import logging

from django.apps import AppConfig

logger = logging.getLogger(__name__)


class NotificationsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.notifications'

    def ready(self):
        # SPEC 13: un motor mal configurado se avisa en el log, pero no impide arrancar.
        from apps.notifications.motores import obtener_motor

        try:
            obtener_motor()
        except Exception:
            logger.exception('MOTOR_CORREO no es válido: no se enviará ningún correo')
