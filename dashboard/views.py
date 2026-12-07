import json
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import authenticate, login, logout
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.text import slugify
from django.views.decorators.http import require_http_methods, require_POST
from orders.models import CustomerProfile, DiscountCode, DiscountUsage, Order
from store.models import (
    BusinessSetting,
    Category,
    ContactInquiry,
    HomepageBanner,
    Product,
    ProductCategory,
    ProductImage,
)


def _dec(val, default='0.00') -> Decimal:
    try:
        return Decimal(str(val).strip())
    except (InvalidOperation, ValueError, TypeError):
        return Decimal(default)


def dashboard_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect('dashboard:overview')

    if request.method == 'POST':
        username = (request.POST.get('username') or '').strip()
        password = request.POST.get('password') or ''
        user = authenticate(request, username=username, password=password)
        if user and user.is_staff:
            login(request, user)
            messages.success(request, f'Welcome to Store Admin, {user.username}.')
            return redirect(request.GET.get('next') or 'dashboard:overview')
        messages.error(request, 'Invalid staff credentials or insufficient permissions.')

    return render(request, 'dashboard/login.html')


@require_POST
def dashboard_logout(request):
    logout(request)
    return redirect('dashboard:login')


@staff_member_required(login_url='dashboard:login')
def overview(request):
    total_revenue = (
        Order.objects.exclude(status=Order.STATUS_CANCELLED)
        .aggregate(total=Sum('final_total'))['total']
        or Decimal('0.00')
    )
    stats = {
        'total_products': Product.objects.count(),
        'sample_products': Product.objects.filter(is_sample=True).count(),
        'low_stock_products': Product.objects.filter(is_active=True, stock__lte=5).count(),
        'active_categories': Category.objects.filter(is_active=True).count(),
        'total_orders': Order.objects.count(),
        'pending_orders': Order.objects.filter(status__in=[Order.STATUS_PENDING, Order.STATUS_PROCESSING]).count(),
        'active_discounts': DiscountCode.objects.filter(is_active=True).count(),
        'open_inquiries': ContactInquiry.objects.filter(is_resolved=False).count(),
        'total_revenue': total_revenue,
    }
    recent_orders = Order.objects.all()[:8]
    low_stock_list = Product.objects.filter(is_active=True, stock__lte=5).order_by('stock')[:6]
    return render(
        request,
        'dashboard/overview.html',
        {
            'stats': stats,
            'recent_orders': recent_orders,
            'low_stock_list': low_stock_list,
        },
    )


@staff_member_required(login_url='dashboard:login')
def product_list(request):
    q = (request.GET.get('q') or '').strip()
    sample_filter = request.GET.get('sample', '')
    qs = Product.objects.prefetch_related('images', 'categories').order_by('-created_at')
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(sku__icontains=q) | Q(fabric__icontains=q) | Q(region__icontains=q))
    if sample_filter == '1':
        qs = qs.filter(is_sample=True)
    elif sample_filter == '0':
        qs = qs.filter(is_sample=False)

    return render(
        request,
        'dashboard/products.html',
        {'products': qs, 'q': q, 'sample_filter': sample_filter},
    )


@staff_member_required(login_url='dashboard:login')
@require_POST
def product_bulk_action(request):
    action = request.POST.get('action')
    ids = request.POST.getlist('product_ids')
    if not ids and action != 'deactivate_all_samples':
        messages.warning(request, 'Select at least one product.')
        return redirect('dashboard:products')

    if action == 'deactivate_all_samples':
        updated = Product.objects.filter(is_sample=True, is_active=True).update(is_active=False)
        messages.success(request, f'Deactivated {updated} sample product(s).')
    elif action == 'activate_selected':
        Product.objects.filter(id__in=ids).update(is_active=True)
        messages.success(request, 'Selected products activated.')
    elif action == 'deactivate_selected':
        Product.objects.filter(id__in=ids).update(is_active=False)
        messages.success(request, 'Selected products deactivated.')
    elif action == 'mark_real':
        Product.objects.filter(id__in=ids).update(is_sample=False)
        messages.success(request, 'Selected products marked as real inventory.')
    return redirect('dashboard:products')


@staff_member_required(login_url='dashboard:login')
def product_edit(request, pk=None):
    product = get_object_or_404(Product, pk=pk) if pk else None
    all_categories = Category.objects.order_by('group', 'sort_order', 'name')
    grouped_categories = {}
    for cat in all_categories:
        grouped_categories.setdefault(cat.get_group_display(), []).append(cat)

    if request.method == 'POST':
        name = (request.POST.get('name') or '').strip()
        sku = (request.POST.get('sku') or '').strip()
        slug = (request.POST.get('slug') or '').strip() or slugify(name)
        description = (request.POST.get('description') or '').strip()
        price = _dec(request.POST.get('price'), '0')
        compare_raw = (request.POST.get('compare_at_price') or '').strip()
        compare_at_price = _dec(compare_raw) if compare_raw else None
        discount_type = request.POST.get('discount_type') or Product.DISCOUNT_NONE
        discount_value = _dec(request.POST.get('discount_value'), '0')
        fabric = (request.POST.get('fabric') or '').strip()
        length = (request.POST.get('length') or '').strip()
        blouse_piece = (request.POST.get('blouse_piece') or '').strip()
        colour = (request.POST.get('colour') or '').strip()
        design = (request.POST.get('design') or '').strip()
        region = (request.POST.get('region') or '').strip()
        occasion = (request.POST.get('occasion') or '').strip()
        stock = max(0, int(request.POST.get('stock') or 0))
        tags = (request.POST.get('tags') or '').strip()
        verification_note = (request.POST.get('verification_note') or '').strip()

        if not name or not sku or not fabric:
            messages.error(request, 'Name, SKU, and Fabric are required.')
        else:
            if product is None:
                product = Product(sku=sku)
            else:
                product.sku = sku
            product.name = name
            product.slug = slug
            product.description = description
            product.price = price
            product.compare_at_price = compare_at_price
            product.discount_type = discount_type
            product.discount_value = discount_value
            product.fabric = fabric
            product.length = length or '5.5 metres saree + 0.8 metres unstitched blouse piece'
            product.blouse_piece = blouse_piece or 'Included (0.8 m matching unstitched blouse piece)'
            product.colour = colour
            product.design = design
            product.region = region
            product.occasion = occasion
            product.stock = stock
            product.tags = tags
            product.verification_note = verification_note
            product.is_weave_verified = request.POST.get('is_weave_verified') == 'on'
            product.is_sample = request.POST.get('is_sample') == 'on'
            product.is_active = request.POST.get('is_active') == 'on'
            product.is_bestseller = request.POST.get('is_bestseller') == 'on'
            product.is_new_arrival = request.POST.get('is_new_arrival') == 'on'
            product.is_featured = request.POST.get('is_featured') == 'on'
            product.save()

            # Sync multi-category assignments
            selected_cat_ids = [int(cid) for cid in request.POST.getlist('categories') if cid.isdigit()]
            ProductCategory.objects.filter(product=product).delete()
            for idx, cid in enumerate(selected_cat_ids):
                ProductCategory.objects.create(product=product, category_id=cid, is_primary=(idx == 0))

            # Handle deleted existing images
            delete_img_ids = [int(i) for i in request.POST.getlist('delete_image_ids') if i.isdigit()]
            if delete_img_ids:
                ProductImage.objects.filter(product=product, id__in=delete_img_ids).delete()

            # Set primary existing image
            primary_img_id = request.POST.get('primary_image_id')
            if primary_img_id and primary_img_id.isdigit():
                ProductImage.objects.filter(product=product).update(is_primary=False)
                ProductImage.objects.filter(product=product, id=int(primary_img_id)).update(is_primary=True)

            # Upload new image files
            has_primary = ProductImage.objects.filter(product=product, is_primary=True).exists()
            next_order = ProductImage.objects.filter(product=product).count() + 1
            for uploaded in request.FILES.getlist('uploaded_images'):
                ProductImage.objects.create(
                    product=product,
                    image=uploaded,
                    alt_text=product.name,
                    display_order=next_order,
                    is_primary=not has_primary,
                )
                has_primary = True
                next_order += 1

            # Optional extra image URL
            extra_url = (request.POST.get('extra_image_url') or '').strip()
            if extra_url:
                ProductImage.objects.create(
                    product=product,
                    image_url=extra_url,
                    alt_text=product.name,
                    display_order=next_order,
                    is_primary=not has_primary,
                )

            messages.success(request, f'Saved saree "{product.name}".')
            return redirect('dashboard:product_edit', pk=product.id)

    selected_ids = set(product.categories.values_list('id', flat=True)) if product else set()
    return render(
        request,
        'dashboard/product_form.html',
        {
            'product': product,
            'grouped_categories': grouped_categories,
            'selected_cat_ids': selected_ids,
        },
    )


@staff_member_required(login_url='dashboard:login')
@require_POST
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    name = product.name
    product.delete()
    messages.info(request, f'Deleted product "{name}".')
    return redirect('dashboard:products')


@staff_member_required(login_url='dashboard:login')
def category_list(request):
    group_filter = request.GET.get('group', '')
    qs = Category.objects.annotate(prod_count=Count('products')).order_by('group', 'sort_order', 'name')
    if group_filter:
        qs = qs.filter(group=group_filter)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'save':
            cat_id = request.POST.get('category_id')
            cat = get_object_or_404(Category, id=int(cat_id)) if cat_id and cat_id.isdigit() else Category()
            cat.name = (request.POST.get('name') or '').strip()
            cat.slug = (request.POST.get('slug') or '').strip() or slugify(cat.name)
            cat.group = request.POST.get('group') or Category.GROUP_COLLECTION
            cat.description = (request.POST.get('description') or '').strip()
            cat.seo_title = (request.POST.get('seo_title') or '').strip()
            cat.seo_description = (request.POST.get('seo_description') or '').strip()
            cat.sort_order = int(request.POST.get('sort_order') or 0)
            cat.is_active = request.POST.get('is_active') == 'on'
            cat.is_featured = request.POST.get('is_featured') == 'on'
            if request.FILES.get('banner_image'):
                cat.banner_image = request.FILES['banner_image']
            if (request.POST.get('banner_url') or '').strip():
                cat.banner_url = request.POST['banner_url'].strip()
            cat.save()
            messages.success(request, f'Category "{cat.name}" saved.')
        elif action == 'delete':
            cat = get_object_or_404(Category, id=int(request.POST.get('category_id')))
            cat.delete()
            messages.info(request, 'Category deleted.')
        elif action == 'toggle_featured':
            cat = get_object_or_404(Category, id=int(request.POST.get('category_id')))
            cat.is_featured = not cat.is_featured
            cat.save(update_fields=['is_featured'])
            messages.success(request, f'Updated featured status for "{cat.name}".')
        return redirect('dashboard:categories')

    edit_cat = None
    if request.GET.get('edit', '').isdigit():
        edit_cat = Category.objects.filter(id=int(request.GET['edit'])).first()

    return render(
        request,
        'dashboard/categories.html',
        {
            'categories': qs,
            'group_choices': Category.GROUP_CHOICES,
            'group_filter': group_filter,
            'edit_cat': edit_cat,
        },
    )


@staff_member_required(login_url='dashboard:login')
def banner_list(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'save':
            bid = request.POST.get('banner_id')
            banner = get_object_or_404(HomepageBanner, id=int(bid)) if bid and bid.isdigit() else HomepageBanner()
            banner.title = (request.POST.get('title') or '').strip()
            banner.subtitle = (request.POST.get('subtitle') or '').strip()
            banner.badge_text = (request.POST.get('badge_text') or '').strip()
            banner.cta_text = (request.POST.get('cta_text') or 'Shop Now').strip()
            banner.cta_url = (request.POST.get('cta_url') or '/shop/').strip()
            banner.secondary_cta_text = (request.POST.get('secondary_cta_text') or '').strip()
            banner.secondary_cta_url = (request.POST.get('secondary_cta_url') or '').strip()
            banner.slot = request.POST.get('slot') or HomepageBanner.SLOT_HERO
            banner.display_order = int(request.POST.get('display_order') or 0)
            banner.is_active = request.POST.get('is_active') == 'on'
            exp_raw = (request.POST.get('expires_at') or '').strip()
            banner.expires_at = parse_datetime(exp_raw) if exp_raw else None
            if request.FILES.get('image'):
                banner.image = request.FILES['image']
            if (request.POST.get('image_url') or '').strip():
                banner.image_url = request.POST['image_url'].strip()
            banner.save()
            messages.success(request, f'Banner "{banner.title}" saved.')
        elif action == 'delete':
            b = get_object_or_404(HomepageBanner, id=int(request.POST.get('banner_id')))
            b.delete()
            messages.info(request, 'Banner removed.')
        return redirect('dashboard:banners')

    banners = HomepageBanner.objects.order_by('slot', 'display_order', '-created_at')
    featured_collections = Category.objects.filter(group=Category.GROUP_COLLECTION).order_by('sort_order', 'name')
    return render(
        request,
        'dashboard/banners.html',
        {
            'banners': banners,
            'slot_choices': HomepageBanner.SLOT_CHOICES,
            'featured_collections': featured_collections,
        },
    )


@staff_member_required(login_url='dashboard:login')
def order_list(request):
    status_filter = request.GET.get('status', '')
    qs = Order.objects.prefetch_related('items').order_by('-created_at')
    if status_filter:
        qs = qs.filter(status=status_filter)
    return render(
        request,
        'dashboard/orders.html',
        {
            'orders': qs,
            'status_filter': status_filter,
            'status_choices': Order.STATUS_CHOICES,
        },
    )


@staff_member_required(login_url='dashboard:login')
def order_detail(request, order_number):
    order = get_object_or_404(Order.objects.prefetch_related('items__product'), order_number=order_number)
    if request.method == 'POST':
        new_status = request.POST.get('status')
        if new_status in dict(Order.STATUS_CHOICES):
            order.status = new_status
            if new_status == Order.STATUS_SHIPPED and not order.shipped_at:
                order.shipped_at = timezone.now()
            if new_status == Order.STATUS_DELIVERED and not order.delivered_at:
                order.delivered_at = timezone.now()
                if order.payment_method == Order.PAYMENT_COD:
                    order.payment_status = Order.PAY_STATUS_PAID
            order.save()
            messages.success(request, f'Order {order.order_number} updated to {order.get_status_display()}.')
        return redirect('dashboard:order_detail', order_number=order.order_number)

    return render(
        request,
        'dashboard/order_detail.html',
        {'order': order, 'status_choices': Order.STATUS_CHOICES},
    )


@staff_member_required(login_url='dashboard:login')
def discount_list(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'save':
            did = request.POST.get('discount_id')
            dc = get_object_or_404(DiscountCode, id=int(did)) if did and did.isdigit() else DiscountCode()
            dc.code = (request.POST.get('code') or '').strip().upper()
            dc.description = (request.POST.get('description') or '').strip()
            dc.discount_type = request.POST.get('discount_type') or DiscountCode.TYPE_PERCENTAGE
            dc.discount_value = _dec(request.POST.get('discount_value'), '10')
            dc.min_order_amount = _dec(request.POST.get('min_order_amount'), '0')
            max_uses_raw = (request.POST.get('max_uses') or '').strip()
            dc.max_uses = int(max_uses_raw) if max_uses_raw.isdigit() else None
            exp_raw = (request.POST.get('expires_at') or '').strip()
            if exp_raw:
                parsed = parse_datetime(exp_raw) or parse_datetime(f'{exp_raw}T23:59:59')
                if parsed and timezone.is_naive(parsed):
                    parsed = timezone.make_aware(parsed)
                dc.expires_at = parsed
            else:
                dc.expires_at = None
            dc.is_active = request.POST.get('is_active') == 'on'
            dc.save()

            cat_ids = [int(c) for c in request.POST.getlist('applicable_categories') if c.isdigit()]
            prod_ids = [int(p) for p in request.POST.getlist('applicable_products') if p.isdigit()]
            dc.applicable_categories.set(cat_ids)
            dc.applicable_products.set(prod_ids)
            messages.success(request, f'Discount code {dc.code} saved.')
        elif action == 'delete':
            dc = get_object_or_404(DiscountCode, id=int(request.POST.get('discount_id')))
            dc.delete()
            messages.info(request, 'Discount code deleted.')
        elif action == 'toggle':
            dc = get_object_or_404(DiscountCode, id=int(request.POST.get('discount_id')))
            dc.is_active = not dc.is_active
            dc.save(update_fields=['is_active'])
            messages.success(request, f'Toggled {dc.code}.')
        return redirect('dashboard:discounts')

    codes = DiscountCode.objects.annotate(
        total_uses=Count('usages'),
        total_discounted=Sum('usages__amount_discounted'),
    ).order_by('-created_at')
    recent_usages = DiscountUsage.objects.select_related('discount_code', 'order', 'user')[:15]
    edit_dc = None
    if request.GET.get('edit', '').isdigit():
        edit_dc = DiscountCode.objects.filter(id=int(request.GET['edit'])).first()

    return render(
        request,
        'dashboard/discounts.html',
        {
            'codes': codes,
            'recent_usages': recent_usages,
            'edit_dc': edit_dc,
            'categories': Category.objects.filter(is_active=True).order_by('group', 'name'),
            'products': Product.objects.filter(is_active=True).order_by('name'),
        },
    )


@staff_member_required(login_url='dashboard:login')
def customer_list(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'update_profile':
            prof = get_object_or_404(CustomerProfile, id=int(request.POST.get('profile_id')))
            prof.full_name = (request.POST.get('full_name') or '').strip() or prof.full_name
            prof.phone = (request.POST.get('phone') or '').strip()
            prof.city = (request.POST.get('city') or '').strip()
            prof.state = (request.POST.get('state') or '').strip()
            prof.notes = (request.POST.get('notes') or '').strip()
            prof.save()
            messages.success(request, f'Updated profile for {prof.full_name}.')
        elif action == 'resolve_inquiry':
            inq = get_object_or_404(ContactInquiry, id=int(request.POST.get('inquiry_id')))
            inq.is_resolved = not inq.is_resolved
            inq.save(update_fields=['is_resolved'])
            messages.success(request, 'Updated inquiry status.')
        return redirect('dashboard:customers')

    profiles = CustomerProfile.objects.select_related('user').order_by('-created_at')
    inquiries = ContactInquiry.objects.order_by('is_resolved', '-created_at')[:30]
    return render(
        request,
        'dashboard/customers.html',
        {'profiles': profiles, 'inquiries': inquiries},
    )


@staff_member_required(login_url='dashboard:login')
def business_settings_view(request):
    settings_qs = BusinessSetting.objects.order_by('setting_group', 'key')
    if request.method == 'POST':
        for setting in settings_qs:
            field_name = f'setting_{setting.key}'
            if field_name in request.POST:
                setting.value = request.POST[field_name].strip()
                setting.save(update_fields=['value', 'updated_at'])
        messages.success(request, 'Business & Storefront settings updated.')
        return redirect('dashboard:settings')

    return render(request, 'dashboard/settings.html', {'settings_list': settings_qs})


@staff_member_required(login_url='dashboard:login')
@require_http_methods(['GET', 'POST'])
def api_admin_discount_codes(request):
    if request.method == 'GET':
        data = [
            {
                'id': dc.id,
                'code': dc.code,
                'description': dc.description,
                'discount_type': dc.discount_type,
                'discount_value': float(dc.discount_value),
                'min_order_amount': float(dc.min_order_amount),
                'max_uses': dc.max_uses,
                'usage_count': dc.usages.count(),
                'is_active': dc.is_active,
                'expires_at': dc.expires_at.isoformat() if dc.expires_at else None,
            }
            for dc in DiscountCode.objects.all()
        ]
        return JsonResponse({'ok': True, 'discount_codes': data})

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'ok': False, 'message': 'Invalid JSON payload.'}, status=400)

    code = (payload.get('code') or '').strip().upper()
    if not code:
        return JsonResponse({'ok': False, 'message': 'Discount code is required.'}, status=400)

    dc = DiscountCode.objects.create(
        code=code,
        description=(payload.get('description') or '').strip(),
        discount_type=payload.get('discount_type') or DiscountCode.TYPE_PERCENTAGE,
        discount_value=_dec(payload.get('discount_value'), '10'),
        min_order_amount=_dec(payload.get('min_order_amount'), '0'),
        max_uses=payload.get('max_uses'),
        is_active=bool(payload.get('is_active', True)),
    )
    return JsonResponse({'ok': True, 'id': dc.id, 'code': dc.code}, status=201)


@staff_member_required(login_url='dashboard:login')
@require_http_methods(['PATCH', 'DELETE'])
def api_admin_discount_detail(request, pk):
    dc = get_object_or_404(DiscountCode, pk=pk)
    if request.method == 'DELETE':
        dc.delete()
        return JsonResponse({'ok': True})

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'ok': False, 'message': 'Invalid JSON payload.'}, status=400)

    for attr in ('description', 'discount_type', 'is_active'):
        if attr in payload:
            setattr(dc, attr, payload[attr])
    if 'discount_value' in payload:
        dc.discount_value = _dec(payload['discount_value'])
    if 'min_order_amount' in payload:
        dc.min_order_amount = _dec(payload['min_order_amount'])
    if 'max_uses' in payload:
        dc.max_uses = payload['max_uses']
    dc.save()
    return JsonResponse({'ok': True, 'id': dc.id, 'code': dc.code, 'is_active': dc.is_active})
