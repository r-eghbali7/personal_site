"""سیگنال‌های اپ blog — اطلاع‌رسانی ایمیلی نظرات."""
from django.db.models.signals import post_save
from django.dispatch import receiver

from tickets.notifications import (
    send_blog_comment_notification,
    send_podcast_comment_notification,
)

from .models import Comment, PodcastComment


@receiver(post_save, sender=Comment)
def notify_admin_on_new_blog_comment(sender, instance, created, **kwargs):
    """پس از ثبت نظر جدید مقاله، ایمیل اطلاع‌رسانی برای مدیر بفرستد."""
    if created:
        send_blog_comment_notification(instance)


@receiver(post_save, sender=PodcastComment)
def notify_admin_on_new_podcast_comment(sender, instance, created, **kwargs):
    """پس از ثبت دیدگاه جدید پادکست، ایمیل اطلاع‌رسانی برای مدیر بفرستد."""
    if created:
        send_podcast_comment_notification(instance)
