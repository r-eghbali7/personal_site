from django.core import mail
from django.test import TestCase, override_settings

from accounts.models import CustomUser

from .models import BlogPost, Comment, PodcastComment


@override_settings(RESEND_API_KEY='', ADMIN_NOTIFY_EMAIL='admin@example.com')
class CommentNotificationTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            phone_number='09125550001',
            password='test-password-123',
            full_name='نظر دهنده',
        )
        self.post = BlogPost.objects.create(
            title='مقاله تست',
            slug='test-article',
            summary='خلاصه',
            content='محتوا',
            author=self.user,
            is_published=True,
        )

    def test_new_blog_comment_emails_admin(self):
        comment = Comment.objects.create(
            post=self.post,
            user=self.user,
            body='<p>نظر <strong>تست</strong> من</p>',
        )

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ['admin@example.com'])
        self.assertIn('مقاله تست', email.subject)
        self.assertIn('نظر تست من', email.body)
        self.assertIn(f'#{comment.pk}', email.body)

    def test_new_podcast_comment_emails_admin(self):
        PodcastComment.objects.create(
            post=self.post,
            user=self.user,
            body='دیدگاه پادکست',
        )

        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('پادکست', mail.outbox[0].subject)
        self.assertIn('دیدگاه پادکست', mail.outbox[0].body)

    def test_editing_comment_does_not_email_again(self):
        comment = Comment.objects.create(
            post=self.post,
            user=self.user,
            body='نظر اولیه',
        )
        comment.is_approved = True
        comment.save()

        self.assertEqual(len(mail.outbox), 1)
