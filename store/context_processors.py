from collections import defaultdict
from django.conf import settings
from django.db.utils import OperationalError, ProgrammingError
from .models import BusinessSetting, Category


DEFAULT_SETTINGS = {
    'brand_name': 'Vastra Atelier',
    'brand_name_note': 'Placeholder Brand Name – Update in Admin Business Settings',
    'tagline': 'Elegance Woven in Every Thread',
    'announcement_text': 'Complimentary Insured Pan-India Shipping Above ₹2,499 · Use Code HERITAGE10 for 10% Off (Sample Storefront)',
    'whatsapp_number': getattr(settings, 'WHATSAPP_DEFAULT_NUMBER', '919999900000'),
    'contact_email': 'concierge@brand-placeholder.example',
    'contact_phone': '+91 99999 00000',
    'store_address': '[Flagship Boutique Address Placeholder, Heritage Square, City - 000000]',
    'free_shipping_threshold': '2499',
    'shipping_fee': '149',
    'instagram_handle': '@brand_placeholder',
}


def storefront_context(request):
    """Provide global brand settings and dynamic mega-menu category groups in minimal queries."""
    merged_settings = dict(DEFAULT_SETTINGS)
    nav_groups = defaultdict(list)

    try:
        db_settings = BusinessSetting.as_dict()
        for k, v in db_settings.items():
            if v != '':
                merged_settings[k] = v

        categories = Category.objects.filter(is_active=True).order_by('group', 'sort_order', 'name')
        for cat in categories:
            nav_groups[cat.group].append(cat)
    except (OperationalError, ProgrammingError):
        pass

    return {
        'site_settings': merged_settings,
        'nav_fabric_cats': nav_groups.get(Category.GROUP_FABRIC, []),
        'nav_occasion_cats': nav_groups.get(Category.GROUP_OCCASION, []),
        'nav_region_cats': nav_groups.get(Category.GROUP_REGION, []),
        'nav_design_cats': nav_groups.get(Category.GROUP_DESIGN, []),
        'nav_collection_cats': nav_groups.get(Category.GROUP_COLLECTION, []),
        'whatsapp_clean_number': ''.join(ch for ch in merged_settings.get('whatsapp_number', '') if ch.isdigit()) or '919999900000',
    }
