import json
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from .models import (
    BusinessSetting,
    Category,
    ContactInquiry,
    HomepageBanner,
    NewsletterSubscriber,
    Product,
    Testimonial,
)
from .services import PRICE_TIERS, build_whatsapp_url, filter_products


def _get_filter_options():
    """Return active filter facets for shop and category pages."""
    active_cats = Category.objects.filter(is_active=True).order_by('sort_order', 'name')
    colours = (
        Product.objects.filter(is_active=True)
        .exclude(colour='')
        .values_list('colour', flat=True)
        .distinct()
        .order_by('colour')
    )
    return {
        'fabric_options': [c for c in active_cats if c.group == Category.GROUP_FABRIC],
        'occasion_options': [c for c in active_cats if c.group == Category.GROUP_OCCASION],
        'region_options': [c for c in active_cats if c.group == Category.GROUP_REGION],
        'design_options': [c for c in active_cats if c.group == Category.GROUP_DESIGN],
        'collection_options': [c for c in active_cats if c.group == Category.GROUP_COLLECTION],
        'colour_options': list(colours),
        'price_tiers': PRICE_TIERS,
    }


def home(request):
    now = timezone.now()
    banners = HomepageBanner.objects.filter(is_active=True).filter(
        Q(expires_at__isnull=True) | Q(expires_at__gte=now)
    )
    hero_banners = [b for b in banners if b.slot == HomepageBanner.SLOT_HERO]
    editorial_banner = next((b for b in banners if b.slot == HomepageBanner.SLOT_EDITORIAL), None)

    base_products = Product.objects.filter(is_active=True).prefetch_related('images', 'categories')

    bestsellers = base_products.filter(is_bestseller=True).order_by('-popularity_score')[:8]
    new_arrivals = base_products.filter(is_new_arrival=True).order_by('-created_at')[:8]

    exclusive_cat = Category.objects.filter(slug='exclusive-collection', is_active=True).first()
    exclusive_products = (
        base_products.filter(categories=exclusive_cat).distinct()[:4]
        if exclusive_cat
        else base_products.filter(is_featured=True)[:4]
    )

    premium_silk_cat = Category.objects.filter(slug='premium-silk-collection', is_active=True).first()
    premium_silk_products = (
        base_products.filter(categories=premium_silk_cat).distinct()[:4]
        if premium_silk_cat
        else base_products.filter(fabric__icontains='Silk')[:4]
    )

    featured_categories = Category.objects.filter(is_active=True, is_featured=True).annotate(
        active_count=Count('products', filter=Q(products__is_active=True))
    )
    shop_by_category = [c for c in featured_categories if c.group in (Category.GROUP_FABRIC, Category.GROUP_COLLECTION)][:6]
    regional_specialities = [c for c in featured_categories if c.group == Category.GROUP_REGION][:8]
    occasion_cards = [c for c in featured_categories if c.group == Category.GROUP_OCCASION][:6]

    testimonials = Testimonial.objects.filter(is_active=True)[:6]
    gallery_products = base_products.filter(is_featured=True)[:6]

    context = {
        'hero_banners': hero_banners,
        'editorial_banner': editorial_banner,
        'shop_by_category': shop_by_category,
        'bestsellers': bestsellers,
        'new_arrivals': new_arrivals,
        'exclusive_products': exclusive_products,
        'regional_specialities': regional_specialities,
        'occasion_cards': occasion_cards,
        'premium_silk_products': premium_silk_products,
        'testimonials': testimonials,
        'gallery_products': gallery_products,
        'price_tiers': PRICE_TIERS,
    }
    return render(request, 'store/home.html', context)


def shop(request):
    qs, active_filters = filter_products(request.GET)
    paginator = Paginator(qs, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'page_obj': page_obj,
        'products': page_obj.object_list,
        'total_count': paginator.count,
        'active_filters': active_filters,
        **_get_filter_options(),
        'seo_title': 'All Luxury Sarees · Silk, Cotton, Handloom & Designer Collection',
        'seo_description': 'Explore our complete curated collection of Indian sarees across silk, cotton, linen, organza, regional weaves, and festive occasions.',
    }
    return render(request, 'store/shop.html', context)


def category_detail(request, slug):
    category = get_object_or_404(Category, slug=slug, is_active=True)
    qs, active_filters = filter_products(request.GET, category=category)
    paginator = Paginator(qs, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    sibling_categories = (
        Category.objects.filter(group=category.group, is_active=True)
        .exclude(id=category.id)
        .order_by('sort_order', 'name')[:10]
    )

    context = {
        'category': category,
        'sibling_categories': sibling_categories,
        'page_obj': page_obj,
        'products': page_obj.object_list,
        'total_count': paginator.count,
        'active_filters': active_filters,
        **_get_filter_options(),
        'seo_title': category.seo_title or f'{category.name} Sarees',
        'seo_description': category.seo_description or category.description,
    }
    return render(request, 'store/category_detail.html', context)


def product_detail(request, slug):
    product = get_object_or_404(
        Product.objects.prefetch_related('images', 'categories'),
        slug=slug,
        is_active=True,
    )
    categories = list(product.categories.filter(is_active=True))
    related_products = (
        Product.objects.filter(is_active=True, categories__in=categories)
        .exclude(id=product.id)
        .prefetch_related('images')
        .distinct()[:4]
    )
    if len(related_products) < 4:
        fallback = (
            Product.objects.filter(is_active=True)
            .exclude(id__in=[product.id] + [p.id for p in related_products])
            .prefetch_related('images')[: 4 - len(related_products)]
        )
        related_products = list(related_products) + list(fallback)

    wa_number = BusinessSetting.get_value('whatsapp_number', '919999900000')
    customer_name = ''
    if request.user.is_authenticated:
        customer_name = request.user.get_full_name() or request.user.username

    product_url = request.build_absolute_uri(product.get_absolute_url())
    wa_lines = [
        'Namaste! I would like to enquire / order this saree:',
        f'• Saree: {product.name} (SKU: {product.sku})',
        f'• Price: ₹{product.effective_price:,.2f}',
        '• Quantity: 1',
        f'• Link: {product_url}',
    ]
    if customer_name:
        wa_lines.insert(1, f'• Customer: {customer_name}')
    whatsapp_url = build_whatsapp_url(wa_number, '\n'.join(wa_lines))

    context = {
        'product': product,
        'product_images': product.get_ordered_images(),
        'product_categories': categories,
        'related_products': related_products,
        'whatsapp_product_url': whatsapp_url,
        'seo_title': f'{product.name} | {product.fabric}',
        'seo_description': product.description[:160],
    }
    return render(request, 'store/product_detail.html', context)


def search_view(request):
    query = (request.GET.get('q') or '').strip()
    qs, active_filters = filter_products(request.GET)
    paginator = Paginator(qs, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(
        request,
        'store/search.html',
        {
            'query': query,
            'page_obj': page_obj,
            'products': page_obj.object_list,
            'total_count': paginator.count,
            'active_filters': active_filters,
            **_get_filter_options(),
        },
    )


def about(request):
    return render(request, 'store/pages/about.html')


def contact(request):
    if request.method == 'POST':
        name = (request.POST.get('name') or '').strip()
        email = (request.POST.get('email') or '').strip()
        phone = (request.POST.get('phone') or '').strip()
        subject = (request.POST.get('subject') or '').strip()
        message_text = (request.POST.get('message') or '').strip()

        if not name or not email or not subject or not message_text:
            messages.error(request, 'Please complete all required fields to send your enquiry.')
        else:
            ContactInquiry.objects.create(
                name=name,
                email=email,
                phone=phone,
                subject=subject,
                message=message_text,
            )
            messages.success(request, 'Thank you for reaching out. Our saree concierge will respond shortly.')
            return redirect('store:contact')

    return render(request, 'store/pages/contact.html')


def faq(request):
    faqs = [
        (
            'Are the current sarees listed on this site real inventory?',
            'All products currently marked with the SAMPLE badge are demonstration catalog entries. Before live commercial launch, replace them with verified inventory and real photography from your Store Admin Dashboard.',
        ),
        (
            'How do you verify handloom or regional weaving claims?',
            'Each saree record includes an explicit Craft Verification status. Unverified sample listings never claim certified regional handloom provenance until verified by the store administrator.',
        ),
        (
            'How can I order via WhatsApp?',
            'Click "Order via WhatsApp" on any saree page, inside your shopping cart, or use the floating WhatsApp icon. A pre-filled message with product name, SKU, price, and link opens directly.',
        ),
        (
            'What payment methods are accepted?',
            'We support secure online payments via Razorpay (server-verified) as well as Cash on Delivery (COD) for eligible orders across India.',
        ),
        (
            'How are silk sarees packaged for delivery?',
            'Sarees are folded with care in breathable protective packaging and shipped with insured pan-India courier tracking.',
        ),
        (
            'What is your return and exchange policy?',
            'Unused sarees with intact tags and original fold may be requested for return or exchange within 7 days of delivery. Please see our Return & Refund Policy for complete details.',
        ),
    ]
    return render(request, 'store/pages/faq.html', {'faqs': faqs})


def policy_shipping(request):
    return render(request, 'store/pages/policy.html', {
        'policy_title': 'Shipping Policy',
        'policy_key': 'shipping',
    })


def policy_returns(request):
    return render(request, 'store/pages/policy.html', {
        'policy_title': 'Return & Refund Policy',
        'policy_key': 'returns',
    })


def policy_privacy(request):
    return render(request, 'store/pages/policy.html', {
        'policy_title': 'Privacy Policy',
        'policy_key': 'privacy',
    })


def policy_terms(request):
    return render(request, 'store/pages/policy.html', {
        'policy_title': 'Terms & Conditions',
        'policy_key': 'terms',
    })


@require_GET
def api_products(request):
    qs, active_filters = filter_products(request.GET)
    results = []
    for p in qs[:60]:
        results.append({
            'id': p.id,
            'name': p.name,
            'slug': p.slug,
            'sku': p.sku,
            'price': float(p.effective_price),
            'original_price': float(p.original_price) if p.original_price else None,
            'discount_percent': p.discount_percent,
            'fabric': p.fabric,
            'region': p.region,
            'colour': p.colour,
            'design': p.design,
            'stock': p.stock,
            'is_sample': p.is_sample,
            'is_weave_verified': p.is_weave_verified,
            'image': p.primary_image_src,
            'url': p.get_absolute_url(),
            'categories': [c.slug for c in p.categories.all()],
        })
    return JsonResponse({'count': len(results), 'filters': active_filters, 'products': results})


@require_POST
def api_newsletter(request):
    email = ''
    if request.content_type == 'application/json':
        try:
            payload = json.loads(request.body.decode('utf-8'))
            email = (payload.get('email') or '').strip().lower()
        except (ValueError, UnicodeDecodeError):
            email = ''
    else:
        email = (request.POST.get('email') or '').strip().lower()

    if not email or '@' not in email or '.' not in email.split('@')[-1]:
        return JsonResponse({'ok': False, 'message': 'Please enter a valid email address.'}, status=400)

    sub, created = NewsletterSubscriber.objects.get_or_create(email=email, defaults={'is_active': True})
    if not created and not sub.is_active:
        sub.is_active = True
        sub.save(update_fields=['is_active'])

    msg = 'Welcome to our Atelier Circle! You are subscribed to private previews and festive launches.'
    if not created:
        msg = 'You are already part of our Atelier Circle.'

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.content_type == 'application/json':
        return JsonResponse({'ok': True, 'message': msg})

    messages.success(request, msg)
    return redirect(request.META.get('HTTP_REFERER') or 'store:home')


def custom_404(request, exception=None):
    return render(request, '404.html', status=404)
