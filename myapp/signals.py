from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver
from .models import LoginRecord


@receiver(user_logged_in)
def record_login(sender, request, user, **kwargs):
    LoginRecord.objects.create(
        user=user,
        ip_address=request.META.get('REMOTE_ADDR'),
    )