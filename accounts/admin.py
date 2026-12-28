"""
Admin: accounts
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import CustomUser, OTPCode, NewsletterSubscriber
from .permissions import staff_with_permissions


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ('phone_number', 'full_name', 'email', 'is_active', 'is_staff', 'date_joined')
    list_filter = ('is_active', 'is_staff', 'date_joined')
    search_fields = ('phone_number', 'full_name', 'email')
    ordering = ('-date_joined',)

    fieldsets = (
        ('اطلاعات ورود', {'fields': ('phone_number', 'password')}),
        ('اطلاعات شخصی', {'fields': ('full_name', 'email', 'avatar', 'bio')}),
        ('دسترسی‌ها', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('تاریخ‌ها', {'fields': ('date_joined', 'last_login')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('phone_number', 'full_name', 'password1', 'password2', 'is_staff', 'is_active'),
        }),
    )
    readonly_fields = ('date_joined', 'last_login')

    def get_search_results(self, request, queryset, search_term):
        queryset, may_have_duplicates = super().get_search_results(request, queryset, search_term)
        field_name = request.GET.get('field_name')
        if field_name == 'instructor':
            allowed = staff_with_permissions('courses', ['add_course', 'change_course'])
            queryset = queryset.filter(pk__in=allowed.values('pk'))
        elif field_name == 'author':
            allowed = staff_with_permissions('blog', ['add_blogpost', 'change_blogpost'])
            queryset = queryset.filter(pk__in=allowed.values('pk'))
        return queryset, may_have_duplicates


@admin.register(OTPCode)
class OTPCodeAdmin(admin.ModelAdmin):
    list_display = ('phone_number', 'code', 'created_at', 'expires_at', 'is_used')
    list_filter = ('is_used',)
    search_fields = ('phone_number',)
    readonly_fields = ('created_at', 'expires_at')


@admin.register(NewsletterSubscriber)
class NewsletterSubscriberAdmin(admin.ModelAdmin):
    list_display = ("email", "is_active", "discount_code", "subscribed_at", "unsubscribed_at", )
    list_filter = ('is_active',)
    search_fields = ('email',)
    