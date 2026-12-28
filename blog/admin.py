"""
Admin: blog
"""

from django.contrib import admin

from accounts.permissions import current_object_id, staff_with_permissions
from .models import BlogCouponClaim, BlogPost, Comment, PodcastComment, PodcastLike


class CommentInline(admin.TabularInline):
    model = Comment
    extra = 0
    readonly_fields = ('user', 'created_at')
    fields = ('user', 'body', 'is_approved', 'created_at')


@admin.register(BlogPost)
class BlogPostAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'category', 'is_published', 'views_count', 'published_at')
    list_filter = ('is_published', 'category', 'published_at')
    search_fields = ('title', 'content', 'author__phone_number')
    prepopulated_fields = {'slug': ('title',)}
    list_editable = ('is_published',)
    inlines = [CommentInline]
    readonly_fields = ('views_count', 'created_at', 'updated_at')

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'author':
            object_id = current_object_id(request)
            include_pk = None
            if object_id:
                include_pk = BlogPost.objects.filter(pk=object_id).values_list('author_id', flat=True).first()
            kwargs['queryset'] = staff_with_permissions(
                'blog', ['add_blogpost', 'change_blogpost'], include_pk=include_pk,
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    fieldsets = (
        (None, {'fields': ('title', 'slug', 'summary', 'content', 'thumbnail', 'author', 'category', 'tags')}),
        ('پیشنهادهای مرتبط', {'fields': (
            'architecture_quiz_title',
            'architecture_quiz_description',
            'podcast_title',
            'podcast_description',
            'podcast_audio_url',
            'podcast_duration_minutes',
            'coupon_discount_percent',
        )}),
        ('انتشار و آمار', {'fields': ('read_time_minutes', 'is_published', 'published_at', 'views_count', 'created_at', 'updated_at')}),
    )


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ('user', 'post', 'is_approved', 'created_at')
    list_filter = ('is_approved', 'created_at')
    list_editable = ('is_approved',)
    search_fields = ('user__phone_number', 'body')


@admin.register(BlogCouponClaim)
class BlogCouponClaimAdmin(admin.ModelAdmin):
    list_display = ('phone_number', 'coupon_code', 'discount_percent', 'post', 'verified_at')
    list_filter = ('discount_percent', 'verified_at')
    search_fields = ('phone_number', 'coupon_code')
    readonly_fields = ('phone_number', 'coupon_code', 'discount_percent', 'post', 'verified_at')


@admin.register(PodcastComment)
class PodcastCommentAdmin(admin.ModelAdmin):
    list_display = ('user', 'post', 'is_approved', 'created_at')
    list_filter = ('is_approved', 'created_at')
    list_editable = ('is_approved',)
    search_fields = ('user__phone_number', 'user__full_name', 'body', 'post__title')
    readonly_fields = ('created_at',)


@admin.register(PodcastLike)
class PodcastLikeAdmin(admin.ModelAdmin):
    list_display = ('post', 'user', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('user__phone_number', 'user__full_name', 'post__title')
    readonly_fields = ('created_at',)
