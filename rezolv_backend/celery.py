import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "rezolv_backend.settings")

app = Celery("rezolv_backend")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
