"""
Middleware: هدر noindex برای مسیرهای خصوصی.

مسیرهای حساب کاربری، سفارش‌ها و تیکت‌ها نباید در گوگل ایندکس شوند.
این هدر روی همهٔ پاسخ‌ها (صفحه، ریدایرکت، خطا) گذاشته می‌شود.
"""

NOINDEX_PATHS = ('/accounts/', '/orders/', '/tickets/')


class PrivatePathsNoIndexMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith(NOINDEX_PATHS):
            response['X-Robots-Tag'] = 'noindex, nofollow'
        return response
