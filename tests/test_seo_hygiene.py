"""تست‌های بهداشت SEO برای جلوگیری از تکرار خطاهای سرچ کنسول."""
import re
from urllib.parse import quote

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import CustomUser
from blog.models import BlogPost, normalize_category
from courses.models import Course

PROD_HOST = 'parsaeghbali.ir'


@override_settings(ALLOWED_HOSTS=[PROD_HOST, 'www.' + PROD_HOST, 'testserver'])
class SeoHygieneTests(TestCase):
    def setUp(self):
        self.author = CustomUser.objects.create_user(
            phone_number='09127771000',
            password='test-password-123',
        )
        self.course = Course.objects.create(
            title='SEO Hygiene Course',
            slug='seo-hygiene-course',
            description='Course description',
            short_description='Course short description',
            is_published=True,
            instructor=self.author,
        )
        self.post = BlogPost.objects.create(
            title='SEO Hygiene Article',
            slug='seo-hygiene-article',
            summary='Article summary',
            content='Article body',
            author=self.author,
            category='آموزش پایتون',
            is_published=True,
        )

    # ── ۱) کوپن ──────────────────────────────────────────────
    def test_robots_txt_blocks_coupon_and_private_paths(self):
        response = self.client.get(reverse('robots_txt'))

        self.assertEqual(response.status_code, 200)
        text = response.content.decode()
        for line in (
            'Disallow: /*/coupon/',
            'Disallow: /accounts/',
            'Disallow: /orders/',
            'Disallow: /tickets/',
        ):
            self.assertIn(line, text)

    def test_coupon_endpoints_send_noindex_header_on_all_responses(self):
        request_url = reverse('blog:coupon_request', kwargs={'slug': self.post.slug})
        verify_url = reverse('blog:coupon_verify', kwargs={'slug': self.post.slug})

        # GET → ریدایرکت به مقاله
        response = self.client.get(request_url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['X-Robots-Tag'], 'noindex, nofollow')

        response = self.client.get(verify_url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['X-Robots-Tag'], 'noindex, nofollow')

        # POST نامعتبر با AJAX → 400
        response = self.client.post(
            request_url,
            {'phone_number': '123'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response['X-Robots-Tag'], 'noindex, nofollow')

        response = self.client.post(
            verify_url,
            {'otp_code': '123'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response['X-Robots-Tag'], 'noindex, nofollow')

        # متد غیرمجاز → 405
        response = self.client.put(request_url)
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response['X-Robots-Tag'], 'noindex, nofollow')

    def test_blog_detail_has_no_anchor_link_to_coupon_endpoints(self):
        response = self.client.get(reverse('blog:detail', kwargs={'slug': self.post.slug}))
        html = response.content.decode()

        self.assertNotRegex(html, r'href="[^"]*coupon/(request|verify)/')

    # ── ۲) کانونیکال https ────────────────────────────────────
    def test_canonical_uses_https_main_domain_without_query(self):
        urls = [
            reverse('courses:home'),
            reverse('courses:list'),
            reverse('courses:quiz_list'),
            reverse('blog:list'),
            reverse('podcasts:list'),
            reverse('courses:detail', kwargs={'slug': self.course.slug}),
            reverse('blog:detail', kwargs={'slug': self.post.slug}),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url, HTTP_HOST=PROD_HOST)
                self.assertEqual(response.status_code, 200)
                match = re.search(r'<link rel="canonical" href="([^"]+)"', response.content.decode())
                self.assertIsNotNone(match)
                canonical = match.group(1)
                self.assertTrue(
                    canonical.startswith(f'https://{PROD_HOST}'),
                    f'canonical باید با https و دامنه اصلی شروع شود: {canonical}',
                )
                self.assertNotIn('?category', canonical)

    def test_blog_list_canonical_ignores_filter_query(self):
        response = self.client.get(reverse('blog:list'), HTTP_HOST='www.' + PROD_HOST)
        html = response.content.decode()
        match = re.search(r'<link rel="canonical" href="([^"]+)"', html)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), f'https://{PROD_HOST}/blog/')

    # ── ۳) دسته‌بندی بلاگ ────────────────────────────────────
    def test_blog_list_has_no_empty_or_newline_category_links(self):
        BlogPost.objects.create(
            title='Post without category',
            slug='post-without-category',
            content='Body',
            author=self.author,
            is_published=True,
        )
        response = self.client.get(reverse('blog:list'))
        html = response.content.decode()

        self.assertNotRegex(html, r'href="[^"]*\?category=(?:&|")')
        self.assertNotIn('?category=\n', html)
        self.assertNotRegex(html, r'href="[^"]*\?category=[^"]*(?:%0A|%0D|\s)[^"]*"')

    def test_category_with_newline_is_cleaned_and_old_url_redirects(self):
        post = BlogPost.objects.create(
            title='Dirty category post',
            slug='dirty-category-post',
            content='Body',
            author=self.author,
            category='آموزش \r\n پایتون',
            is_published=True,
        )
        post.refresh_from_db()
        self.assertEqual(post.category, 'آموزش پایتون')
        self.assertEqual(normalize_category('a\nb\r\nc'), 'a b c')

        response = self.client.get(
            reverse('blog:list') + '?category=' + quote('آموزش \nپایتون'),
        )
        self.assertEqual(response.status_code, 301)
        self.assertIn('category=', response['Location'])
        self.assertNotIn('\n', response['Location'])

        empty = self.client.get(reverse('blog:list') + '?category')
        self.assertEqual(empty.status_code, 301)
        self.assertEqual(empty['Location'], reverse('blog:list'))

    # ── ۴) لینک‌های ورود و صفحات خصوصی ────────────────────────
    def test_login_links_with_next_are_nofollow(self):
        for url in (
            reverse('blog:detail', kwargs={'slug': self.post.slug}),
            reverse('courses:detail', kwargs={'slug': self.course.slug}),
        ):
            response = self.client.get(url)
            html = response.content.decode()
            for match in re.finditer(r'<a\b[^>]*>', html):
                tag = match.group(0)
                if 'next=' in tag:
                    self.assertIn('rel="nofollow"', tag, f'لینک بدون nofollow در {url}: {tag}')

    def test_private_pages_send_noindex_header(self):
        urls = [
            reverse('accounts:login'),
            reverse('orders:cart'),
            reverse('tickets:list'),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertIn(response.status_code, (200, 302))
                self.assertEqual(response['X-Robots-Tag'], 'noindex, nofollow')

    def test_sitemap_excludes_private_paths(self):
        response = self.client.get(reverse('sitemap'))
        content = response.content.decode()
        self.assertNotIn('/accounts/', content)
        self.assertNotIn('/orders/', content)
        self.assertNotIn('/tickets/', content)
        self.assertNotIn('<loc>http://', content)

    # ── ۵) مقاله بلاگ ─────────────────────────────────────────
    def test_published_article_has_no_noindex_and_is_in_sitemap(self):
        response = self.client.get(
            reverse('blog:detail', kwargs={'slug': self.post.slug}),
            HTTP_HOST=PROD_HOST,
        )
        html = response.content.decode()
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('noindex', html)
        self.assertIsNone(response.get('X-Robots-Tag'))
        self.assertIn(
            f'<link rel="canonical" href="https://{PROD_HOST}/blog/{self.post.slug}/"',
            html,
        )
        sitemap = self.client.get(reverse('sitemap')).content.decode()
        self.assertIn(f'https://testserver/blog/{self.post.slug}/', sitemap)

    # ── ۶) check ──────────────────────────────────────────────
    def test_django_check_has_no_errors(self):
        call_command('check')
