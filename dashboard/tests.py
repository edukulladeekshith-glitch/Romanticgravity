import json
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from orders.models import DiscountCode
from store.models import BusinessSetting, Category, Product

User = get_user_model()


class DashboardAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_saree_catalog')

    def test_dashboard_requires_staff_auth(self):
        resp = self.client.get(reverse('dashboard:overview'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/dashboard/login/', resp['Location'])

        non_staff = User.objects.create_user(username='guest@example.com', password='Password123!')
        self.client.force_login(non_staff)
        resp2 = self.client.get(reverse('dashboard:overview'))
        self.assertEqual(resp2.status_code, 302)

    def test_staff_crud_products_discounts_and_settings(self):
        staff = User.objects.get(username='admin')
        self.client.force_login(staff)

        for name in [
            'dashboard:overview',
            'dashboard:products',
            'dashboard:categories',
            'dashboard:banners',
            'dashboard:orders',
            'dashboard:discounts',
            'dashboard:customers',
            'dashboard:settings',
        ]:
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 200, f'Dashboard page {name} failed')

        # Create a product with multiple categories
        cat_ids = list(Category.objects.values_list('id', flat=True)[:3])
        res = self.client.post(
            reverse('dashboard:product_add'),
            data={
                'name': 'Custom Verified Kanjivaram Silk',
                'sku': 'SAR-999',
                'price': '21000',
                'fabric': 'Kanjivaram Silk',
                'colour': 'Deep Maroon',
                'region': 'Kanchipuram',
                'design': 'Zari Work',
                'stock': '4',
                'description': 'Verified real inventory saree.',
                'is_active': 'on',
                'is_weave_verified': 'on',
                'categories': cat_ids,
            },
        )
        self.assertEqual(res.status_code, 302)
        created_prod = Product.objects.get(sku='SAR-999')
        self.assertEqual(created_prod.categories.count(), 3)
        self.assertFalse(created_prod.is_sample)
        self.assertTrue(created_prod.is_weave_verified)

        # Admin Discount API CRUD
        api_res = self.client.post(
            reverse('dashboard:api_discount_codes'),
            data=json.dumps({
                'code': 'DIWALI20',
                'description': '20% Diwali festive code',
                'discount_type': 'percentage',
                'discount_value': 20,
                'min_order_amount': 2000,
            }),
            content_type='application/json',
        )
        self.assertEqual(api_res.status_code, 201)
        self.assertTrue(DiscountCode.objects.filter(code='DIWALI20').exists())

        # Update WhatsApp setting
        set_res = self.client.post(
            reverse('dashboard:settings'),
            data={
                f'setting_{s.key}': ('919876543210' if s.key == 'whatsapp_number' else s.value)
                for s in BusinessSetting.objects.all()
            },
        )
        self.assertEqual(set_res.status_code, 302)
        self.assertEqual(BusinessSetting.get_value('whatsapp_number'), '919876543210')
