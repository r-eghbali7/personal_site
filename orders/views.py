"""Views: cart and payment workflows."""
import json
import logging
import uuid
from decimal import Decimal

import requests

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction as db_transaction
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from courses.models import Course, Enrollment
from .models import Cart, CartItem, Coupon, CouponRedemption, Order, OrderItem, Transaction


logger = logging.getLogger('orders.payment')


def get_cart(request):
    if request.user.is_authenticated:
        cart, _ = Cart.objects.get_or_create(user=request.user)
        return cart
    if not request.session.session_key:
        request.session.create()
    cart, _ = Cart.objects.get_or_create(session_key=request.session.session_key)
    return cart


def safe_next_url(request):
    """آدرس بازگشت معتبر (همان دامنه) را برمی‌گرداند؛ در غیر این صورت خالی."""
    next_url = request.POST.get('next') or ''
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return ''


def cart_summary(cart, user):
    """مبالغ سبد خرید به‌همراه وضعیت کد تخفیف اعمال‌شده."""
    subtotal = cart.get_subtotal()
    coupon = cart.coupon if cart.coupon_id else None
    discount = Decimal('0')
    coupon_error = ''
    if coupon is not None:
        value, coupon_error = coupon.validate_for_cart(cart, user)
        discount = value or Decimal('0')
    return {
        'subtotal': subtotal,
        'discount': discount,
        'payable': max(subtotal - discount, Decimal('0')),
        'coupon': coupon,
        'coupon_error': coupon_error,
    }


def redeem_coupon(order):
    """ثبت استفاده موفق از کد تخفیف و افزایش شمارنده استفاده."""
    if not order.coupon_id or order.discount_amount <= 0:
        return
    redemption, created = CouponRedemption.objects.get_or_create(
        coupon_id=order.coupon_id,
        order=order,
        defaults={'user': order.user, 'discount_amount': order.discount_amount},
    )
    if created:
        Coupon.objects.filter(pk=order.coupon_id).update(used_count=F('used_count') + 1)


def complete_paid_order(order):
    """پایان موفق سفارش: ثبت‌نام دوره‌ها، پاک کردن سبد و مصرف کد تخفیف."""
    with db_transaction.atomic():
        order.status = 'paid'
        order.save(update_fields=['status', 'updated_at'])
        for item in order.items.select_related('course'):
            Enrollment.objects.update_or_create(
                user=order.user,
                course=item.course,
                defaults={'is_active': True},
            )
            CartItem.objects.filter(cart__user=order.user, course=item.course).delete()
        Cart.objects.filter(user=order.user).update(coupon=None)
        redeem_coupon(order)


class CartView(View):
    def get(self, request):
        cart = get_cart(request)
        return render(request, 'cart.html', {
            'cart': cart,
            'items': cart.items.select_related('course'),
            **cart_summary(cart, request.user),
        })


class ApplyCouponView(View):
    def post(self, request):
        code = (request.POST.get('code') or '').strip()
        next_url = safe_next_url(request) or reverse('orders:cart')
        cart = get_cart(request)
        if not code:
            messages.error(request, 'لطفاً کد تخفیف را وارد کنید.')
            return redirect(next_url)
        coupon = Coupon.objects.filter(code__iexact=code).first()
        if coupon is None:
            messages.error(request, 'کد تخفیف وارد‌شده معتبر نیست.')
            return redirect(next_url)
        discount, error = coupon.validate_for_cart(cart, request.user)
        if error:
            messages.error(request, error)
            return redirect(next_url)
        cart.coupon = coupon
        cart.save(update_fields=['coupon'])
        messages.success(
            request,
            f'کد تخفیف «{coupon.code}» اعمال شد و {discount:,.0f} تومان از مبلغ سبد کم شد.',
        )
        return redirect(next_url)


class RemoveCouponView(View):
    def post(self, request):
        cart = get_cart(request)
        if cart.coupon_id:
            cart.coupon = None
            cart.save(update_fields=['coupon'])
            messages.error(request, 'کد تخفیف از سبد خرید حذف شد.')
        return redirect(safe_next_url(request) or reverse('orders:cart'))


class AddToCartView(View):
    def post(self, request, course_id):
        course = get_object_or_404(Course, pk=course_id, is_published=True)
        if course.is_free:
            if not request.user.is_authenticated:
                return redirect(f"{reverse('accounts:login')}?next={request.path}")
            Enrollment.objects.get_or_create(user=request.user, course=course)
            messages.success(request, 'ثبت‌نام دوره رایگان با موفقیت انجام شد.')
            return redirect('courses:detail', slug=course.slug)
        if course.is_enrolled(request.user):
            messages.info(request, 'این دوره رایگان است یا قبلاً به آن دسترسی دارید.')
            return redirect('courses:detail', slug=course.slug)
        cart = get_cart(request)
        CartItem.objects.get_or_create(
            cart=cart,
            course=course,
            defaults={'price_snapshot': course.final_price},
        )
        messages.success(request, 'دوره به سبد خرید اضافه شد.')
        return redirect('orders:cart')


class RemoveFromCartView(View):
    def post(self, request, item_id):
        cart = get_cart(request)
        get_object_or_404(CartItem, pk=item_id, cart=cart).delete()
        messages.error(request, 'دوره از سبد خرید حذف شد.')
        if cart.coupon_id:
            _discount, error = cart.coupon.validate_for_cart(cart, request.user)
            if error:
                cart.coupon = None
                cart.save(update_fields=['coupon'])
                messages.warning(request, 'با حذف این دوره، کد تخفیف از سبد خرید برداشته شد.')
        return redirect('orders:cart')


class CheckoutView(LoginRequiredMixin, View):
    def get(self, request):
        cart = get_cart(request)
        items = cart.items.select_related('course')
        if not items.exists():
            messages.info(request, 'سبد خرید شما خالی است.')
            return redirect('orders:cart')
        return render(request, 'checkout.html', {
            'items': items,
            **cart_summary(cart, request.user),
        })


class PaymentRequestView(LoginRequiredMixin, View):
    def post(self, request):
        cart = get_cart(request)
        items = list(cart.items.select_related('course'))
        if not items:
            messages.error(request, 'سبد خرید شما خالی است.')
            return redirect('orders:cart')

        subtotal = sum((item.course.final_price for item in items), Decimal('0'))
        coupon = cart.coupon if cart.coupon_id else None
        discount = Decimal('0')
        if coupon is not None:
            discount_value, error = coupon.validate_for_cart(cart, request.user)
            if error:
                cart.coupon = None
                cart.save(update_fields=['coupon'])
                messages.error(request, error)
                return redirect('orders:cart')
            discount = discount_value
        payable = max(subtotal - discount, Decimal('0'))

        if payable <= 0:
            order = Order.objects.create(
                user=request.user,
                coupon=coupon,
                subtotal_amount=subtotal,
                discount_amount=discount,
                total_amount=payable,
            )
            OrderItem.objects.bulk_create([
                OrderItem(order=order, course=item.course, price=item.course.final_price)
                for item in items
            ])
            complete_paid_order(order)
            messages.success(
                request,
                'با کد تخفیف اعمال‌شده مبلغ قابل پرداخت صفر شد و ثبت‌نام شما تکمیل شد.',
            )
            return redirect('orders:payment_success')

        api_token = getattr(settings, 'PAYPING_API_TOKEN', '')
        if not api_token or api_token.startswith('YOUR_'):
            logger.error(
                'PayPing token is missing or placeholder: token_set=%s token_len=%s',
                bool(api_token), len(api_token),
            )
            messages.error(request, 'درگاه پرداخت هنوز پیکربندی نشده است.')
            return redirect('orders:checkout')

        order = Order.objects.create(
            user=request.user,
            coupon=coupon,
            subtotal_amount=subtotal,
            discount_amount=discount,
            total_amount=payable,
        )
        OrderItem.objects.bulk_create([
            OrderItem(order=order, course=item.course, price=item.course.final_price)
            for item in items
        ])
        callback_url = payment_callback_url(request)
        client_ref_id = f'order-{order.pk}-{uuid.uuid4().hex[:12]}'
        api_base = payping_api_base()
        logger.info(
            'PayPing create start: order=%s amount=%s api_base=%s returnUrl=%s clientRefId=%s',
            order.pk, int(payable), api_base, callback_url, client_ref_id,
        )
        response = None
        try:
            response = requests.post(
                f'{api_base}/v3/pay',
                json={
                    'amount': int(payable),
                    'returnUrl': callback_url,
                    'payerIdentity': request.user.phone_number or '',
                    'payerName': getattr(request.user, 'full_name', '') or request.user.phone_number,
                    'description': f'پرداخت سفارش #{order.pk}',
                    'clientRefId': client_ref_id,
                },
                headers=payping_headers(api_token),
                timeout=15,
            )
            payload = response.json() if response.content else {}
        except (requests.RequestException, ValueError) as exc:
            logger.exception('PayPing create request failed: order=%s error=%s', order.pk, exc)
            payload = {}
        logger.info(
            'PayPing create response: order=%s status=%s body=%s',
            order.pk,
            getattr(response, 'status_code', None),
            (response.text[:1500] if response is not None else 'no response'),
        )
        if not isinstance(payload, dict):
            payload = {}
        payment_code = payload.get('paymentCode')
        payment_url = payload.get('url')
        if response is not None and response.ok and payment_code and payment_url:
            Transaction.objects.create(
                order=order,
                authority=client_ref_id,
                payment_code=payment_code,
                amount=int(payable),
            )
            logger.info(
                'PayPing payment created: order=%s paymentCode=%s redirect=%s',
                order.pk, payment_code, payment_url,
            )
            return redirect(payment_url)

        order.status = 'failed'
        order.save(update_fields=['status', 'updated_at'])
        error_message = payment_request_error_message(
            payload, getattr(response, 'status_code', None),
        )
        logger.error(
            'PayPing payment request rejected: order=%s status=%s message=%s',
            order.pk, getattr(response, 'status_code', None), error_message,
        )
        messages.error(request, error_message)
        return redirect('orders:checkout')


def payping_error_message(payload):
    """پیام خطای خام پاسخ پی‌پینگ را برمی‌گرداند."""
    if not isinstance(payload, dict):
        return ''
    for key in ('detail', 'title', 'message'):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    meta_data = payload.get('metaData')
    if isinstance(meta_data, dict):
        errors = meta_data.get('errors')
        if isinstance(errors, list):
            for item in errors:
                if isinstance(item, dict) and item.get('message'):
                    return str(item.get('message'))
    return ''


def payment_callback_url(request):
    """آدرس بازگشت به درگاه؛ پی‌پینگ فقط نشانی https را می‌پذیرد."""
    callback_url = request.build_absolute_uri(reverse('orders:payment_verify'))
    if not callback_url.startswith('https://') and not settings.DEBUG:
        callback_url = 'https://' + callback_url.split('://', 1)[-1]
    return callback_url


def payment_request_error_message(payload, status_code=None):
    """پیام مناسب برای کاربر وقتی ساخت پرداخت ناموفق است."""
    raw_error = payping_error_message(payload)
    payping_code = None
    if isinstance(payload, dict) and isinstance(payload.get('metaData'), dict):
        payping_code = payload['metaData'].get('code')

    if status_code == 401:
        message = (
            'توکن پی‌پینگ تأیید نشده یا منقضی شده است. وضعیت توکن را در پنل پی‌پینگ بررسی کنید.'
        )
    elif status_code == 403:
        message = (
            'پی‌پینگ دسترسی این درخواست را رد کرد. دسترسی ساخت پرداخت (pay:write) و '
            'فهرست آی‌پی‌های مجاز توکن را در پنل پی‌پینگ بررسی کنید.'
        )
    elif payping_code == 105:
        message = (
            'آدرس بازگشت پذیرفته نشد. باید با https باشد و با دامنه ثبت‌شده در پنل پی‌پینگ '
            'یکی باشد.'
        )
    elif payping_code == 102:
        message = 'درگاه پرداخت فعالی برای این حساب در پی‌پینگ پیدا نشد.'
    elif payping_code == 103:
        message = 'توکن احراز هویت پی‌پینگ تأیید نشد.'
    elif payping_code == 104:
        message = 'مبلغ برای توکن آزمایشی پی‌پینگ مجاز نیست.'
    elif 'ip' in raw_error.lower():
        message = (
            'درگاه پرداخت درخواست این سرور را نپذیرفت. آی‌پی سرور باید در پنل پی‌پینگ '
            'در فهرست آی‌پی‌های مجاز باشد.'
        )
    else:
        message = 'ارتباط با درگاه پرداخت برقرار نشد. دوباره تلاش کنید.'
    if raw_error and settings.DEBUG:
        message = f'{message} (پاسخ پی‌پینگ: {raw_error})'
    return message


def payping_api_base():
    return getattr(settings, 'PAYPING_API_BASE', 'https://api.payping.ir').rstrip('/')


def payping_headers(api_token):
    return {
        'Authorization': f'Bearer {api_token}',
        'Accept': 'application/json',
        'Content-Type': 'application/json',
    }


def mark_transaction_failed(transaction_record):
    transaction_record.status = 'failed'
    transaction_record.save(update_fields=['status', 'updated_at'])
    transaction_record.order.status = 'failed'
    transaction_record.order.save(update_fields=['status', 'updated_at'])


@method_decorator(csrf_exempt, name='dispatch')
class PaymentVerifyView(View):
    """بازگشت کاربر از درگاه پی‌پینگ؛ نتیجه به‌صورت POST به این آدرس فرستاده می‌شود."""

    def get(self, request):
        return self.handle_callback(request, request.GET)

    def post(self, request):
        return self.handle_callback(request, request.POST)

    def handle_callback(self, request, params):
        logger.info(
            'PayPing callback received: method=%s params=%s',
            request.method, dict(params.items()),
        )
        data = {}
        raw_data = params.get('data') or ''
        if raw_data:
            try:
                parsed = json.loads(raw_data)
            except ValueError:
                parsed = None
            if isinstance(parsed, dict):
                data = parsed

        def field(*names):
            """مقدار اولین فیلد موجود را از فرم یا رشته JSON برمی‌گرداند."""
            for name in names:
                value = params.get(name)
                if value in (None, '') and name in data:
                    value = data.get(name)
                if value not in (None, ''):
                    return str(value)
            return ''

        status_value = field('status')
        payment_code = field('paymentCode', 'paymentcode', 'code')
        client_ref_id = field('clientRefId', 'clientrefid')

        transaction_record = None
        if payment_code:
            transaction_record = Transaction.objects.select_related('order').filter(
                payment_code=payment_code,
            ).first()
        if transaction_record is None and client_ref_id:
            transaction_record = Transaction.objects.select_related('order').filter(
                authority=client_ref_id,
            ).first()
        if transaction_record is None:
            logger.warning(
                'PayPing callback has no matching transaction: paymentCode=%s clientRefId=%s',
                payment_code, client_ref_id,
            )
            return redirect('orders:payment_failed')
        if transaction_record.status == 'success':
            return redirect('orders:payment_success')
        if status_value not in ('', '1', 'OK', 'ok'):
            logger.warning(
                'PayPing callback status is not successful: order=%s status=%s errorCode=%s',
                transaction_record.order_id, status_value, params.get('errorCode'),
            )
            mark_transaction_failed(transaction_record)
            return redirect('orders:payment_failed')

        payment_code = payment_code or transaction_record.payment_code
        if not payment_code:
            mark_transaction_failed(transaction_record)
            return redirect('orders:payment_failed')
        payment_ref_id = field('paymentRefId', 'paymentrefid', 'refId', 'refid')
        if not payment_ref_id:
            payment_ref_id = transaction_record.payment_ref_id
        if payment_ref_id:
            transaction_record.payment_ref_id = payment_ref_id
            transaction_record.save(update_fields=['payment_ref_id', 'updated_at'])

        api_token = getattr(settings, 'PAYPING_API_TOKEN', '')
        if not api_token:
            logger.error(
                'PayPing verify skipped: token is missing. order=%s',
                transaction_record.order_id,
            )
            messages.error(request, 'تأیید پرداخت انجام نشد. لطفاً با پشتیبانی تماس بگیرید.')
            return redirect('orders:payment_failed')

        payload = {}
        response = None
        for _attempt in range(3):
            try:
                response = requests.post(
                    f'{payping_api_base()}/v3/pay/verify',
                    json={
                        'paymentRefId': int(payment_ref_id or 0),
                        'paymentCode': payment_code,
                        'amount': int(transaction_record.amount),
                    },
                    headers=payping_headers(api_token),
                    timeout=15,
                )
                payload = response.json() if response.content else {}
            except (requests.RequestException, ValueError) as exc:
                logger.exception(
                    'PayPing verify request failed: order=%s error=%s',
                    transaction_record.order_id, exc,
                )
                response = None
                break
            logger.info(
                'PayPing verify response: order=%s attempt=%s status=%s body=%s',
                transaction_record.order_id, _attempt + 1,
                response.status_code, response.text[:1500],
            )
            if response.status_code not in (202, 502):
                break

        if response is None:
            logger.error('PayPing verify: no response. order=%s', transaction_record.order_id)
            messages.error(request, 'ارتباط با درگاه قطع شد. اگر مبلغ کسر شده، با پشتیبانی تماس بگیرید.')
            return redirect('orders:payment_failed')
        if not isinstance(payload, dict):
            payload = {}
        if response.status_code in (202, 502):
            messages.info(request, 'تأیید پرداخت در حال پردازش است. چند دقیقه دیگر دوباره بررسی کنید.')
            return redirect('orders:payment_failed')

        already_verified = False
        if response.status_code == 409:
            meta_data = payload.get('metaData') or {}
            already_verified = isinstance(meta_data, dict) and meta_data.get('code') == 110

        if not response.ok and not already_verified:
            logger.error(
                'PayPing verify rejected: order=%s status=%s body=%s',
                transaction_record.order_id, response.status_code, response.text[:1500],
            )
            mark_transaction_failed(transaction_record)
            return redirect('orders:payment_failed')

        if not already_verified:
            try:
                verified_amount = int(payload.get('amount'))
            except (TypeError, ValueError):
                verified_amount = None
            verified_client_ref = payload.get('clientRefId')
            amount_mismatch = (
                verified_amount is not None
                and verified_amount != int(transaction_record.amount)
            )
            client_ref_mismatch = (
                verified_client_ref
                and str(verified_client_ref) != transaction_record.authority
            )
            if amount_mismatch or client_ref_mismatch:
                logger.error(
                    'PayPing verify mismatch: order=%s expected_amount=%s '
                    'verified_amount=%s expected_client_ref=%s verified_client_ref=%s',
                    transaction_record.order_id, transaction_record.amount,
                    verified_amount, transaction_record.authority, verified_client_ref,
                )
                mark_transaction_failed(transaction_record)
                return redirect('orders:payment_failed')

        ref_id = payload.get('paymentRefId') or payment_ref_id or payment_code
        with db_transaction.atomic():
            transaction_record.status = 'success'
            transaction_record.ref_id = str(ref_id or '')
            transaction_record.save(update_fields=['status', 'ref_id', 'payment_ref_id', 'updated_at'])
            complete_paid_order(transaction_record.order)
        logger.info(
            'PayPing payment verified: order=%s paymentCode=%s refId=%s',
            transaction_record.order_id, payment_code, ref_id,
        )
        return redirect('orders:payment_success')


class PaymentSuccessView(View):
    def get(self, request):
        return render(request, 'payment_success.html')


class PaymentFailedView(View):
    def get(self, request):
        return render(request, 'payment_failed.html')


