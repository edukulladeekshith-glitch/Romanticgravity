import base64
import hashlib
import hmac
import json
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from django.conf import settings
from store.models import BusinessSetting
from store.services import build_whatsapp_url
from .models import Cart, DiscountCode


def get_shipping_config() -> tuple[Decimal, Decimal]:
    """Return (free_shipping_threshold, standard_shipping_fee) from BusinessSetting."""
    try:
        threshold = Decimal(BusinessSetting.get_value('free_shipping_threshold', '2499'))
    except Exception:
        threshold = Decimal('2499.00')
    try:
        fee = Decimal(BusinessSetting.get_value('shipping_fee', '149'))
    except Exception:
        fee = Decimal('149.00')
    return threshold, fee


def compute_shipping(subtotal_after_discount: Decimal) -> Decimal:
    if subtotal_after_discount <= 0:
        return Decimal('0.00')
    threshold, fee = get_shipping_config()
    if subtotal_after_discount >= threshold:
        return Decimal('0.00')
    return fee.quantize(Decimal('0.01'))


def compute_cart_totals(cart: Cart, discount_code_str: str = '') -> dict:
    """Calculate authoritative server-side totals for a cart and optional discount code."""
    items = list(cart.items.select_related('product').prefetch_related('product__images', 'product__categories'))
    subtotal = sum((item.line_total for item in items), Decimal('0.00')).quantize(Decimal('0.01'))
    discount_amount = Decimal('0.00')
    discount_obj = None
    discount_message = ''
    discount_valid = False

    code_clean = (discount_code_str or '').strip().upper()
    if code_clean:
        discount_obj = DiscountCode.objects.filter(code=code_clean).first()
        if not discount_obj:
            discount_message = f'Discount code "{code_clean}" was not found.'
        else:
            discount_valid, discount_amount, discount_message = discount_obj.validate_for_cart(items)
            if not discount_valid:
                discount_obj = None

    taxable_or_net = max(Decimal('0.00'), subtotal - discount_amount)
    shipping_amount = compute_shipping(taxable_or_net)
    final_total = (taxable_or_net + shipping_amount).quantize(Decimal('0.01'))
    threshold, _ = get_shipping_config()

    return {
        'items': items,
        'item_count': sum(i.quantity for i in items),
        'subtotal': subtotal,
        'discount_obj': discount_obj,
        'discount_code': discount_obj.code if discount_obj else '',
        'discount_valid': discount_valid,
        'discount_message': discount_message,
        'discount_amount': discount_amount,
        'shipping_amount': shipping_amount,
        'free_shipping_threshold': threshold,
        'final_total': final_total,
    }


def serialize_cart_summary(cart: Cart, discount_code_str: str = '') -> dict:
    totals = compute_cart_totals(cart, discount_code_str)
    return {
        'item_count': totals['item_count'],
        'subtotal': float(totals['subtotal']),
        'discount_code': totals['discount_code'],
        'discount_valid': totals['discount_valid'],
        'discount_message': totals['discount_message'],
        'discount_amount': float(totals['discount_amount']),
        'shipping_amount': float(totals['shipping_amount']),
        'final_total': float(totals['final_total']),
        'items': [
            {
                'id': item.id,
                'product_id': item.product_id,
                'name': item.product.name,
                'sku': item.product.sku,
                'slug': item.product.slug,
                'quantity': item.quantity,
                'unit_price': float(item.unit_price),
                'line_total': float(item.line_total),
                'image': item.product.primary_image_src,
                'stock': item.product.stock,
            }
            for item in totals['items']
        ],
    }


def build_cart_whatsapp_url(request, cart: Cart) -> str:
    items = list(cart.items.select_related('product'))
    wa_number = BusinessSetting.get_value('whatsapp_number', '919999900000')
    if not items:
        return build_whatsapp_url(wa_number, 'Namaste! I would like assistance choosing a saree from your collection.')

    lines = ['Namaste! I would like to place an order / enquire about my selected sarees:']
    if request.user.is_authenticated:
        cust = request.user.get_full_name() or request.user.username
        lines.append(f'Customer: {cust}')
    lines.append('')
    for idx, item in enumerate(items, start=1):
        p_url = request.build_absolute_uri(item.product.get_absolute_url())
        lines.append(f'{idx}. {item.product.name} (SKU: {item.product.sku})')
        lines.append(f'   Qty: {item.quantity} × ₹{item.unit_price:,.2f} = ₹{item.line_total:,.2f}')
        lines.append(f'   Link: {p_url}')
    lines.append('')
    lines.append(f'Order Subtotal: ₹{cart.subtotal:,.2f}')
    return build_whatsapp_url(wa_number, '\n'.join(lines))


def create_razorpay_order(order_number: str, amount_inr: Decimal) -> tuple[bool, dict]:
    """Create an order via Razorpay REST API using server-side credentials."""
    key_id = getattr(settings, 'RAZORPAY_KEY_ID', '').strip()
    key_secret = getattr(settings, 'RAZORPAY_KEY_SECRET', '').strip()
    if not key_id or not key_secret:
        return False, {
            'error': 'Razorpay keys (RAZORPAY_KEY_ID & RAZORPAY_KEY_SECRET) are not configured in environment variables. Please configure them or choose Cash on Delivery.'
        }

    amount_paise = int((amount_inr * 100).quantize(Decimal('1')))
    payload = json.dumps({
        'amount': amount_paise,
        'currency': 'INR',
        'receipt': order_number,
        'payment_capture': 1,
    }).encode('utf-8')

    creds = base64.b64encode(f'{key_id}:{key_secret}'.encode('utf-8')).decode('ascii')
    req = Request(
        'https://api.razorpay.com/v1/orders',
        data=payload,
        headers={
            'Authorization': f'Basic {creds}',
            'Content-Type': 'application/json',
        },
        method='POST',
    )
    try:
        with urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            return True, {'razorpay_order_id': data['id'], 'key_id': key_id, 'amount_paise': amount_paise}
    except (HTTPError, URLError, KeyError, ValueError) as exc:
        return False, {'error': f'Unable to initialize Razorpay order: {exc}'}


def verify_razorpay_signature(razorpay_order_id: str, razorpay_payment_id: str, razorpay_signature: str) -> bool:
    """Verify Razorpay payment signature using HMAC-SHA256 and constant-time comparison."""
    key_secret = getattr(settings, 'RAZORPAY_KEY_SECRET', '').strip()
    if not key_secret or not razorpay_order_id or not razorpay_payment_id or not razorpay_signature:
        return False
    body = f'{razorpay_order_id}|{razorpay_payment_id}'.encode('utf-8')
    expected = hmac.new(key_secret.encode('utf-8'), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, razorpay_signature)
