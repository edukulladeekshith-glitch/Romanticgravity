import json
from decimal import Decimal
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST
from store.models import Product
from .context_processors import get_or_create_cart
from .models import (
    Cart,
    CartItem,
    CustomerProfile,
    DiscountUsage,
    Order,
    OrderItem,
    WishlistItem,
)
from .services import (
    build_cart_whatsapp_url,
    compute_cart_totals,
    create_razorpay_order,
    serialize_cart_summary,
    verify_razorpay_signature,
)

User = get_user_model()


def _parse_payload(request) -> dict:
    if request.content_type == 'application/json':
        try:
            return json.loads(request.body.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            return {}
    return request.POST


def _merge_session_cart_into_user(request, user) -> None:
    session_key = request.session.session_key
    if not session_key:
        return
    session_cart = Cart.objects.filter(session_key=session_key, user__isnull=True).first()
    if not session_cart:
        return
    user_cart, _ = Cart.objects.get_or_create(user=user)
    if user_cart.id == session_cart.id:
        return
    for s_item in session_cart.items.select_related('product'):
        u_item, created = CartItem.objects.get_or_create(
            cart=user_cart,
            product=s_item.product,
            defaults={'quantity': s_item.quantity},
        )
        if not created:
            u_item.quantity = min(s_item.product.stock or 99, u_item.quantity + s_item.quantity)
            u_item.save(update_fields=['quantity'])
    session_cart.delete()


def cart_view(request):
    cart = get_or_create_cart(request)
    totals = compute_cart_totals(cart)
    return render(
        request,
        'orders/cart.html',
        {
            'cart': cart,
            'totals': totals,
            'whatsapp_cart_url': build_cart_whatsapp_url(request, cart),
        },
    )


def _apply_cart_mutation(cart: Cart, action: str, product_id: int, quantity: int = 1) -> tuple[bool, str]:
    product = get_object_or_404(Product, id=product_id, is_active=True)

    if action == 'remove' or (action == 'update' and quantity <= 0):
        CartItem.objects.filter(cart=cart, product=product).delete()
        return True, f'Removed {product.name} from your shopping bag.'

    if product.stock <= 0:
        return False, f'{product.name} is currently out of stock.'

    qty = max(1, min(int(quantity), product.stock))

    if action == 'add':
        item, created = CartItem.objects.get_or_create(
            cart=cart,
            product=product,
            defaults={'quantity': qty},
        )
        if not created:
            item.quantity = min(product.stock, item.quantity + qty)
            item.save(update_fields=['quantity'])
        return True, f'Added {product.name} to your shopping bag.'

    if action == 'update':
        item, _ = CartItem.objects.get_or_create(cart=cart, product=product, defaults={'quantity': qty})
        item.quantity = qty
        item.save(update_fields=['quantity'])
        return True, 'Shopping bag updated.'

    return False, 'Unsupported cart action.'


@require_POST
def cart_add(request):
    cart = get_or_create_cart(request)
    data = _parse_payload(request)
    try:
        product_id = int(data.get('product_id'))
        quantity = int(data.get('quantity') or 1)
    except (TypeError, ValueError):
        return JsonResponse({'ok': False, 'message': 'Invalid product or quantity.'}, status=400)

    ok, msg = _apply_cart_mutation(cart, 'add', product_id, quantity)
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.content_type == 'application/json'

    if is_ajax:
        status = 200 if ok else 400
        return JsonResponse({'ok': ok, 'message': msg, 'cart': serialize_cart_summary(cart)}, status=status)

    if ok:
        messages.success(request, msg)
        if data.get('buy_now') in ('1', 'true', True):
            return redirect('orders:checkout')
    else:
        messages.error(request, msg)
    return redirect(request.META.get('HTTP_REFERER') or 'orders:cart')


@require_POST
def cart_update(request):
    cart = get_or_create_cart(request)
    data = _parse_payload(request)
    try:
        product_id = int(data.get('product_id'))
        quantity = int(data.get('quantity') or 0)
    except (TypeError, ValueError):
        return redirect('orders:cart')

    ok, msg = _apply_cart_mutation(cart, 'update', product_id, quantity)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.content_type == 'application/json':
        return JsonResponse({'ok': ok, 'message': msg, 'cart': serialize_cart_summary(cart)}, status=200 if ok else 400)
    if ok:
        messages.success(request, msg)
    else:
        messages.error(request, msg)
    return redirect('orders:cart')


@require_POST
def cart_remove(request):
    cart = get_or_create_cart(request)
    data = _parse_payload(request)
    try:
        product_id = int(data.get('product_id'))
    except (TypeError, ValueError):
        return redirect('orders:cart')
    ok, msg = _apply_cart_mutation(cart, 'remove', product_id, 0)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.content_type == 'application/json':
        return JsonResponse({'ok': ok, 'message': msg, 'cart': serialize_cart_summary(cart)})
    messages.info(request, msg)
    return redirect('orders:cart')


@require_http_methods(['GET', 'POST'])
def api_cart(request):
    cart = get_or_create_cart(request)
    if request.method == 'GET':
        code = request.GET.get('discount_code', '')
        return JsonResponse({'ok': True, 'cart': serialize_cart_summary(cart, code)})

    data = _parse_payload(request)
    action = (data.get('action') or 'add').strip()
    try:
        product_id = int(data.get('product_id'))
        quantity = int(data.get('quantity') or 1)
    except (TypeError, ValueError):
        return JsonResponse({'ok': False, 'message': 'Invalid product_id or quantity.'}, status=400)

    ok, msg = _apply_cart_mutation(cart, action, product_id, quantity)
    return JsonResponse({'ok': ok, 'message': msg, 'cart': serialize_cart_summary(cart)}, status=200 if ok else 400)


@require_POST
def api_validate_discount(request):
    cart = get_or_create_cart(request)
    data = _parse_payload(request)
    code = (data.get('code') or '').strip()
    if not code:
        totals = compute_cart_totals(cart)
        return JsonResponse({
            'ok': False,
            'message': 'Please enter a discount code.',
            'discount_amount': 0.0,
            'shipping_amount': float(totals['shipping_amount']),
            'final_total': float(totals['final_total']),
        }, status=400)

    totals = compute_cart_totals(cart, code)
    return JsonResponse({
        'ok': totals['discount_valid'],
        'code': totals['discount_code'],
        'message': totals['discount_message'],
        'subtotal': float(totals['subtotal']),
        'discount_amount': float(totals['discount_amount']),
        'shipping_amount': float(totals['shipping_amount']),
        'final_total': float(totals['final_total']),
    }, status=200 if totals['discount_valid'] else 400)


def _finalize_stock_and_usage(order: Order) -> None:
    """Decrement product inventory and record discount usage atomically after confirmed order/payment."""
    for o_item in order.items.select_related('product'):
        if o_item.product:
            prod = Product.objects.select_for_update().get(id=o_item.product_id)
            prod.stock = max(0, prod.stock - o_item.quantity)
            prod.popularity_score += o_item.quantity
            prod.save(update_fields=['stock', 'popularity_score'])

    if order.discount_code and order.discount_amount > 0:
        DiscountUsage.objects.create(
            discount_code=order.discount_code,
            user=order.user,
            order=order,
            amount_discounted=order.discount_amount,
        )


def _create_order_from_cart(request, cart: Cart, data: dict) -> tuple[bool, dict, int]:
    """Validate customer details, inventory, discount, and initialize Order (COD or Razorpay)."""
    required_fields = [
        ('customer_name', 'Full name'),
        ('customer_phone', 'Mobile number'),
        ('customer_email', 'Email address'),
        ('delivery_address', 'Delivery address'),
        ('city', 'City'),
        ('state', 'State'),
        ('pin_code', 'PIN code'),
    ]
    cleaned = {}
    for field, label in required_fields:
        val = (data.get(field) or '').strip()
        if not val:
            return False, {'ok': False, 'message': f'{label} is required.'}, 400
        cleaned[field] = val

    pin_digits = ''.join(ch for ch in cleaned['pin_code'] if ch.isdigit())
    if len(pin_digits) < 5 or len(pin_digits) > 8:
        return False, {'ok': False, 'message': 'Please enter a valid PIN code.'}, 400

    payment_method = (data.get('payment_method') or Order.PAYMENT_COD).strip().lower()
    if payment_method not in (Order.PAYMENT_RAZORPAY, Order.PAYMENT_COD):
        return False, {'ok': False, 'message': 'Invalid payment method selected.'}, 400

    discount_code_input = (data.get('discount_code') or '').strip()
    order_notes = (data.get('order_notes') or '').strip()

    with transaction.atomic():
        totals = compute_cart_totals(cart, discount_code_input)
        items = totals['items']
        if not items:
            return False, {'ok': False, 'message': 'Your shopping bag is empty.'}, 400

        if discount_code_input and not totals['discount_valid']:
            return False, {'ok': False, 'message': totals['discount_message']}, 400

        for item in items:
            locked_prod = Product.objects.select_for_update().get(id=item.product_id)
            if not locked_prod.is_active or locked_prod.stock < item.quantity:
                return False, {
                    'ok': False,
                    'message': f'Sorry, only {locked_prod.stock} unit(s) available for {locked_prod.name}.',
                }, 400

        order = Order.objects.create(
            user=request.user if request.user.is_authenticated else None,
            customer_name=cleaned['customer_name'],
            customer_email=cleaned['customer_email'],
            customer_phone=cleaned['customer_phone'],
            delivery_address=cleaned['delivery_address'],
            city=cleaned['city'],
            state=cleaned['state'],
            pin_code=cleaned['pin_code'],
            order_notes=order_notes,
            subtotal=totals['subtotal'],
            discount_code=totals['discount_obj'],
            discount_code_text=totals['discount_code'],
            discount_amount=totals['discount_amount'],
            shipping_amount=totals['shipping_amount'],
            final_total=totals['final_total'],
            status=Order.STATUS_PROCESSING if payment_method == Order.PAYMENT_COD else Order.STATUS_PENDING,
            payment_method=payment_method,
            payment_status=Order.PAY_STATUS_COD_DUE if payment_method == Order.PAYMENT_COD else Order.PAY_STATUS_PENDING,
        )

        for item in items:
            OrderItem.objects.create(
                order=order,
                product=item.product,
                product_name=item.product.name,
                product_sku=item.product.sku,
                quantity=item.quantity,
                price_at_purchase=item.unit_price,
            )

        if payment_method == Order.PAYMENT_COD:
            _finalize_stock_and_usage(order)
            cart.items.all().delete()
            return True, {
                'ok': True,
                'payment_method': Order.PAYMENT_COD,
                'order_number': order.order_number,
                'confirmation_url': reverse('orders:order_confirmation', kwargs={'order_number': order.order_number}),
            }, 200

        # Razorpay server-side order creation (never trusts client amounts, never marks paid early)
        rp_ok, rp_data = create_razorpay_order(order.order_number, order.final_total)
        if not rp_ok:
            order.payment_status = Order.PAY_STATUS_FAILED
            order.status = Order.STATUS_CANCELLED
            order.save(update_fields=['payment_status', 'status'])
            return False, {'ok': False, 'message': rp_data.get('error', 'Payment initialization failed.')}, 400

        order.razorpay_order_id = rp_data['razorpay_order_id']
        order.save(update_fields=['razorpay_order_id'])
        return True, {
            'ok': True,
            'payment_method': Order.PAYMENT_RAZORPAY,
            'order_number': order.order_number,
            'razorpay_order_id': rp_data['razorpay_order_id'],
            'razorpay_key_id': rp_data['key_id'],
            'amount_paise': rp_data['amount_paise'],
            'customer_name': order.customer_name,
            'customer_email': order.customer_email,
            'customer_phone': order.customer_phone,
        }, 200


def checkout_view(request):
    cart = get_or_create_cart(request)
    totals = compute_cart_totals(cart)
    if not totals['items']:
        messages.info(request, 'Your shopping bag is currently empty. Add a saree to proceed to checkout.')
        return redirect('store:shop')

    initial = {}
    if request.user.is_authenticated:
        profile = getattr(request.user, 'customer_profile', None)
        initial = {
            'customer_name': (profile.full_name if profile else '') or request.user.get_full_name() or request.user.username,
            'customer_email': (profile.email if profile else '') or request.user.email,
            'customer_phone': profile.phone if profile else '',
            'delivery_address': profile.default_address if profile else '',
            'city': profile.city if profile else '',
            'state': profile.state if profile else '',
            'pin_code': profile.pin_code if profile else '',
        }

    razorpay_configured = bool(getattr(settings, 'RAZORPAY_KEY_ID', '').strip() and getattr(settings, 'RAZORPAY_KEY_SECRET', '').strip())

    return render(
        request,
        'orders/checkout.html',
        {
            'cart': cart,
            'totals': totals,
            'initial': initial,
            'razorpay_configured': razorpay_configured,
        },
    )


@require_POST
def api_checkout(request):
    cart = get_or_create_cart(request)
    data = _parse_payload(request)
    ok, response_data, status_code = _create_order_from_cart(request, cart, data)
    return JsonResponse(response_data, status=status_code)


@require_POST
def api_verify_payment(request):
    data = _parse_payload(request)
    order_number = (data.get('order_number') or '').strip()
    razorpay_order_id = (data.get('razorpay_order_id') or '').strip()
    razorpay_payment_id = (data.get('razorpay_payment_id') or '').strip()
    razorpay_signature = (data.get('razorpay_signature') or '').strip()

    order = get_object_or_404(Order, order_number=order_number)
    if order.razorpay_order_id != razorpay_order_id:
        return JsonResponse({'ok': False, 'message': 'Order mismatch during verification.'}, status=400)

    if not verify_razorpay_signature(razorpay_order_id, razorpay_payment_id, razorpay_signature):
        order.payment_status = Order.PAY_STATUS_FAILED
        order.save(update_fields=['payment_status'])
        return JsonResponse({'ok': False, 'message': 'Payment signature verification failed.'}, status=400)

    with transaction.atomic():
        locked_order = Order.objects.select_for_update().get(id=order.id)
        if locked_order.payment_status != Order.PAY_STATUS_PAID:
            locked_order.payment_status = Order.PAY_STATUS_PAID
            locked_order.status = Order.STATUS_PROCESSING
            locked_order.razorpay_payment_id = razorpay_payment_id
            locked_order.razorpay_signature = razorpay_signature
            locked_order.save(update_fields=['payment_status', 'status', 'razorpay_payment_id', 'razorpay_signature'])
            _finalize_stock_and_usage(locked_order)
            cart = get_or_create_cart(request)
            cart.items.all().delete()

    return JsonResponse({
        'ok': True,
        'order_number': order.order_number,
        'confirmation_url': reverse('orders:order_confirmation', kwargs={'order_number': order.order_number}),
    })


def order_confirmation(request, order_number):
    order = get_object_or_404(Order.objects.prefetch_related('items__product__images'), order_number=order_number)
    return render(request, 'orders/confirmation.html', {'order': order})


@login_required
def wishlist_view(request):
    items = WishlistItem.objects.filter(user=request.user).select_related('product').prefetch_related('product__images')
    return render(request, 'orders/wishlist.html', {'wishlist_items': items})


@require_POST
def api_wishlist_toggle(request):
    if not request.user.is_authenticated:
        return JsonResponse({
            'ok': False,
            'auth_required': True,
            'message': 'Please sign in to save sarees to your wishlist.',
            'login_url': reverse('orders:login'),
        }, status=401)

    data = _parse_payload(request)
    try:
        product_id = int(data.get('product_id'))
    except (TypeError, ValueError):
        return JsonResponse({'ok': False, 'message': 'Invalid product.'}, status=400)

    product = get_object_or_404(Product, id=product_id, is_active=True)
    existing = WishlistItem.objects.filter(user=request.user, product=product).first()
    if existing:
        existing.delete()
        wishlisted = False
        msg = f'Removed {product.name} from your wishlist.'
    else:
        WishlistItem.objects.create(user=request.user, product=product)
        wishlisted = True
        msg = f'Saved {product.name} to your wishlist.'

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.content_type == 'application/json':
        return JsonResponse({'ok': True, 'wishlisted': wishlisted, 'message': msg})

    messages.success(request, msg)
    return redirect(request.META.get('HTTP_REFERER') or 'orders:wishlist')


def login_view(request):
    if request.user.is_authenticated:
        return redirect('orders:account')

    next_url = request.GET.get('next') or request.POST.get('next') or ''
    if request.method == 'POST':
        username_or_email = (request.POST.get('username') or '').strip()
        password = request.POST.get('password') or ''
        user = authenticate(request, username=username_or_email, password=password)
        if not user and '@' in username_or_email:
            matched = User.objects.filter(email__iexact=username_or_email).first()
            if matched:
                user = authenticate(request, username=matched.username, password=password)

        if user:
            _merge_session_cart_into_user(request, user)
            login(request, user)
            messages.success(request, f'Welcome back, {user.get_full_name() or user.username}.')
            return redirect(next_url or 'orders:account')
        messages.error(request, 'Invalid email/username or password.')

    return render(request, 'orders/login.html', {'next': next_url})


def register_view(request):
    if request.user.is_authenticated:
        return redirect('orders:account')

    if request.method == 'POST':
        full_name = (request.POST.get('full_name') or '').strip()
        email = (request.POST.get('email') or '').strip().lower()
        phone = (request.POST.get('phone') or '').strip()
        password = request.POST.get('password') or ''
        confirm_password = request.POST.get('confirm_password') or ''

        if not full_name or not email or not password:
            messages.error(request, 'Please fill in your name, email, and password.')
        elif password != confirm_password:
            messages.error(request, 'Passwords do not match.')
        elif len(password) < 6:
            messages.error(request, 'Password must be at least 6 characters long.')
        elif User.objects.filter(username__iexact=email).exists() or User.objects.filter(email__iexact=email).exists():
            messages.error(request, 'An account with this email already exists.')
        else:
            first_name, *rest = full_name.split(' ', 1)
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                first_name=first_name,
                last_name=rest[0] if rest else '',
            )
            CustomerProfile.objects.create(
                user=user,
                full_name=full_name,
                email=email,
                phone=phone,
            )
            _merge_session_cart_into_user(request, user)
            login(request, user)
            messages.success(request, 'Your Atelier account has been created.')
            return redirect('orders:account')

    return render(request, 'orders/register.html')


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, 'You have been signed out.')
    return redirect('store:home')


@login_required
def account_view(request):
    profile, _ = CustomerProfile.objects.get_or_create(
        user=request.user,
        defaults={
            'full_name': request.user.get_full_name() or request.user.username,
            'email': request.user.email,
        },
    )
    if request.method == 'POST':
        profile.full_name = (request.POST.get('full_name') or '').strip() or profile.full_name
        profile.phone = (request.POST.get('phone') or '').strip()
        profile.email = (request.POST.get('email') or '').strip() or profile.email
        profile.default_address = (request.POST.get('default_address') or '').strip()
        profile.city = (request.POST.get('city') or '').strip()
        profile.state = (request.POST.get('state') or '').strip()
        profile.pin_code = (request.POST.get('pin_code') or '').strip()
        profile.save()
        messages.success(request, 'Your profile and delivery preferences have been saved.')
        return redirect('orders:account')

    orders = Order.objects.filter(user=request.user).prefetch_related('items')[:10]
    wishlist_items = WishlistItem.objects.filter(user=request.user).select_related('product').prefetch_related('product__images')[:6]
    return render(
        request,
        'orders/account.html',
        {
            'profile': profile,
            'orders': orders,
            'wishlist_items': wishlist_items,
        },
    )


@login_required
def my_orders_view(request):
    orders = Order.objects.filter(user=request.user).prefetch_related('items__product')
    return render(request, 'orders/my_orders.html', {'orders': orders})


def track_order_view(request):
    order = None
    searched = False
    order_number = (request.GET.get('order_number') or '').strip().upper()
    contact = (request.GET.get('contact') or '').strip()

    if order_number:
        searched = True
        qs = Order.objects.filter(order_number=order_number).prefetch_related('items')
        candidate = qs.first()
        if candidate:
            if request.user.is_authenticated and (candidate.user_id == request.user.id or request.user.is_staff):
                order = candidate
            elif contact and (
                candidate.customer_email.lower() == contact.lower()
                or candidate.customer_phone.endswith(contact[-6:])
            ):
                order = candidate
            elif not contact:
                messages.warning(request, 'Please enter the email address or phone number used for this order.')

    return render(
        request,
        'orders/track_order.html',
        {
            'order': order,
            'searched': searched,
            'order_number': order_number,
            'contact': contact,
        },
    )
