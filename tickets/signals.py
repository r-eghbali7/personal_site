"""سیگنال‌های اپ tickets."""
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import ConsultationRequest, TicketMessage
from .notifications import send_consultation_notification, send_ticket_notification


@receiver(post_save, sender=ConsultationRequest)
def notify_admin_on_new_consultation(sender, instance, created, **kwargs):
    """پس از ثبت درخواست مشاوره جدید، ایمیل اطلاع‌رسانی برای مدیر سایت بفرستد."""
    if created:
        send_consultation_notification(instance)


@receiver(post_save, sender=TicketMessage)
def notify_admin_on_ticket_message(sender, instance, created, **kwargs):
    """تیکت جدید یا پاسخ کاربر در تیکت را به مدیر سایت اطلاع بدهد.

    پیام‌های کارشناس/ادمین اطلاع‌رسانی نمی‌شوند.
    """
    if not created:
        return
    ticket = instance.ticket
    if instance.sender_id != ticket.user_id:
        return
    is_reply = ticket.messages.exclude(pk=instance.pk).exists()
    send_ticket_notification(ticket, instance, is_reply=is_reply)
