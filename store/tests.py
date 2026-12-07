from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from store.models import Category, ContactInquiry, NewsletterSubscriber, Product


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
