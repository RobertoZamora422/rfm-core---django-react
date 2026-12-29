from django.contrib.auth import get_user_model
from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from rest_framework.authtoken.models import Token


@receiver(pre_save, sender=get_user_model(), dispatch_uid="rfm_revoke_token_security_change_before")
def detectar_cambio_seguridad(sender, instance, raw=False, using="default", update_fields=None, **kwargs):
    instance._revocar_token_rfm = False
    if raw or not instance.pk or (update_fields is not None and not {"password","is_active"}.intersection(update_fields)):
        return
    anterior = sender.objects.using(using).filter(pk=instance.pk).values("password","is_active").first()
    if anterior:
        instance._revocar_token_rfm = (
            (update_fields is None or "password" in update_fields) and anterior["password"] != instance.password
        ) or (
            (update_fields is None or "is_active" in update_fields) and anterior["is_active"] and not instance.is_active
        )


@receiver(post_save, sender=get_user_model(), dispatch_uid="rfm_revoke_token_security_change_after")
def revocar_token(sender, instance, raw=False, using="default", **kwargs):
    if not raw and getattr(instance, "_revocar_token_rfm", False):
        Token.objects.using(using).filter(user_id=instance.pk).delete()
