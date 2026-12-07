from django.db.utils import OperationalError, ProgrammingError
from .models import Cart, WishlistItem


def get_or_create_cart(request):
    """Retrieve or create the active DB cart for authenticated users or anonymous sessions."""
    if request.user.is_authenticated:
        cart = Cart.objects.filter(user=request.user).first()
        if not cart:
            if not request.session.session_key:
                request.session.create()
            session_cart = Cart.objects.filter(session_key=request.session.session_key, user__isnull=True).first()
            if session_cart:
                session_cart.user = request.user
                session_cart.save(update_fields=['user', 'updated_at'])
                cart = session_cart
            else:
                cart = Cart.objects.create(user=request.user, session_key=request.session.session_key or '')
        return cart

    if not request.session.session_key:
        request.session.create()
    cart, _ = Cart.objects.get_or_create(
        session_key=request.session.session_key,
        user__isnull=True,
    )
    return cart


def cart_context(request):
    """Provide global cart count and user wishlist product IDs safely."""
    cart_count = 0
    wishlist_ids = set()
    try:
        if request.user.is_authenticated:
            cart = Cart.objects.filter(user=request.user).first()
            wishlist_ids = set(
                WishlistItem.objects.filter(user=request.user).values_list('product_id', flat=True)
            )
        elif request.session.session_key:
            cart = Cart.objects.filter(session_key=request.session.session_key, user__isnull=True).first()
        else:
            cart = None

        if cart:
            cart_count = cart.total_items
    except (OperationalError, ProgrammingError):
        pass

    return {
        'cart_count': cart_count,
        'wishlist_product_ids': wishlist_ids,
    }
