from django.urls import path
from . import views

app_name = 'orders'

urlpatterns = [
    path('cart/', views.cart_view, name='cart'),
    path('cart/add/', views.cart_add, name='cart_add'),
    path('cart/update/', views.cart_update, name='cart_update'),
    path('cart/remove/', views.cart_remove, name='cart_remove'),
    path('api/cart/', views.api_cart, name='api_cart'),
    path('checkout/', views.checkout_view, name='checkout'),
    path('checkout/confirmation/<str:order_number>/', views.order_confirmation, name='order_confirmation'),
    path('api/checkout/', views.api_checkout, name='api_checkout'),
    path('api/checkout/validate-discount/', views.api_validate_discount, name='api_validate_discount'),
    path('api/checkout/verify-payment/', views.api_verify_payment, name='api_verify_payment'),
    path('wishlist/', views.wishlist_view, name='wishlist'),
    path('api/wishlist/toggle/', views.api_wishlist_toggle, name='api_wishlist_toggle'),
    path('account/login/', views.login_view, name='login'),
    path('account/register/', views.register_view, name='register'),
    path('account/logout/', views.logout_view, name='logout'),
    path('account/', views.account_view, name='account'),
    path('account/orders/', views.my_orders_view, name='my_orders'),
    path('orders/track/', views.track_order_view, name='track_order'),
]
