import hashlib
import hmac
import json
from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from orders.models import DiscountCode, DiscountUsage, Order, WishlistItem
from store.models import Category, Product

User = get_user_model()


class CartCheckoutPaymentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_saree_catalog')

    def setUp(self):
        self.product = Product.objects.get(sku='SAR-101')  # 18999
        self.budget_product = Product.objects.get(sku='SAR-129')  # 949

    def test_cart_add_update_remove_and_persistence(self):
        res = self.client.post(
            reverse('orders:api_cart'),
            data=json.dumps({'action': 'add', 'product_id': self.product.id, 'quantity': 2}),
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['cart']['item_count'], 2)

        # Reload cart page preserves items
        cart_page = self.client.get(reverse('orders:cart'))
        self.assertEqual(cart_page.status_code, 200)
        self.assertContains(cart_page, self.product.name)

        # Update quantity
        res2 = self.client.post(
            reverse('orders:api_cart'),
            data=json.dumps({'action': 'update', 'product_id': self.product.id, 'quantity': 1}),
            content_type='application/json',
        )
        self.assertEqual(res2.json()['cart']['item_count'], 1)

        # Remove item
        res3 = self.client.post(
            reverse('orders:api_cart'),
            data=json.dumps({'action': 'remove', 'product_id': self.product.id}),
            content_type='application/json',
        )
        self.assertEqual(res3.json()['cart']['item_count'], 0)

    def test_wishlist_requires_auth_and_toggles(self):
        res = self.client.post(
            reverse('orders:api_wishlist_toggle'),
            data=json.dumps({'product_id': self.product.id}),
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 401)

        user = User.objects.create_user(username='buyer@example.com', email='buyer@example.com', password='Password123!')
        self.client.force_login(user)

        res2 = self.client.post(
            reverse('orders:api_wishlist_toggle'),
            data=json.dumps({'product_id': self.product.id}),
            content_type='application/json',
        )
        self.assertEqual(res2.status_code, 200)
        self.assertTrue(res2.json()['wishlisted'])
        self.assertTrue(WishlistItem.objects.filter(user=user, product=self.product).exists())

    def test_discount_validation_and_cod_checkout(self):
        self.client.post(
            reverse('orders:api_cart'),
            data=json.dumps({'action': 'add', 'product_id': self.product.id, 'quantity': 1}),
            content_type='application/json',
        )

        # Valid code HERITAGE10 (10% off)
        val_res = self.client.post(
            reverse('orders:api_validate_discount'),
            data=json.dumps({'code': 'HERITAGE10'}),
            content_type='application/json',
        )
        self.assertEqual(val_res.status_code, 200)
        val_data = val_res.json()
        self.assertTrue(val_data['ok'])
        self.assertEqual(Decimal(str(val_data['discount_amount'])), Decimal('1899.90'))

        # Expired code rejected
        DiscountCode.objects.create(
            code='OLD10',
            discount_type=DiscountCode.TYPE_PERCENTAGE,
            discount_value=Decimal('10'),
            expires_at=timezone.now() - timedelta(days=1),
            is_active=True,
        )
        exp_res = self.client.post(
            reverse('orders:api_validate_discount'),
            data=json.dumps({'code': 'OLD10'}),
            content_type='application/json',
        )
        self.assertEqual(exp_res.status_code, 400)

        # Complete COD Checkout
        initial_stock = self.product.stock
        checkout_res = self.client.post(
            reverse('orders:api_checkout'),
            data=json.dumps({
                'customer_name': 'Lakshmi Narayanan',
                'customer_phone': '9876543210',
                'customer_email': 'lakshmi@example.com',
                'delivery_address': '42 Silk Street, Jubilee Hills',
                'city': 'Hyderabad',
                'state': 'Telangana',
                'pin_code': '500033',
                'payment_method': 'cod',
                'discount_code': 'HERITAGE10',
            }),
            content_type='application/json',
        )
        self.assertEqual(checkout_res.status_code, 200)
        c_data = checkout_res.json()
        self.assertTrue(c_data['ok'])
        order = Order.objects.get(order_number=c_data['order_number'])
        self.assertEqual(order.discount_amount, Decimal('1899.90'))
        self.assertEqual(order.final_total, Decimal('17099.10'))
        self.assertEqual(order.payment_status, Order.PAY_STATUS_COD_DUE)

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, initial_stock - 1)
        self.assertEqual(DiscountUsage.objects.filter(order=order).count(), 1)

        conf = self.client.get(c_data['confirmation_url'])
        self.assertEqual(conf.status_code, 200)
        self.assertContains(conf, order.order_number)

    @override_settings(RAZORPAY_KEY_ID='rzp_test_123', RAZORPAY_KEY_SECRET='secret_test_xyz')
    def test_razorpay_signature_verification_security(self):
        order = Order.objects.create(
            customer_name='Sita',
            customer_email='sita@example.com',
            customer_phone='9876500000',
            delivery_address='10 Temple Road',
            city='Chennai',
            state='Tamil Nadu',
            pin_code='600001',
            subtotal=Decimal('18999.00'),
            final_total=Decimal('18999.00'),
            payment_method=Order.PAYMENT_RAZORPAY,
            payment_status=Order.PAY_STATUS_PENDING,
            razorpay_order_id='order_rp_001',
        )
        order.items.create(
            product=self.product,
            product_name=self.product.name,
            product_sku=self.product.sku,
            quantity=1,
            price_at_purchase=Decimal('18999.00'),
        )

        # Invalid signature MUST fail and NOT mark order paid
        bad_res = self.client.post(
            reverse('orders:api_verify_payment'),
            data=json.dumps({
                'order_number': order.order_number,
                'razorpay_order_id': 'order_rp_001',
                'razorpay_payment_id': 'pay_rp_999',
                'razorpay_signature': 'tampered_sig',
            }),
            content_type='application/json',
        )
        self.assertEqual(bad_res.status_code, 400)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PAY_STATUS_FAILED)

        # Valid HMAC-SHA256 signature succeeds
        valid_sig = hmac.new(
            b'secret_test_xyz',
            b'order_rp_001|pay_rp_999',
            hashlib.sha256,
        ).hexdigest()
        good_res = self.client.post(
            reverse('orders:api_verify_payment'),
            data=json.dumps({
                'order_number': order.order_number,
                'razorpay_order_id': 'order_rp_001',
                'razorpay_payment_id': 'pay_rp_999',
                'razorpay_signature': valid_sig,
            }),
            content_type='application/json',
        )
        self.assertEqual(good_res.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PAY_STATUS_PAID)
        self.assertEqual(order.status, Order.STATUS_PROCESSING)
