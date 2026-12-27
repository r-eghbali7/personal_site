"""بررسی گام‌به‌گام اتصال به درگاه پی‌پینگ.

اجرا:
    python manage.py payping_doctor
    python manage.py payping_doctor --return-url https://example.com/orders/payment/verify/
    python manage.py payping_doctor --dry-run
"""
import socket
from urllib.parse import urlparse

import requests
from django.conf import settings
from django.core.management.base import BaseCommand

from orders.views import payping_api_base, payping_error_message, payping_headers


class Command(BaseCommand):
    help = 'اتصال به پی‌پینگ را گام‌به‌گام بررسی می‌کند و علت خطا را نشان می‌دهد.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--return-url',
            default='https://example.com/payment/callback/',
            help='آدرس بازگشت برای تست (باید https باشد).',
        )
        parser.add_argument(
            '--amount', type=int, default=1000,
            help='مبلغ تست به تومان. پیش‌فرض ۱۰۰۰.',
        )
        parser.add_argument(
            '--dry-run', action='store_true',
            help='بدون ساخت پرداخت؛ فقط تنظیمات و اتصال شبکه را بررسی کن.',
        )

    def line(self, ok, text):
        mark = 'OK  ' if ok else 'FAIL'
        self.stdout.write(f'[{mark}] {text}')

    def handle(self, *args, **options):
        api_base = payping_api_base()
        token = getattr(settings, 'PAYPING_API_TOKEN', '')
        return_url = options['return_url']
        amount = options['amount']

        self.stdout.write('=== ۱) تنظیمات ===')
        self.line(bool(token), f'PAYPING_API_TOKEN تنظیم شده: {bool(token)} (طول: {len(token)})')
        self.line(token and not token.startswith('YOUR_'), 'توکن مقدار واقعی دارد (نه placeholder)')
        self.line(api_base.startswith('https://'), f'PAYPING_API_BASE: {api_base}')
        self.line(return_url.startswith('https://'), f'returnUrl برای تست: {return_url}')
        self.line(True, f'DEBUG: {settings.DEBUG}')
        self.stdout.write(f'       ALLOWED_HOSTS: {settings.ALLOWED_HOSTS}')
        if not token:
            self.stdout.write(self.style.ERROR('توکن خالی است؛ بقیه بررسی‌ها انجام نمی‌شود.'))
            return

        self.stdout.write('\n=== ۲) شبکه و DNS ===')
        host = urlparse(api_base).hostname
        try:
            addresses = sorted({item[4][0] for item in socket.getaddrinfo(host, 443)})
            self.line(True, f'DNS {host} -> {", ".join(addresses)}')
            fake = [ip for ip in addresses if ip.startswith('198.18.')]
            if fake:
                self.stdout.write(self.style.WARNING(
                    '       این آی‌پی‌ها جعلی هستند (VPN یا DNS محلی). ممکن است اتصال قطع شود.'
                ))
        except OSError as exc:
            self.line(False, f'DNS {host} شکست خورد: {exc}')
            return

        try:
            started = requests.get(api_base, timeout=10)
            self.line(True, f'HTTPS به {api_base} وصل شد (کد {started.status_code})')
        except requests.RequestException as exc:
            self.line(False, f'HTTPS به {api_base} وصل نشد: {exc}')
            return

        try:
            ip_response = requests.get('https://api.ipify.org', timeout=10)
            self.stdout.write(f'       آی‌پی خروجی این سرور: {ip_response.text.strip()}')
            self.stdout.write('       این آی‌پی باید در فهرست آی‌پی‌های مجاز توکن پی‌پینگ باشد.')
        except requests.RequestException:
            self.stdout.write('       آی‌پی خروجی سرور معلوم نشد (اتصال به api.ipify.org نشد).')

        if options['dry_run']:
            self.stdout.write('\nحالت dry-run: درخواست ساخت پرداخت فرستاده نشد.')
            return

        self.stdout.write('\n=== ۳) ساخت پرداخت آزمایشی ===')
        payload = {
            'amount': amount,
            'returnUrl': return_url,
            'description': 'تست payping_doctor',
            'clientRefId': 'doctor-test',
        }
        self.stdout.write(f'       درخواست: {payload}')
        try:
            response = requests.post(
                f'{api_base}/v3/pay',
                json=payload,
                headers=payping_headers(token),
                timeout=20,
            )
        except requests.RequestException as exc:
            self.line(False, f'درخواست فرستاده نشد: {exc}')
            return

        self.line(response.ok, f'کد پاسخ: {response.status_code}')
        self.stdout.write(f'       بدنه پاسخ: {response.text[:1000]}')
        error = payping_error_message(response.json() if response.content else {})
        if response.ok:
            data = response.json()
            self.line(True, f'paymentCode: {data.get("paymentCode")} | url: {data.get("url")}')
            self.stdout.write(self.style.SUCCESS('اتصال درگاه درست است. مشکل در جای دیگری است.'))
        else:
            self.stdout.write(self.style.ERROR(f'علت رد شدن: {error or "نامشخص"}'))
