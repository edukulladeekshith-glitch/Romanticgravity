from decimal import Decimal
import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from store.models import Category, Product


class CustomerProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='customer_profile',
    )
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    default_address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    pin_code = models.CharField(max_length=12, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self) -> str:
        return self.full_name or self.user.username


class WishlistItem(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='wishlist_items',
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='wishlisted_by',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['user', 'product'], name='uniq_user_wishlist_product'),
        ]

    def __str__(self) -> str:
        return f'{self.user.username} ♥ {self.product.name}'


class Cart(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='carts',
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        owner = self.user.username if self.user else f'session:{self.session_key[:8]}'
        return f'Cart #{self.id} ({owner})'

    @property
    def total_items(self) -> int:
        return sum(item.quantity for item in self.items.all())

    @property
    def subtotal(self) -> Decimal:
        total = Decimal('0.00')
        for item in self.items.select_related('product'):
            total += item.line_total
        return total.quantize(Decimal('0.01'))

    @property
    def original_subtotal(self) -> Decimal:
        total = Decimal('0.00')
        for item in self.items.select_related('product'):
            unit = item.product.original_price or item.product.effective_price
            total += unit * item.quantity
        return total.quantize(Decimal('0.01'))

    @property
    def product_savings(self) -> Decimal:
        return max(Decimal('0.00'), (self.original_subtotal - self.subtotal).quantize(Decimal('0.01')))


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='cart_items')
    quantity = models.PositiveIntegerField(default=1)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['added_at', 'id']
        constraints = [
            models.UniqueConstraint(fields=['cart', 'product'], name='uniq_cart_product'),
            models.CheckConstraint(condition=Q(quantity__gte=1), name='cart_item_qty_positive'),
        ]

    def __str__(self) -> str:
        return f'{self.quantity}x {self.product.name}'

    @property
    def unit_price(self) -> Decimal:
        return self.product.effective_price

    @property
    def line_total(self) -> Decimal:
        return (self.unit_price * self.quantity).quantize(Decimal('0.01'))


class DiscountCode(models.Model):
    TYPE_PERCENTAGE = 'percentage'
    TYPE_FLAT = 'flat'

    TYPE_CHOICES = [
        (TYPE_PERCENTAGE, 'Percentage (%)'),
        (TYPE_FLAT, 'Flat Amount (₹)'),
    ]

    code = models.CharField(max_length=40, unique=True)
    description = models.CharField(max_length=200, blank=True)
    discount_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default=TYPE_PERCENTAGE)
    discount_value = models.DecimalField(max_digits=10, decimal_places=2)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    max_uses = models.PositiveIntegerField(null=True, blank=True)
    min_order_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    applicable_categories = models.ManyToManyField(Category, blank=True, related_name='discount_codes')
    applicable_products = models.ManyToManyField(Product, blank=True, related_name='discount_codes')
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.CheckConstraint(condition=Q(discount_value__gt=0), name='discount_code_val_positive'),
        ]
        indexes = [
            models.Index(fields=['code', 'is_active'], name='disc_code_active_idx'),
            models.Index(fields=['is_active', 'expires_at'], name='disc_act_exp_idx'),
        ]

    def __str__(self) -> str:
        return self.code

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    @property
    def usage_count(self) -> int:
        return self.usages.count()

    def validate_for_cart(self, cart_items) -> tuple[bool, Decimal, str]:
        """Validate discount code against cart items and compute eligible discount amount."""
        if not self.is_active:
            return False, Decimal('0.00'), 'This discount code is currently inactive.'
        if self.expires_at and self.expires_at < timezone.now():
            return False, Decimal('0.00'), 'This discount code has expired.'
        if self.max_uses is not None and self.usages.count() >= self.max_uses:
            return False, Decimal('0.00'), 'This discount code has reached its usage limit.'

        items = list(cart_items)
        if not items:
            return False, Decimal('0.00'), 'Your cart is empty.'

        cart_subtotal = sum((item.line_total for item in items), Decimal('0.00'))
        if cart_subtotal < self.min_order_amount:
            return (
                False,
                Decimal('0.00'),
                f'Minimum order of ₹{self.min_order_amount:,.0f} required for code {self.code}.',
            )

        restricted_cats = set(self.applicable_categories.values_list('id', flat=True))
        restricted_prods = set(self.applicable_products.values_list('id', flat=True))

        if not restricted_cats and not restricted_prods:
            eligible_subtotal = cart_subtotal
        else:
            eligible_subtotal = Decimal('0.00')
            for item in items:
                prod_cat_ids = set(item.product.categories.values_list('id', flat=True))
                if item.product_id in restricted_prods or (restricted_cats & prod_cat_ids):
                    eligible_subtotal += item.line_total
            if eligible_subtotal <= 0:
                return (
                    False,
                    Decimal('0.00'),
                    f'Code {self.code} does not apply to the sarees currently in your cart.',
                )

        if self.discount_type == self.TYPE_PERCENTAGE:
            pct = min(self.discount_value, Decimal('90'))
            discount = (eligible_subtotal * pct / Decimal('100')).quantize(Decimal('0.01'))
        else:
            discount = min(self.discount_value, eligible_subtotal).quantize(Decimal('0.01'))

        return True, discount, f'Code {self.code} applied! You save ₹{discount:,.2f}.'


class Order(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_PROCESSING = 'processing'
    STATUS_SHIPPED = 'shipped'
    STATUS_DELIVERED = 'delivered'
    STATUS_CANCELLED = 'cancelled'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_PROCESSING, 'Processing'),
        (STATUS_SHIPPED, 'Shipped'),
        (STATUS_DELIVERED, 'Delivered'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]

    PAYMENT_RAZORPAY = 'razorpay'
    PAYMENT_COD = 'cod'

    PAYMENT_METHOD_CHOICES = [
        (PAYMENT_RAZORPAY, 'Online Payment (Razorpay)'),
        (PAYMENT_COD, 'Cash on Delivery (COD)'),
    ]

    PAY_STATUS_PENDING = 'pending'
    PAY_STATUS_PAID = 'paid'
    PAY_STATUS_FAILED = 'failed'
    PAY_STATUS_COD_DUE = 'cod_due'
    PAY_STATUS_REFUNDED = 'refunded'

    PAYMENT_STATUS_CHOICES = [
        (PAY_STATUS_PENDING, 'Pending Payment'),
        (PAY_STATUS_PAID, 'Paid (Verified)'),
        (PAY_STATUS_FAILED, 'Payment Failed'),
        (PAY_STATUS_COD_DUE, 'Pay on Delivery'),
        (PAY_STATUS_REFUNDED, 'Refunded'),
    ]

    order_number = models.CharField(max_length=32, unique=True, db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='orders',
    )

    customer_name = models.CharField(max_length=150)
    customer_email = models.EmailField()
    customer_phone = models.CharField(max_length=30)
    delivery_address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    pin_code = models.CharField(max_length=12)
    order_notes = models.TextField(blank=True)

    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    discount_code = models.ForeignKey(
        DiscountCode,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='orders',
    )
    discount_code_text = models.CharField(max_length=40, blank=True)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    shipping_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    final_total = models.DecimalField(max_digits=10, decimal_places=2)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES, default=PAYMENT_RAZORPAY)
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default=PAY_STATUS_PENDING, db_index=True)

    razorpay_order_id = models.CharField(max_length=120, blank=True, db_index=True)
    razorpay_payment_id = models.CharField(max_length=120, blank=True)
    razorpay_signature = models.CharField(max_length=200, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    shipped_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.order_number} — {self.customer_name}'

    def save(self, *args, **kwargs):
        if not self.order_number:
            stamp = timezone.now().strftime('%Y%m%d')
            suffix = uuid.uuid4().hex[:6].upper()
            self.order_number = f'ORD-{stamp}-{suffix}'
        super().save(*args, **kwargs)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL, related_name='order_items')
    product_name = models.CharField(max_length=200)
    product_sku = models.CharField(max_length=60, blank=True)
    quantity = models.PositiveIntegerField(default=1)
    price_at_purchase = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        indexes = [
            models.Index(fields=['order', 'product'], name='orditem_ord_prod_idx'),
        ]

    def __str__(self) -> str:
        return f'{self.quantity}x {self.product_name}'

    @property
    def line_total(self) -> Decimal:
        return (self.price_at_purchase * self.quantity).quantize(Decimal('0.01'))


class DiscountUsage(models.Model):
    discount_code = models.ForeignKey(DiscountCode, on_delete=models.CASCADE, related_name='usages')
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='discount_usages',
    )
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='discount_usages')
    used_at = models.DateTimeField(auto_now_add=True)
    amount_discounted = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ['-used_at']

    def __str__(self) -> str:
        return f'{self.discount_code.code} on {self.order.order_number}'
