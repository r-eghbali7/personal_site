from django.core import mail
from django.test import TestCase, override_settings

from accounts.models import CustomUser

from .models import Ticket, TicketMessage


@override_settings(RESEND_API_KEY='', ADMIN_NOTIFY_EMAIL='admin@example.com')
class TicketNotificationTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            phone_number='09125556666',
            password='test-password-123',
            full_name='کاربر تست',
        )
        self.agent = CustomUser.objects.create_user(
            phone_number='09125556667',
            password='test-password-123',
            full_name='کارشناس',
            is_staff=True,
        )

    def test_new_ticket_emails_admin_once(self):
        ticket = Ticket.objects.create(user=self.user, subject='مشکل در دوره')
        self.assertEqual(len(mail.outbox), 0)

        TicketMessage.objects.create(
            ticket=ticket,
            sender=self.user,
            body='صفحه درس باز نمی‌شود.',
        )

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ['admin@example.com'])
        self.assertIn(f'#{ticket.pk}', email.subject)
        self.assertIn('صفحه درس باز نمی‌شود.', email.body)

    def test_user_reply_notifies_admin_but_agent_reply_does_not(self):
        ticket = Ticket.objects.create(user=self.user, subject='سوال')
        TicketMessage.objects.create(ticket=ticket, sender=self.user, body='پیام اول')
        self.assertEqual(len(mail.outbox), 1)

        TicketMessage.objects.create(ticket=ticket, sender=self.user, body='پیام دوم')
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn('پاسخ جدید', mail.outbox[1].subject)
        self.assertIn('پیام دوم', mail.outbox[1].body)

        TicketMessage.objects.create(ticket=ticket, sender=self.agent, body='پاسخ کارشناس')
        self.assertEqual(len(mail.outbox), 2)
