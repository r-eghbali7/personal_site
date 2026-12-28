"""
ابزارهای دسترسی برای انتخاب نویسنده و مدرس در پنل ادمین.
فقط کاربرانی برمی‌گردند که فعال‌اند، به پنل دسترسی دارند و مجوز موردنظر را دارند.
"""
from django.contrib.auth.models import Permission
from django.db.models import Q

from .models import CustomUser


def staff_with_permissions(app_label, codenames, queryset=None, include_pk=None):
    """کاربران دارای مجوز موردنظر در اپ مشخص.

    include_pk برای این است که مقدار فعلی یک مطلب یا دوره در فرم باقی بماند.
    """
    qs = queryset if queryset is not None else CustomUser.objects.all()
    perms = Permission.objects.filter(
        content_type__app_label=app_label,
        codename__in=list(codenames),
    )
    condition = (
        Q(is_superuser=True)
        | Q(groups__permissions__in=perms)
        | Q(user_permissions__in=perms)
    )
    if include_pk:
        condition |= Q(pk=include_pk)
    return qs.filter(is_active=True, is_staff=True).filter(condition).distinct()


def current_object_id(request):
    """شناسه شیء در حال ویرایش در پنل ادمین (اگر باشد)."""
    match = getattr(request, 'resolver_match', None)
    if not match:
        return None
    return match.kwargs.get('object_id')
