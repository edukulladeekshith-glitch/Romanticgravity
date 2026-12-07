function getCsrfToken() {
  const match = document.cookie.match(/csrftoken=([^;]+)/);
  if (match) return decodeURIComponent(match[1]);
  const meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.getAttribute('content') : '';
}

function showToast(message, isError = false) {
  const el = document.getElementById('globalToast');
  if (!el) return;
  el.textContent = message;
  el.style.borderColor = isError ? '#E05D5D' : '#C6A15B';
  el.classList.add('show');
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => el.classList.remove('show'), 3200);
}

function updateCartBadge(count) {
  document.querySelectorAll('[data-cart-badge]').forEach((badge) => {
    badge.textContent = count;
    badge.style.display = count > 0 ? 'inline-flex' : 'none';
  });
}

document.addEventListener('DOMContentLoaded', () => {
  // Search Bar Toggle
  const searchBtn = document.getElementById('toggleSearchBtn');
  const searchOverlay = document.getElementById('searchOverlay');
  if (searchBtn && searchOverlay) {
    searchBtn.addEventListener('click', () => {
      searchOverlay.classList.toggle('open');
      const input = searchOverlay.querySelector('input[name="q"]');
      if (searchOverlay.classList.contains('open') && input) input.focus();
    });
  }

  // Mobile Drawer
  const mobileDrawer = document.getElementById('mobileDrawer');
  const openMobileBtn = document.getElementById('openMobileNav');
  const closeMobileBtn = document.getElementById('closeMobileNav');
  if (openMobileBtn && mobileDrawer) {
    openMobileBtn.addEventListener('click', () => mobileDrawer.classList.add('open'));
  }
  if (closeMobileBtn && mobileDrawer) {
    closeMobileBtn.addEventListener('click', () => mobileDrawer.classList.remove('open'));
  }
  if (mobileDrawer) {
    mobileDrawer.addEventListener('click', (e) => {
      if (e.target === mobileDrawer) mobileDrawer.classList.remove('open');
    });
  }
  document.querySelectorAll('.mobile-acc-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = document.getElementById(btn.dataset.target);
      if (target) target.classList.toggle('open');
    });
  });

  // AJAX Wishlist Toggle
  document.querySelectorAll('[data-wishlist-toggle]').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      e.preventDefault();
      const productId = btn.dataset.productId;
      try {
        const res = await fetch('/api/wishlist/toggle/', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCsrfToken(),
            'X-Requested-With': 'XMLHttpRequest',
          },
          body: JSON.stringify({ product_id: productId }),
        });
        const data = await res.json();
        if (res.status === 401 && data.login_url) {
          showToast(data.message || 'Please sign in to save sarees.');
          setTimeout(() => {
            window.location.href = `${data.login_url}?next=${encodeURIComponent(window.location.pathname)}`;
          }, 900);
          return;
        }
        if (data.ok) {
          btn.classList.toggle('active', data.wishlisted);
          btn.setAttribute('aria-pressed', data.wishlisted ? 'true' : 'false');
          showToast(data.message);
        } else {
          showToast(data.message || 'Unable to update wishlist.', true);
        }
      } catch {
        showToast('Network error updating wishlist.', true);
      }
    });
  });

  // AJAX Quick Add to Bag
  document.querySelectorAll('[data-ajax-add-cart]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const productId = btn.dataset.productId;
      try {
        const res = await fetch('/api/cart/', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCsrfToken(),
            'X-Requested-With': 'XMLHttpRequest',
          },
          body: JSON.stringify({ action: 'add', product_id: productId, quantity: 1 }),
        });
        const data = await res.json();
        if (data.ok) {
          updateCartBadge(data.cart.item_count);
          showToast(data.message);
        } else {
          showToast(data.message || 'Could not add to bag.', true);
        }
      } catch {
        showToast('Network error adding to bag.', true);
      }
    });
  });

  // PDP Gallery Switcher
  const mainImg = document.getElementById('pdpMainImage');
  document.querySelectorAll('[data-pdp-thumb]').forEach((thumb) => {
    thumb.addEventListener('click', () => {
      if (mainImg) mainImg.src = thumb.dataset.src;
      document.querySelectorAll('[data-pdp-thumb]').forEach((t) => t.classList.remove('active'));
      thumb.classList.add('active');
    });
  });

  // Newsletter AJAX Form
  const nlForm = document.getElementById('newsletterForm');
  if (nlForm) {
    nlForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const emailInput = nlForm.querySelector('input[name="email"]');
      const msgEl = document.getElementById('newsletterMsg');
      try {
        const res = await fetch('/api/newsletter/', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCsrfToken(),
            'X-Requested-With': 'XMLHttpRequest',
          },
          body: JSON.stringify({ email: emailInput.value }),
        });
        const data = await res.json();
        if (msgEl) {
          msgEl.textContent = data.message;
          msgEl.style.color = data.ok ? '#C6A15B' : '#E8A6A6';
        }
        if (data.ok) emailInput.value = '';
      } catch {
        if (msgEl) msgEl.textContent = 'Unable to subscribe right now.';
      }
    });
  }
});
