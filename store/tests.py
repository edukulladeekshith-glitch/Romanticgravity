import json
from pathlib import Path
from unittest.mock import MagicMock, patch
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from store.models import Category, ContactInquiry, NewsletterSubscriber, Product
from store.storage import SupabaseStorage


class StorefrontCatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_saree_catalog')

    def test_all_97_categories_seeded_and_non_empty(self):
        self.assertEqual(Category.objects.count(), 97)
        self.assertEqual(Category.objects.filter(group=Category.GROUP_FABRIC).count(), 24)
        self.assertEqual(Category.objects.filter(group=Category.GROUP_OCCASION).count(), 18)
        self.assertEqual(Category.objects.filter(group=Category.GROUP_REGION).count(), 20)
        self.assertEqual(Category.objects.filter(group=Category.GROUP_DESIGN).count(), 20)
        self.assertEqual(Category.objects.filter(group=Category.GROUP_COLLECTION).count(), 15)

        empty = [c.slug for c in Category.objects.filter(is_active=True) if c.products.filter(is_active=True).count() == 0]
        self.assertEqual(empty, [], f'Found empty categories: {empty}')

    def test_sample_products_marked_and_multi_categorized(self):
        self.assertGreaterEqual(Product.objects.count(), 30)
        self.assertTrue(all(Product.objects.values_list('is_sample', flat=True)))
        kanji = Product.objects.get(sku='SAR-101')
        self.assertGreater(kanji.categories.count(), 5)

    def test_all_storefront_pages_render_200(self):
        for route_name in [
            'store:home',
            'store:shop',
            'store:search',
            'store:about',
            'store:contact',
            'store:faq',
            'store:policy_shipping',
            'store:policy_returns',
            'store:policy_privacy',
            'store:policy_terms',
        ]:
            resp = self.client.get(reverse(route_name))
            self.assertEqual(resp.status_code, 200, f'Failed route {route_name}')

    def test_homepage_root_url_renders_storefront_not_404(self):
        resp = self.client.get('/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Elegance Woven in Every Thread')
        self.assertContains(resp, 'Best Sellers')
        self.assertNotContains(resp, 'This Drape Could Not Be Found')

        vercel_cfg = json.loads((Path(settings.BASE_DIR) / 'vercel.json').read_text(encoding='utf-8'))
        self.assertNotIn('rewrites', vercel_cfg)

    def test_every_category_page_renders_with_products(self):
        for cat in Category.objects.filter(is_active=True):
            resp = self.client.get(cat.get_absolute_url())
            self.assertEqual(resp.status_code, 200)
            self.assertGreaterEqual(resp.context['total_count'], 1, f'Category {cat.slug} had 0 products')

    def test_pdp_and_whatsapp_link(self):
        product = Product.objects.get(sku='SAR-101')
        resp = self.client.get(product.get_absolute_url())
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, product.name)
        self.assertContains(resp, 'wa.me/')
        self.assertContains(resp, 'SAMPLE')

    def test_shop_filters_and_api_products(self):
        resp = self.client.get(reverse('store:api_products'), {'price_tier': 'under-999'})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertGreaterEqual(data['count'], 1)
        for p in data['products']:
            self.assertLessEqual(p['price'], 999.0)

        resp2 = self.client.get(reverse('store:shop'), {'fabric': 'organza', 'sort': 'price_asc'})
        self.assertEqual(resp2.status_code, 200)
        self.assertGreaterEqual(resp2.context['total_count'], 1)

    def test_newsletter_and_contact_submission(self):
        res = self.client.post(
            reverse('store:api_newsletter'),
            data={'email': 'patron@example.com'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(NewsletterSubscriber.objects.filter(email='patron@example.com').exists())

        res_c = self.client.post(
            reverse('store:contact'),
            data={
                'name': 'Priya',
                'email': 'priya@example.com',
                'phone': '9876543210',
                'subject': 'Bridal Enquiry',
                'message': 'Looking for Kanjivaram drapes.',
            },
        )
        self.assertEqual(res_c.status_code, 302)
        self.assertTrue(ContactInquiry.objects.filter(email='priya@example.com').exists())


class SupabaseStorageTests(SimpleTestCase):
    def _mock_response(self, status=200, payload=b'{}'):
        resp = MagicMock()
        resp.status = status
        resp.read.return_value = payload
        resp.__enter__.return_value = resp
        resp.__exit__.return_value = False
        return resp

    def test_private_bucket_upload_and_cached_signed_url(self):
        storage = SupabaseStorage(
            supabase_url='https://exampleproj.supabase.co',
            service_role_key='srv_dummy_key_for_unit_test',
            bucket_name='saree-images',
            is_public=False,
            signed_url_ttl=3600,
        )

        with patch('store.storage.urlopen') as mock_urlopen:
            mock_urlopen.side_effect = [
                self._mock_response(404, b''),  # exists check in save()
                self._mock_response(200, b'{"Key":"saree-images/products/kanjivaram.webp"}'),  # upload POST
                self._mock_response(200, json.dumps({'signedURL': '/object/sign/saree-images/products/kanjivaram.webp?token=signed_tok_1'}).encode()),
            ]

            saved_name = storage.save('products/kanjivaram.webp', ContentFile(b'fake-webp-bytes'))
            self.assertEqual(saved_name, 'products/kanjivaram.webp')

            url1 = storage.url(saved_name)
            url2 = storage.url(saved_name)  # served from TTL cache without extra HTTP call

            self.assertEqual(
                url1,
                'https://exampleproj.supabase.co/storage/v1/object/sign/saree-images/products/kanjivaram.webp?token=signed_tok_1',
            )
            self.assertEqual(url1, url2)
            self.assertNotIn('srv_dummy_key_for_unit_test', url1)
            self.assertEqual(mock_urlopen.call_count, 3)

    def test_public_bucket_url_and_delete(self):
        storage = SupabaseStorage(
            supabase_url='https://exampleproj.supabase.co',
            service_role_key='srv_dummy_key_for_unit_test',
            bucket_name='saree-images',
            is_public=True,
        )
        self.assertEqual(
            storage.url('banners/hero.jpg'),
            'https://exampleproj.supabase.co/storage/v1/object/public/saree-images/banners/hero.jpg',
        )
        with patch('store.storage.urlopen') as mock_urlopen:
            mock_urlopen.return_value = self._mock_response(200, b'{}')
            storage.delete('banners/hero.jpg')
            req = mock_urlopen.call_args[0][0]
            self.assertEqual(req.get_method(), 'DELETE')
            self.assertIn('/storage/v1/object/saree-images/banners/hero.jpg', req.full_url)
