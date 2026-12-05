from django.apps import AppConfig


class MyappConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'myapp'

    def ready(self):
        from . import signals  # noqa
        
from django.apps import AppConfig


class LearnertraceConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'learnertrace'
    verbose_name = 'LearnerTrace'

    def ready(self):
        from . import signals  # noqa