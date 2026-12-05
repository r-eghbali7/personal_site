from django.apps import AppConfig


class TicketsConfig(AppConfig):
    name = 'tickets'

    def ready(self):
        # ثبت سیگنال‌ها (اطلاع‌رسانی ایمیلی درخواست مشاوره و تیکت‌ها)
        from . import signals  # noqa: F401
