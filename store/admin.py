from django.contrib import admin
from .models import (
    BusinessSetting,
    Category,
    ContactInquiry,
    HomepageBanner,
    NewsletterSubscriber,
    Product,
    ProductCategory,
    ProductImage,
    Testimonial,
)


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


class ProductCategoryInline(admin.TabularInline):
    model = ProductCategory
    extra = 1


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'group', 'sort_order', 'is_active', 'is_featured')
    list_filter = ('group', 'is_active', 'is_featured')
    search_fields = ('name', 'slug', 'description')
    prepopulated_fields = {'slug': ('name',)}
    ordering = ('group', 'sort_order', 'name')


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'sku',
        'fabric',
        'region',
        'price',
        'stock',
        'is_sample',
        'is_weave_verified',
        'is_active',
    )
    list_filter = ('is_sample', 'is_weave_verified', 'is_active', 'is_bestseller', 'is_new_arrival', 'fabric', 'region')
    search_fields = ('name', 'sku', 'fabric', 'region', 'colour', 'design', 'tags')
    prepopulated_fields = {'slug': ('name',)}
    inlines = [ProductImageInline, ProductCategoryInline]


@admin.register(BusinessSetting)
class BusinessSettingAdmin(admin.ModelAdmin):
    list_display = ('key', 'label', 'setting_group', 'updated_at')
    list_filter = ('setting_group',)
    search_fields = ('key', 'label', 'value')


@admin.register(HomepageBanner)
class HomepageBannerAdmin(admin.ModelAdmin):
    list_display = ('title', 'slot', 'display_order', 'is_active', 'expires_at')
    list_filter = ('slot', 'is_active')
    ordering = ('slot', 'display_order')


@admin.register(Testimonial)
class TestimonialAdmin(admin.ModelAdmin):
    list_display = ('customer_name', 'city', 'rating', 'is_sample', 'is_active', 'display_order')
    list_filter = ('is_sample', 'is_active', 'rating')


@admin.register(NewsletterSubscriber)
class NewsletterSubscriberAdmin(admin.ModelAdmin):
    list_display = ('email', 'is_active', 'created_at')
    search_fields = ('email',)


@admin.register(ContactInquiry)
class ContactInquiryAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'subject', 'is_resolved', 'created_at')
    list_filter = ('is_resolved',)
    search_fields = ('name', 'email', 'subject', 'message')
