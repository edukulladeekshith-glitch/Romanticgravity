from decimal import Decimal, InvalidOperation
from urllib.parse import quote
from django.db.models import Q, QuerySet
from .models import Category, Product


PRICE_TIERS = [
    ('under-999', 'Under ₹999', None, Decimal('999')),
    ('under-1499', 'Under ₹1,499', None, Decimal('1499')),
    ('under-2499', 'Under ₹2,499', None, Decimal('2499')),
    ('under-4999', 'Under ₹4,999', None, Decimal('4999')),
    ('above-4999', 'Above ₹4,999', Decimal('5000'), None),
]


def _parse_decimal(val: str | None) -> Decimal | None:
    if not val:
        return None
    try:
        parsed = Decimal(str(val).strip())
        return parsed if parsed >= 0 else None
    except (InvalidOperation, ValueError):
        return None


def filter_products(params, base_qs: QuerySet | None = None, category: Category | None = None) -> tuple[QuerySet, dict]:
    """Filter and sort active saree products cleanly without N+1 queries."""
    qs = base_qs if base_qs is not None else Product.objects.filter(is_active=True)
    qs = qs.prefetch_related('images', 'categories')

    if category is not None:
        qs = qs.filter(categories=category)

    q = (params.get('q') or '').strip()
    fabric_slug = (params.get('fabric') or '').strip()
    occasion_slug = (params.get('occasion') or '').strip()
    region_slug = (params.get('region') or '').strip()
    design_slug = (params.get('design') or '').strip()
    collection_slug = (params.get('collection') or '').strip()
    colour = (params.get('colour') or '').strip()
    price_tier = (params.get('price_tier') or '').strip()
    min_price = _parse_decimal(params.get('min_price'))
    max_price = _parse_decimal(params.get('max_price'))
    sort = (params.get('sort') or 'popularity').strip()

    if q:
        qs = qs.filter(
            Q(name__icontains=q)
            | Q(sku__icontains=q)
            | Q(fabric__icontains=q)
            | Q(region__icontains=q)
            | Q(design__icontains=q)
            | Q(colour__icontains=q)
            | Q(tags__icontains=q)
            | Q(description__icontains=q)
        )

    if fabric_slug:
        qs = qs.filter(Q(categories__slug=fabric_slug) | Q(fabric__iexact=fabric_slug))
    if occasion_slug:
        qs = qs.filter(categories__slug=occasion_slug)
    if region_slug:
        qs = qs.filter(Q(categories__slug=region_slug) | Q(region__iexact=region_slug))
    if design_slug:
        qs = qs.filter(categories__slug=design_slug)
    if collection_slug:
        qs = qs.filter(categories__slug=collection_slug)
    if colour:
        qs = qs.filter(colour__iexact=colour)

    if price_tier:
        for tier_key, _, t_min, t_max in PRICE_TIERS:
            if price_tier == tier_key:
                if t_min is not None:
                    qs = qs.filter(price__gte=t_min)
                if t_max is not None:
                    qs = qs.filter(price__lte=t_max)
                break

    if min_price is not None:
        qs = qs.filter(price__gte=min_price)
    if max_price is not None:
        qs = qs.filter(price__lte=max_price)

    qs = qs.distinct()

    if sort == 'price_asc':
        qs = qs.order_by('price', '-created_at')
    elif sort == 'price_desc':
        qs = qs.order_by('-price', '-created_at')
    elif sort == 'newest':
        qs = qs.order_by('-created_at')
    else:
        sort = 'popularity'
        qs = qs.order_by('-popularity_score', '-is_bestseller', '-created_at')

    active_filters = {
        'q': q,
        'fabric': fabric_slug,
        'occasion': occasion_slug,
        'region': region_slug,
        'design': design_slug,
        'collection': collection_slug,
        'colour': colour,
        'price_tier': price_tier,
        'min_price': params.get('min_price', ''),
        'max_price': params.get('max_price', ''),
        'sort': sort,
    }
    return qs, active_filters


def build_whatsapp_url(phone_digits: str, message: str) -> str:
    clean_num = ''.join(ch for ch in (phone_digits or '') if ch.isdigit()) or '919999900000'
    return f'https://wa.me/{clean_num}?text={quote(message)}'
