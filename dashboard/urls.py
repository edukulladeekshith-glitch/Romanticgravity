from django.urls import path
from . import views

app_name = 'dashboard'

urlpatterns = [
    path('dashboard/login/', views.dashboard_login, name='login'),
    path('dashboard/logout/', views.dashboard_logout, name='logout'),
    path('dashboard/', views.overview, name='overview'),
    path('dashboard/products/', views.product_list, name='products'),
    path('dashboard/products/bulk/', views.product_bulk_action, name='product_bulk'),
    path('dashboard/products/add/', views.product_edit, name='product_add'),
    path('dashboard/products/<int:pk>/edit/', views.product_edit, name='product_edit'),
    path('dashboard/products/<int:pk>/delete/', views.product_delete, name='product_delete'),
    path('dashboard/categories/', views.category_list, name='categories'),
    path('dashboard/banners/', views.banner_list, name='banners'),
    path('dashboard/orders/', views.order_list, name='orders'),
    path('dashboard/orders/<str:order_number>/', views.order_detail, name='order_detail'),
    path('dashboard/discounts/', views.discount_list, name='discounts'),
    path('dashboard/customers/', views.customer_list, name='customers'),
    path('dashboard/settings/', views.business_settings_view, name='settings'),
    path('api/admin/discount-codes/', views.api_admin_discount_codes, name='api_discount_codes'),
    path('api/admin/discount-codes/<int:pk>/', views.api_admin_discount_detail, name='api_discount_detail'),
]
