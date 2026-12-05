from django.apps import AppConfig


class BlogConfig(AppConfig):
    name = 'blog'

    def ready(self):
        # ثبت سیگنال‌ها (اطلاع‌رسانی ایمیلی نظرات)
        from . import signals  # noqa: F401
