from django.db.models.signals import post_save
from django.dispatch import receiver

from accounts.models import User, NotificationPreference


@receiver(post_save, sender=User)
def create_notification_preference(sender, instance, created, **kwargs):
    if created:
        NotificationPreference.objects.get_or_create(user=instance)