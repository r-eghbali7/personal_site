from django.core import mail
from django.test import TestCase, override_settings

from accounts.models import CustomUser

from .models import Course, CourseComment


@override_settings(RESEND_API_KEY='', ADMIN_NOTIFY_EMAIL='admin@example.com')
class CourseCommentNotificationTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            phone_number='09125550002',
            password='test-password-123',
            full_name='دانشجوی تست',
        )
        self.course = Course.objects.create(
            title='دوره تست',
            slug='test-course',
            description='توضیحات',
            price=0,
            is_published=True,
            instructor=self.user,
        )

    def test_new_course_comment_emails_admin(self):
        CourseComment.objects.create(
            course=self.course,
            user=self.user,
            body='دیدگاه دوره',
        )

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ['admin@example.com'])
        self.assertIn('دوره تست', email.subject)
        self.assertIn('دیدگاه دوره', email.body)
