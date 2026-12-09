from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Profile, LoginRecord, FailedLoginAttempt


# Automatically create a Profile whenever a new User is created
@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        role = getattr(instance, '_profile_role', 'student')

        Profile.objects.get_or_create(
            user=instance,
            defaults={'role': role}
        )

def _client_ip(request):
    # On PythonAnywhere the real visitor IP arrives in this header
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


# Record user login activity
@receiver(user_logged_in)
def record_login(sender, request, user, **kwargs):
    LoginRecord.objects.create(
        user=user,
        ip_address=_client_ip(request),
    )


# Record failed login attempts
@receiver(user_login_failed)
def record_failed_login(sender, credentials, request=None, **kwargs):
    FailedLoginAttempt.objects.create(
        username=(credentials.get('username') or '')[:150],
        ip_address=_client_ip(request) if request else None,
    )