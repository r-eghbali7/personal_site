"""سیگنال‌های اپ courses — اطلاع‌رسانی ایمیلی دیدگاه‌ها."""
from django.db.models.signals import post_save
from django.dispatch import receiver

from tickets.notifications import send_course_comment_notification

from .models import CourseComment


@receiver(post_save, sender=CourseComment)
def notify_admin_on_new_course_comment(sender, instance, created, **kwargs):
    """پس از ثبت دیدگاه جدید دوره، ایمیل اطلاع‌رسانی برای مدیر بفرستد."""
    if created:
        send_course_comment_notification(instance)
