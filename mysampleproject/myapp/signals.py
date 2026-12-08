
from django.contrib.auth.signals import user_logged_in
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Profile, LoginRecord


# Automatically create a Profile whenever a new User is created
@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        role = getattr(instance, '_profile_role', 'student')

        Profile.objects.get_or_create(
            user=instance,
            defaults={'role': role}
        )


# Record user login activity
@receiver(user_logged_in)
def record_login(sender, request, user, **kwargs):
    LoginRecord.objects.create(
        user=user,
        ip_address=request.META.get('REMOTE_ADDR'),
    )
