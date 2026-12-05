from django.apps import AppConfig


class CoursesConfig(AppConfig):
    name = 'courses'

    def ready(self):
        # ثبت سیگنال‌ها (اطلاع‌رسانی ایمیلی دیدگاه‌های دوره)
        from . import signals  # noqa: F401
