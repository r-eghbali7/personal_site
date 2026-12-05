"""اطلاع‌رسانی‌های ایمیلی اپ tickets و سایر رویدادهای سایت."""
import logging
import re
from html import unescape

import requests
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone
from django.utils.html import strip_tags

logger = logging.getLogger(__name__)

BODY_PREVIEW_LIMIT = 2000


def _send_via_resend(subject, body, recipient, from_email):
    """ارسال ایمیل از طریق API رسند روی HTTPS.

    برای شبکه‌هایی که خروجی SMTP (پورت ۴۶۵/۵۸۷) بسته است؛ HTTPS کار می‌کند.
    """
    response = requests.post(
        'https://api.resend.com/emails',
        headers={
            'Authorization': f'Bearer {settings.RESEND_API_KEY}',
            'Content-Type': 'application/json',
        },
        json={
            'from': from_email,
            'to': [recipient],
            'subject': subject,
            'text': body,
        },
        timeout=getattr(settings, 'EMAIL_TIMEOUT', 10),
    )
    if response.status_code >= 400:
        raise RuntimeError(f'Resend {response.status_code}: {response.text[:200]}')
    return True


def send_admin_notification(subject, body):
    """ارسال ایمیل اطلاع‌رسانی به مدیر سایت.

    اگر کلید API رسند تنظیم شده باشد ارسال روی HTTPS انجام می‌شود، وگرنه SMTP.
    خطای ارسال ایمیل نباید ثبت اطلاعات کاربر را خراب کند؛ فقط لاگ می‌شود.
    """
    recipient = getattr(settings, 'ADMIN_NOTIFY_EMAIL', '')
    if not recipient:
        return False

    try:
        if getattr(settings, 'RESEND_API_KEY', ''):
            _send_via_resend(
                subject, body, recipient, getattr(settings, 'RESEND_FROM_EMAIL', '')
            )
        else:
            send_mail(
                subject,
                body,
                settings.DEFAULT_FROM_EMAIL,
                [recipient],
                fail_silently=False,
            )
        return True
    except Exception:
        logger.exception('ارسال ایمیل اطلاع‌رسانی «%s» ناموفق بود.', subject)
        return False


def _plain_text(value, limit=BODY_PREVIEW_LIMIT):
    """تبدیل متن HTML ادیتور به متن ساده برای ایمیل."""
    text = re.sub(
        r'<\s*(br|/p|/div|/li)[^>]*>',
        '\n',
        value or '',
        flags=re.IGNORECASE,
    )
    text = unescape(strip_tags(text))
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n\s*\n+', '\n', text).strip()
    return text[:limit] or '—'


def _user_label(user):
    """نام و شماره کاربر برای نمایش در ایمیل."""
    name = (getattr(user, 'full_name', '') or '').strip()
    phone = (getattr(user, 'phone_number', '') or '').strip()
    if name and phone:
        return f'{name} ({phone})'
    return name or phone or 'کاربر ناشناس'


def _when(value):
    return f'{timezone.localtime(value):%Y-%m-%d %H:%M}'


def build_consultation_body(consultation):
    """متن ایمیل اطلاع‌رسانی درخواست مشاوره."""
    return f"""درخواست مشاوره جدید در سایت ثبت شد.

نام و نام خانوادگی: {consultation.full_name}
شماره موبایل: {consultation.phone_number}
توضیحات کاربر: {consultation.message or "—"}
زمان ثبت: {_when(consultation.created_at)}
شماره درخواست: #{consultation.pk}

برای بررسی در پنل مدیریت به بخش «درخواست‌های مشاوره» مراجعه کنید."""


def send_consultation_notification(consultation):
    """ارسال ایمیل اطلاع‌رسانی به مدیر سایت پس از ثبت درخواست مشاوره."""
    subject = f'درخواست مشاوره جدید — {consultation.full_name}'
    return send_admin_notification(subject, build_consultation_body(consultation))


def send_blog_comment_notification(comment):
    """اطلاع‌رسانی نظر جدید مقاله وبلاگ (در انتظار تأیید)."""
    subject = f'نظر جدید وبلاگ — {comment.post.title[:60]}'
    body = f"""نظر جدیدی در وبلاگ ثبت شد و در انتظار تأیید است.

مقاله: {comment.post.title}
کاربر: {_user_label(comment.user)}
زمان ثبت: {_when(comment.created_at)}
شماره نظر: #{comment.pk}

متن نظر:
{_plain_text(comment.body)}

برای تأیید یا حذف نظر به پنل مدیریت → «نظرات» بروید."""
    return send_admin_notification(subject, body)


def send_podcast_comment_notification(comment):
    """اطلاع‌رسانی دیدگاه جدید روی اپیزود پادکست."""
    subject = f'دیدگاه جدید پادکست — {comment.post.title[:60]}'
    body = f"""دیدگاه جدیدی روی یک اپیزود پادکست ثبت شد.

اپیزود: {comment.post.title}
کاربر: {_user_label(comment.user)}
زمان ثبت: {_when(comment.created_at)}
شماره دیدگاه: #{comment.pk}

متن دیدگاه:
{_plain_text(comment.body)}

برای بررسی به پنل مدیریت → «دیدگاه‌های پادکست» بروید."""
    return send_admin_notification(subject, body)


def send_course_comment_notification(comment):
    """اطلاع‌رسانی دیدگاه جدید درباره یک دوره."""
    subject = f'دیدگاه جدید دوره — {comment.course.title[:60]}'
    body = f"""دیدگاه جدیدی برای یک دوره ثبت شد.

دوره: {comment.course.title}
کاربر: {_user_label(comment.user)}
زمان ثبت: {_when(comment.created_at)}
شماره دیدگاه: #{comment.pk}

متن دیدگاه:
{_plain_text(comment.body)}

برای بررسی به پنل مدیریت → «دیدگاه‌های دوره» بروید."""
    return send_admin_notification(subject, body)


def build_ticket_body(ticket, message=None, is_reply=False):
    """متن ایمیل اطلاع‌رسانی تیکت جدید یا پاسخ کاربر در تیکت."""
    header = (
        f'پاسخ جدید کاربر در تیکت #{ticket.pk} ثبت شد.'
        if is_reply
        else f'تیکت جدید در بخش پشتیبانی ثبت شد. (شماره #{ticket.pk})'
    )
    course_title = ticket.course.title if ticket.course_id else '—'
    return f"""{header}

کاربر: {_user_label(ticket.user)}
موضوع: {ticket.subject}
دوره مرتبط: {course_title}
اولویت: {ticket.get_priority_display()}
وضعیت: {ticket.get_status_display()}
زمان ثبت تیکت: {_when(ticket.created_at)}
زمان پیام: {_when(message.sent_at) if message else '—'}

متن پیام کاربر:
{_plain_text(message.body) if message else '—'}

برای پاسخ به پنل مدیریت → «تیکت‌ها» بروید."""


def send_ticket_notification(ticket, message=None, is_reply=False):
    """اطلاع‌رسانی تیکت جدید یا پاسخ کاربر به مدیر سایت."""
    if is_reply:
        subject = f'پاسخ جدید در تیکت #{ticket.pk} — {ticket.subject[:60]}'
    else:
        subject = f'تیکت جدید پشتیبانی #{ticket.pk} — {ticket.subject[:60]}'
    return send_admin_notification(
        subject, build_ticket_body(ticket, message, is_reply)
    )
