from decimal import Decimal
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify


IMAGE_EXTENSIONS = ['jpg', 'jpeg', 'png', 'webp', 'gif', 'svg']


class Category(models.Model):
    GROUP_FABRIC = 'fabric'
    GROUP_OCCASION = 'occasion'
    GROUP_REGION = 'region'
    GROUP_DESIGN = 'design'
    GROUP_COLLECTION = 'collection'

    GROUP_CHOICES = [
        (GROUP_FABRIC, 'By Fabric'),
        (GROUP_OCCASION, 'By Occasion'),
        (GROUP_REGION, 'By Regional Speciality'),
        (GROUP_DESIGN, 'By Design & Work'),
        (GROUP_COLLECTION, 'Special Collections'),
    ]

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    group = models.CharField(max_length=20, choices=GROUP_CHOICES, db_index=True)
    description = models.TextField(blank=True)
    seo_title = models.CharField(max_length=180, blank=True)
    seo_description = models.CharField(max_length=300, blank=True)
    banner_image = models.FileField(
        upload_to='categories/',
        blank=True,
        validators=[FileExtensionValidator(IMAGE_EXTENSIONS)],
    )
    banner_url = models.CharField(max_length=500, blank=True)
    parent = models.ForeignKey(
        'self',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='children',
    )
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    is_featured = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['group', 'sort_order', 'name']
        indexes = [
            models.Index(fields=['group', 'is_active', 'sort_order'], name='cat_grp_act_sort_idx'),
        ]

    def __str__(self) -> str:
        return f'{self.name} ({self.get_group_display()})'

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse('store:category_detail', kwargs={'slug': self.slug})

    @property
    def banner_src(self) -> str:
        if self.banner_image:
            try:
                return self.banner_image.url
            except ValueError:
                pass
        if self.banner_url:
            return self.banner_url
        return '/static/images/banners/category-default.svg'


class Product(models.Model):
    DISCOUNT_NONE = 'none'
    DISCOUNT_PERCENTAGE = 'percentage'
    DISCOUNT_FLAT = 'flat'

    DISCOUNT_TYPE_CHOICES = [
        (DISCOUNT_NONE, 'No Additional Discount'),
        (DISCOUNT_PERCENTAGE, 'Percentage (%)'),
        (DISCOUNT_FLAT, 'Flat Amount (₹)'),
    ]

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    sku = models.CharField(max_length=60, unique=True)
    description = models.TextField()

    price = models.DecimalField(max_digits=10, decimal_places=2)
    compare_at_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    discount_type = models.CharField(max_length=20, choices=DISCOUNT_TYPE_CHOICES, default=DISCOUNT_NONE)
    discount_value = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))

    fabric = models.CharField(max_length=100, db_index=True)
    length = models.CharField(max_length=140, default='5.5 metres saree + 0.8 metres unstitched blouse piece')
    blouse_piece = models.CharField(max_length=160, default='Included (0.8 m matching unstitched blouse piece)')
    colour = models.CharField(max_length=80, db_index=True)
    design = models.CharField(max_length=140)
    region = models.CharField(max_length=120, db_index=True)
    occasion = models.CharField(max_length=140, blank=True)

    is_weave_verified = models.BooleanField(default=False)
    verification_note = models.CharField(
        max_length=300,
        blank=True,
        default='Sample listing – weave & fabric certification must be verified with real inventory before launch.',
    )
    is_sample = models.BooleanField(default=True, db_index=True)

    stock = models.PositiveIntegerField(default=10)
    tags = models.CharField(max_length=300, blank=True)
    categories = models.ManyToManyField(
        Category,
        through='ProductCategory',
        related_name='products',
        blank=True,
    )

    is_active = models.BooleanField(default=True, db_index=True)
    is_bestseller = models.BooleanField(default=False, db_index=True)
    is_new_arrival = models.BooleanField(default=False, db_index=True)
    is_featured = models.BooleanField(default=False, db_index=True)
    popularity_score = models.PositiveIntegerField(default=0, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.CheckConstraint(condition=Q(price__gte=0), name='product_price_non_negative'),
            models.CheckConstraint(condition=Q(discount_value__gte=0), name='product_discount_non_negative'),
        ]
        indexes = [
            models.Index(fields=['is_active', '-created_at'], name='prod_act_created_idx'),
            models.Index(fields=['is_active', 'price'], name='prod_act_price_idx'),
            models.Index(fields=['is_active', '-popularity_score'], name='prod_act_pop_idx'),
        ]

    def __str__(self) -> str:
        return f'{self.name} ({self.sku})'

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse('store:product_detail', kwargs={'slug': self.slug})

    @property
    def effective_price(self) -> Decimal:
        base = self.price or Decimal('0.00')
        if self.discount_type == self.DISCOUNT_PERCENTAGE and self.discount_value > 0:
            pct = min(self.discount_value, Decimal('95'))
            discounted = (base * (Decimal('100') - pct) / Decimal('100')).quantize(Decimal('0.01'))
            return max(Decimal('0.00'), discounted)
        if self.discount_type == self.DISCOUNT_FLAT and self.discount_value > 0:
            return max(Decimal('0.00'), (base - self.discount_value).quantize(Decimal('0.01')))
        return base.quantize(Decimal('0.01'))

    @property
    def original_price(self) -> Decimal | None:
        eff = self.effective_price
        if self.compare_at_price and self.compare_at_price > eff:
            return self.compare_at_price.quantize(Decimal('0.01'))
        if self.price and self.price > eff:
            return self.price.quantize(Decimal('0.01'))
        return None

    @property
    def discount_percent(self) -> int:
        orig = self.original_price
        eff = self.effective_price
        if orig and orig > eff and orig > 0:
            return int(round(((orig - eff) / orig) * 100))
        return 0

    @property
    def in_stock(self) -> bool:
        return self.stock > 0

    @property
    def availability_label(self) -> str:
        if self.stock <= 0:
            return 'Out of Stock'
        if self.stock <= 3:
            return f'Only {self.stock} Left'
        return 'In Stock · Ready to Dispatch'

    def get_ordered_images(self):
        return list(self.images.all())

    @property
    def primary_image_src(self) -> str:
        imgs = self.get_ordered_images()
        for img in imgs:
            if img.is_primary and img.src:
                return img.src
        if imgs and imgs[0].src:
            return imgs[0].src
        return '/static/images/samples/saree-placeholder.svg'

    @property
    def secondary_image_src(self) -> str:
        imgs = self.get_ordered_images()
        if len(imgs) > 1 and imgs[1].src:
            return imgs[1].src
        return self.primary_image_src

    @property
    def tag_list(self) -> list[str]:
        return [t.strip() for t in self.tags.split(',') if t.strip()]


class ProductCategory(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='product_category_links')
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='category_product_links')
    is_primary = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['product', 'category'], name='uniq_product_category'),
        ]
        indexes = [
            models.Index(fields=['category', 'product'], name='prodcat_cat_prod_idx'),
        ]

    def __str__(self) -> str:
        return f'{self.product.name} → {self.category.name}'


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    image = models.FileField(
        upload_to='products/',
        blank=True,
        validators=[FileExtensionValidator(IMAGE_EXTENSIONS)],
    )
    image_url = models.CharField(max_length=500, blank=True)
    alt_text = models.CharField(max_length=200, blank=True)
    display_order = models.PositiveIntegerField(default=0)
    is_primary = models.BooleanField(default=False)

    class Meta:
        ordering = ['-is_primary', 'display_order', 'id']

    def __str__(self) -> str:
        return f'Image #{self.id} for {self.product.name}'

    @property
    def src(self) -> str:
        if self.image:
            try:
                return self.image.url
            except ValueError:
                pass
        return self.image_url or ''


class BusinessSetting(models.Model):
    key = models.CharField(max_length=80, unique=True)
    label = models.CharField(max_length=140)
    value = models.TextField(blank=True)
    setting_group = models.CharField(max_length=40, default='general', db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['setting_group', 'key']

    def __str__(self) -> str:
        return f'{self.label} ({self.key})'

    @classmethod
    def as_dict(cls) -> dict[str, str]:
        return {item.key: item.value for item in cls.objects.all()}

    @classmethod
    def get_value(cls, key: str, default: str = '') -> str:
        obj = cls.objects.filter(key=key).first()
        return obj.value if obj and obj.value != '' else default


class HomepageBanner(models.Model):
    SLOT_HERO = 'hero'
    SLOT_EDITORIAL = 'editorial'
    SLOT_PROMO = 'promo'

    SLOT_CHOICES = [
        (SLOT_HERO, 'Hero Banner'),
        (SLOT_EDITORIAL, 'Editorial Spotlight'),
        (SLOT_PROMO, 'Promotional Strip'),
    ]

    title = models.CharField(max_length=200)
    subtitle = models.TextField(blank=True)
    badge_text = models.CharField(max_length=80, blank=True)
    cta_text = models.CharField(max_length=60, default='Shop Now')
    cta_url = models.CharField(max_length=300, default='/shop/')
    secondary_cta_text = models.CharField(max_length=60, blank=True)
    secondary_cta_url = models.CharField(max_length=300, blank=True)
    image = models.FileField(
        upload_to='banners/',
        blank=True,
        validators=[FileExtensionValidator(IMAGE_EXTENSIONS)],
    )
    image_url = models.CharField(max_length=500, blank=True)
    slot = models.CharField(max_length=20, choices=SLOT_CHOICES, default=SLOT_HERO, db_index=True)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['slot', 'display_order', '-created_at']

    def __str__(self) -> str:
        return f'{self.title} [{self.get_slot_display()}]'

    @property
    def image_src(self) -> str:
        if self.image:
            try:
                return self.image.url
            except ValueError:
                pass
        return self.image_url or '/static/images/banners/hero-luxury-saree.svg'

    @property
    def is_live(self) -> bool:
        if not self.is_active:
            return False
        if self.expires_at and self.expires_at < timezone.now():
            return False
        return True


class Testimonial(models.Model):
    customer_name = models.CharField(max_length=120)
    city = models.CharField(max_length=80, blank=True)
    quote = models.TextField()
    rating = models.PositiveSmallIntegerField(default=5, validators=[MinValueValidator(1), MaxValueValidator(5)])
    product_title = models.CharField(max_length=180, blank=True)
    is_sample = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['display_order', 'id']

    def __str__(self) -> str:
        return f'{self.customer_name} ({self.rating}★)'


class NewsletterSubscriber(models.Model):
    email = models.EmailField(unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self) -> str:
        return self.email


class ContactInquiry(models.Model):
    name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=30, blank=True)
    subject = models.CharField(max_length=200)
    message = models.TextField()
    is_resolved = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Contact Inquiries'

    def __str__(self) -> str:
        return f'{self.name} — {self.subject}'
