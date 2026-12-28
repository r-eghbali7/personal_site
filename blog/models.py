"""
App: blog — مدل‌های وبلاگ و کامنت
"""

from django.db import models
from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django_ckeditor_5.fields import CKEditor5Field



def normalize_category(value):
    """پاک‌سازی نام دسته‌بندی: حذف Enter و فاصله‌های اضافه."""
    if not value:
        return ''
    cleaned = str(value).replace('\r', ' ').replace('\n', ' ')
    return ' '.join(cleaned.split())


class BlogPost(models.Model):
    """مقاله وبلاگ."""

    title = models.CharField(max_length=300, verbose_name='عنوان')
    slug = models.SlugField(unique=True, allow_unicode=True, verbose_name='اسلاگ')
    summary = models.CharField(
        max_length=500,
        blank=True,
        verbose_name='خلاصه مقاله',
    )
    content = CKEditor5Field('محتوای مقاله', config_name='extends')
    thumbnail = models.ImageField(
        upload_to='blog/thumbnails/',
        blank=True,
        null=True,
        verbose_name='تصویر شاخص',
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='blog_posts',
        verbose_name='نویسنده',
    )
    category = models.CharField(
        max_length=100,
        blank=True,
        verbose_name='دسته‌بندی',
    )
    tags = models.CharField(
        max_length=300,
        blank=True,
        verbose_name='تگ‌ها',
        help_text='با ویرگول جدا کنید.',
    )
    architecture_quiz_title = models.CharField(
        max_length=200,
        blank=True,
        verbose_name='عنوان آزمون معماری',
    )
    architecture_quiz_description = models.TextField(
        blank=True,
        verbose_name='توضیح آزمون معماری',
    )
    podcast_title = models.CharField(
        max_length=200,
        blank=True,
        verbose_name='عنوان اپیزود پادکست مرتبط',
    )
    podcast_description = models.CharField(
        max_length=500,
        blank=True,
        verbose_name='توضیح اپیزود پادکست',
    )
    podcast_audio_url = models.URLField(
        blank=True,
        verbose_name='آدرس فایل صوتی اپیزود',
    )
    podcast_duration_minutes = models.PositiveSmallIntegerField(
        default=0,
        blank=True,
        verbose_name='مدت اپیزود (دقیقه)',
    )
    coupon_discount_percent = models.PositiveSmallIntegerField(
        default=10,
        verbose_name='درصد کد تخفیف مقاله',
    )
    enterprise_project_count = models.PositiveIntegerField(
        default=0,
        verbose_name='تعداد پروژه‌های انترپرایز',
        help_text='تعداد پروژه‌های جامع انترپرایز (برای نمایش در بخش آمار)',
    )
    views_count = models.PositiveIntegerField(default=0, verbose_name='بازدید')
    read_time_minutes = models.PositiveIntegerField(
        default=5,
        verbose_name='زمان مطالعه (دقیقه)',
    )
    is_published = models.BooleanField(default=False, verbose_name='منتشر شده')
    published_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='تاریخ انتشار',
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ ایجاد')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='آخرین بروزرسانی')

    class Meta:
        verbose_name = 'مقاله'
        verbose_name_plural = 'مقالات'
        ordering = ['-published_at', '-created_at']
        indexes = [
            models.Index(fields=['is_published', '-published_at']),
        ]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        self.category = normalize_category(self.category)
        super().save(*args, **kwargs)

    def get_tags_list(self):
        return [t.strip() for t in self.tags.split(',') if t.strip()]

    def increment_views(self):
        self.views_count += 1
        self.save(update_fields=['views_count'])

    def get_absolute_url(self):
        # با استفاده از نام namespace ('blog') و نام URL ('detail')
        return reverse('blog:detail', kwargs={'slug': self.slug})


class BlogCouponClaim(models.Model):
    phone_number = models.CharField(max_length=11, unique=True, verbose_name='شماره موبایل')
    coupon_code = models.CharField(max_length=20, unique=True, verbose_name='کد تخفیف')
    discount_percent = models.PositiveSmallIntegerField(verbose_name='درصد تخفیف')
    post = models.ForeignKey(
        BlogPost,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='coupon_claims',
        verbose_name='مقاله درخواست‌کننده',
    )
    verified_at = models.DateTimeField(default=timezone.now, verbose_name='زمان تأیید شماره')
    expires_at = models.DateTimeField(null=True, blank=True, verbose_name='زمان انقضا کد تخفیف')

    class Meta:
        verbose_name = 'دریافت کد تخفیف وبلاگ'
        verbose_name_plural = 'دریافت‌های کد تخفیف وبلاگ'
        ordering = ['-verified_at']

    def __str__(self):
        return f'{self.phone_number} — {self.coupon_code}'


class Comment(models.Model):
    """کامنت مقاله."""

    post = models.ForeignKey(
        BlogPost,
        on_delete=models.CASCADE,
        related_name='comments',
        verbose_name='مقاله',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='blog_comments',
        verbose_name='کاربر',
    )
    body = CKEditor5Field(verbose_name='متن نظر', config_name='extends')
    is_approved = models.BooleanField(
        default=False,
        verbose_name='تأیید شده',
        help_text='کامنت باید توسط ادمین تأیید شود.',
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ ارسال')

    class Meta:
        verbose_name = 'نظر'
        verbose_name_plural = 'نظرات'
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['post', 'is_approved']),
        ]

    def __str__(self):
        return f'نظر {self.user} روی "{self.post.title[:40]}"'


class PodcastLike(models.Model):
    """پسندیدن یک اپیزود پادکست (قلب) توسط کاربر."""

    post = models.ForeignKey(
        BlogPost,
        on_delete=models.CASCADE,
        related_name='podcast_likes',
        verbose_name='اپیزود پادکست',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='podcast_likes',
        verbose_name='کاربر',
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ پسندیدن')

    class Meta:
        verbose_name = 'پسندیدن پادکست'
        verbose_name_plural = 'پسندیدن‌های پادکست'
        unique_together = ('post', 'user')
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user} — {self.post.pk}'


class PodcastComment(models.Model):
    """دیدگاه کاربر روی یک اپیزود پادکست."""

    post = models.ForeignKey(
        BlogPost,
        on_delete=models.CASCADE,
        related_name='podcast_comments',
        verbose_name='اپیزود پادکست',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='podcast_comments',
        verbose_name='کاربر',
    )
    body = CKEditor5Field(verbose_name='متن دیدگاه', config_name='extends')
    is_approved = models.BooleanField(
        default=True,
        verbose_name='تأیید شده',
        help_text='برای پنهان کردن دیدگاه از سایت، تیک آن را بردارید.',
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ ثبت')

    class Meta:
        verbose_name = 'دیدگاه پادکست'
        verbose_name_plural = 'دیدگاه‌های پادکست'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['post', 'is_approved']),
        ]

    def __str__(self):
        return f'{self.user} روی اپیزود {self.post.pk}'
