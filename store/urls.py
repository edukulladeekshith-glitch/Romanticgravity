from django.urls import path
from . import views

app_name = 'store'

urlpatterns = [
    path('', views.home, name='home'),
    path('shop/', views.shop, name='shop'),
    path('category/<slug:slug>/', views.category_detail, name='category_detail'),
    path('saree/<slug:slug>/', views.product_detail, name='product_detail'),
    path('search/', views.search_view, name='search'),
    path('about/', views.about, name='about'),
    path('contact/', views.contact, name='contact'),
    path('faq/', views.faq, name='faq'),
    path('policies/shipping/', views.policy_shipping, name='policy_shipping'),
    path('policies/returns/', views.policy_returns, name='policy_returns'),
    path('policies/privacy/', views.policy_privacy, name='policy_privacy'),
    path('policies/terms/', views.policy_terms, name='policy_terms'),
    path('api/products/', views.api_products, name='api_products'),
    path('api/newsletter/', views.api_newsletter, name='api_newsletter'),
]
