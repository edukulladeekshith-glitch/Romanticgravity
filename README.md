# Luxury Indian Saree E-Commerce Platform

A production-ready full-stack Indian saree boutique built on **Django 6.1.4** with a bespoke Ivory (`#FAF6EF`), Deep Maroon (`#641C32`), Burgundy (`#812C43`), and Antique Gold (`#C6A15B`) storefront, full 97-category dynamic catalogue, multi-image Product Details Pages, database-backed shopping bag, server-verified Razorpay & COD checkout, discount code engine, WhatsApp concierge ordering, and a protected Store Admin Dashboard.

---

## 1. Quick Start (Local Development)

```powershell
# 1. Run migrations
.venv\Scripts\python.exe manage.py migrate

# 2. Seed all 97 categories, 36 marked sample sarees, SVG imagery, banners & discount codes
.venv\Scripts\python.exe manage.py seed_saree_catalog

# 3. Start the development server
.venv\Scripts\python.exe manage.py runserver
```

- **Storefront:** `http://127.0.0.1:8000/`
- **Store Admin Dashboard:** `http://127.0.0.1:8000/dashboard/`
  - Create or update a staff admin account via `.venv\Scripts\python.exe manage.py createsuperuser` (or set `ADMIN_SEED_PASSWORD` in `.env` before running `seed_saree_catalog`, or reset with `manage.py changepassword admin`).
- **Django Admin:** `http://127.0.0.1:8000/django-admin/`

---

## 2. Pre-Launch Checklist (Placeholders to Replace)

> [!IMPORTANT]
> This build includes marked placeholder content (`is_sample=True`) and placeholder business details so you can test the entire e-commerce flow safely before launch.

1. **Brand Identity & Contact Details:**
   - Open **Store Admin Dashboard → Business & WhatsApp Settings** (`/dashboard/settings/`) to replace:
     - `brand_name` (currently placeholder `Vastra Atelier`)
     - `whatsapp_number` (digits only with country code, e.g., `9198XXXXXXXX`)
     - `contact_email`, `contact_phone`, `store_address`, `instagram_handle`
     - `free_shipping_threshold`, `shipping_fee`, `shipping_info_text`, `return_policy_text`
2. **Sample Products & Weave Verification:**
   - All 36 seeded sarees are flagged `is_sample=True`, `is_weave_verified=False`, and carry a `"SAMPLE – replace before launch"` watermark on generated SVG imagery.
   - Replace them with real inventory photography and verified fabric/weaving provenance in **Store Admin Dashboard → Products** (`/dashboard/products/`), or use **Deactivate All Samples** in bulk.
3. **Razorpay Keys (Online Payments):**
   - Copy `.env.example` to `.env` and populate:
     ```env
     RAZORPAY_KEY_ID=your_razorpay_key_id
     RAZORPAY_KEY_SECRET=your_razorpay_key_secret
     ```
   - Never expose `RAZORPAY_KEY_SECRET` in frontend templates or client JS. Payment confirmation uses server-side order creation (`POST /api/checkout/`) and constant-time HMAC-SHA256 signature verification (`POST /api/checkout/verify-payment/`).
4. **PostgreSQL / Supabase Database (Optional Production DB):**
   - By default, local development uses `db.sqlite3`.
   - To connect PostgreSQL or Supabase Postgres in production, install `psycopg[binary]` and set `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, and `PGSSLMODE=require` in `.env` / hosting environment variables.

---

## 3. Implemented Architecture

- **`store` app:** `Category` (97 categories across Fabric, Occasion, Regional Speciality, Design & Work, Special Collections), `Product` + `ProductCategory` (many-to-many) + `ProductImage`, `HomepageBanner`, `BusinessSetting`, `Testimonial`, `NewsletterSubscriber`, `ContactInquiry`.
- **`orders` app:** `Cart` & `CartItem` (session + authenticated merge), `WishlistItem` (auth-gated), `CustomerProfile`, `DiscountCode` & `DiscountUsage` (percentage/flat, expiry, usage limits, category/product restrictions), `Order` & `OrderItem`, Razorpay + COD checkout, guest & logged-in order tracking.
- **`dashboard` app:** Staff-protected Store Admin Dashboard (`/dashboard/`) for full CRUD on products, multi-category assignments, multi-image uploads, categories, banners, orders, discount codes + usage analytics, customer inquiries, and business settings.

---

## 4. Verification Commands

```powershell
.venv\Scripts\python.exe manage.py check
.venv\Scripts\python.exe manage.py test --verbosity 2
```
