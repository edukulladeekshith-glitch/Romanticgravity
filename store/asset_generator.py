from html import escape
from pathlib import Path
from django.conf import settings


PALETTE_MAP = {
    'Deep Maroon': ('#641C32', '#3E0F1E', '#C6A15B'),
    'Crimson Red': ('#8E1B2B', '#580D18', '#D4AF6A'),
    'Royal Gold': ('#B58938', '#7A581B', '#FAF0D7'),
    'Emerald Green': ('#144D3A', '#0B2F23', '#C6A15B'),
    'Peacock Blue': ('#124E66', '#0A2F3E', '#D5B26E'),
    'Ivory Cream': ('#EFE4CF', '#D5C3A1', '#812C43'),
    'Mustard Yellow': ('#C78D20', '#8A5B0B', '#641C32'),
    'Blush Pink': ('#D68C9A', '#9E5463', '#C6A15B'),
    'Midnight Indigo': ('#1D2951', '#0E1633', '#D4B06A'),
    'Kora Off-White': ('#F4EDE0', '#DDD0B8', '#C6A15B'),
    'Wine Burgundy': ('#6F1D3A', '#420F21', '#D6B676'),
    'Saffron Orange': ('#C85A17', '#863709', '#E6C27A'),
    'Sage Green': ('#5A745F', '#3A4E3E', '#C6A15B'),
    'Plum Violet': ('#4E234E', '#2D112D', '#D2AE6D'),
    'Rosewood': ('#8F3D4C', '#5C222D', '#D8B979'),
    'Teal': ('#1B5E63', '#0F3A3D', '#C6A15B'),
    'Charcoal Black': ('#2B2523', '#161312', '#C6A15B'),
    'Coral Peach': ('#D96B52', '#9C422E', '#E5C37E'),
}


def _motif_pattern(pattern_id: str, design: str, accent: str) -> str:
    d = design.lower()
    if 'ikat' in d or 'pochampally' in d or 'patola' in d:
        return f'''
        <pattern id="{pattern_id}" width="44" height="44" patternUnits="userSpaceOnUse">
          <polygon points="22,4 38,22 22,40 6,22" fill="none" stroke="{accent}" stroke-width="1.4" opacity="0.45"/>
          <polygon points="22,12 30,22 22,32 14,22" fill="{accent}" opacity="0.22"/>
        </pattern>'''
    if 'bandhani' in d or 'mirror' in d or 'sequin' in d:
        return f'''
        <pattern id="{pattern_id}" width="32" height="32" patternUnits="userSpaceOnUse">
          <circle cx="16" cy="16" r="4.5" fill="none" stroke="{accent}" stroke-width="1.3" opacity="0.55"/>
          <circle cx="16" cy="16" r="1.6" fill="{accent}" opacity="0.7"/>
          <circle cx="4" cy="4" r="1.2" fill="{accent}" opacity="0.4"/>
        </pattern>'''
    if 'checks' in d:
        return f'''
        <pattern id="{pattern_id}" width="36" height="36" patternUnits="userSpaceOnUse">
          <path d="M 36 0 L 0 0 0 36" fill="none" stroke="{accent}" stroke-width="1.2" opacity="0.42"/>
          <circle cx="18" cy="18" r="2.2" fill="{accent}" opacity="0.35"/>
        </pattern>'''
    if 'striped' in d or 'leheriya' in d:
        return f'''
        <pattern id="{pattern_id}" width="28" height="28" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">
          <line x1="0" y1="0" x2="0" y2="28" stroke="{accent}" stroke-width="2.4" opacity="0.38"/>
          <line x1="14" y1="0" x2="14" y2="28" stroke="{accent}" stroke-width="0.9" opacity="0.24"/>
        </pattern>'''
    if 'floral' in d or 'kalamkari' in d or 'digital' in d or 'block' in d or 'hand-painted' in d:
        return f'''
        <pattern id="{pattern_id}" width="52" height="52" patternUnits="userSpaceOnUse">
          <circle cx="26" cy="26" r="6" fill="none" stroke="{accent}" stroke-width="1.1" opacity="0.48"/>
          <path d="M26 14 C30 20, 30 20, 26 26 C22 20, 22 20, 26 14 Z" fill="{accent}" opacity="0.28"/>
          <path d="M26 38 C30 32, 30 32, 26 26 C22 32, 22 32, 26 38 Z" fill="{accent}" opacity="0.28"/>
          <path d="M14 26 C20 22, 20 22, 26 26 C20 30, 20 30, 14 26 Z" fill="{accent}" opacity="0.28"/>
          <path d="M38 26 C32 22, 32 22, 26 26 C32 30, 32 30, 38 26 Z" fill="{accent}" opacity="0.28"/>
        </pattern>'''
    # Classic Butta / Zari / Temple default
    return f'''
    <pattern id="{pattern_id}" width="48" height="48" patternUnits="userSpaceOnUse">
      <path d="M24 12 L29 22 L24 32 L19 22 Z" fill="{accent}" opacity="0.32"/>
      <circle cx="24" cy="22" r="2.2" fill="{accent}" opacity="0.55"/>
      <circle cx="6" cy="6" r="1.2" fill="{accent}" opacity="0.28"/>
    </pattern>'''


def _temple_border(accent: str, y_pos: int) -> str:
    spikes = []
    for x in range(0, 600, 24):
        spikes.append(f'{x},{y_pos} {x+12},{y_pos-14} {x+24},{y_pos}')
    pts = ' '.join(spikes)
    return f'<polyline points="{pts}" fill="none" stroke="{accent}" stroke-width="1.8" opacity="0.85"/>'


def build_product_svg(
    sku: str,
    name: str,
    fabric: str,
    colour: str,
    design: str,
    region: str,
    view_type: int,
) -> str:
    primary, dark, accent = PALETTE_MAP.get(colour, ('#641C32', '#3B0D1C', '#C6A15B'))
    pid = f'pat_{sku.replace("-", "_")}_{view_type}'
    motif = _motif_pattern(pid, design, accent)
    safe_name = escape(name[:42])
    safe_sub = escape(f'{fabric} · {region}')
    view_labels = {
        1: 'DRAPE & ZARI BORDER VIEW',
        2: 'SIGNATURE PALLU SHOWCASE',
        3: 'WEAVE & MOTIF CLOSE-UP',
    }
    view_label = view_labels.get(view_type, 'ATELIER VIEW')

    if view_type == 1:
        composition = f'''
        <!-- Ivory Studio Backdrop -->
        <rect width="600" height="750" fill="#FAF6EF"/>
        <rect x="18" y="18" width="564" height="714" fill="none" stroke="#C6A15B" stroke-width="1.4" opacity="0.6"/>
        <!-- Pleated Saree Drape Silhouette -->
        <path d="M90 60 C210 35, 390 35, 510 60 L540 670 C400 695, 200 695, 60 670 Z" fill="url(#silkGrad_{pid})"/>
        <path d="M90 60 C210 35, 390 35, 510 60 L540 670 C400 695, 200 695, 60 670 Z" fill="url(#{pid})"/>
        <!-- Flowing Pleat Shadows -->
        <path d="M180 55 L155 680" stroke="{dark}" stroke-width="26" opacity="0.22"/>
        <path d="M250 50 L235 685" stroke="{dark}" stroke-width="18" opacity="0.18"/>
        <path d="M330 50 L335 685" stroke="{accent}" stroke-width="2" opacity="0.25"/>
        <path d="M415 55 L440 680" stroke="{dark}" stroke-width="22" opacity="0.2"/>
        <!-- Zari Gold Bottom & Side Borders -->
        <rect x="64" y="595" width="472" height="58" fill="{dark}" opacity="0.92"/>
        <rect x="64" y="598" width="472" height="5" fill="{accent}" opacity="0.88"/>
        <rect x="64" y="644" width="472" height="5" fill="{accent}" opacity="0.88"/>
        {_temple_border(accent, 595)}
        <!-- Pallu Diagonal Fold -->
        <path d="M310 52 L512 60 L530 340 L375 310 Z" fill="{dark}" opacity="0.72"/>
        <path d="M310 52 L512 60 L530 340 L375 310 Z" fill="url(#{pid})" opacity="0.85"/>
        <line x1="310" y1="52" x2="375" y2="310" stroke="{accent}" stroke-width="3" opacity="0.9"/>
        '''
    elif view_type == 2:
        composition = f'''
        <rect width="600" height="750" fill="{dark}"/>
        <rect x="20" y="20" width="560" height="710" fill="url(#silkGrad_{pid})" stroke="{accent}" stroke-width="2"/>
        <rect x="42" y="42" width="516" height="666" fill="url(#{pid})" stroke="{accent}" stroke-width="1.2" opacity="0.95"/>
        <!-- Ornate Pallu Medallion -->
        <circle cx="300" cy="340" r="145" fill="{dark}" opacity="0.72" stroke="{accent}" stroke-width="2.5"/>
        <circle cx="300" cy="340" r="118" fill="none" stroke="{accent}" stroke-width="1.2" stroke-dasharray="6 4"/>
        <circle cx="300" cy="340" r="82" fill="none" stroke="{accent}" stroke-width="1.8"/>
        <polygon points="300,238 338,340 300,442 262,340" fill="none" stroke="{accent}" stroke-width="1.8" opacity="0.9"/>
        <polygon points="198,340 300,302 402,340 300,378" fill="none" stroke="{accent}" stroke-width="1.8" opacity="0.9"/>
        <circle cx="300" cy="340" r="24" fill="{accent}" opacity="0.85"/>
        <!-- Zari Pallu Stripes -->
        <rect x="42" y="540" width="516" height="12" fill="{accent}" opacity="0.8"/>
        <rect x="42" y="564" width="516" height="5" fill="{accent}" opacity="0.6"/>
        <rect x="42" y="582" width="516" height="18" fill="{dark}" opacity="0.85"/>
        {_temple_border(accent, 540)}
        '''
    else:
        composition = f'''
        <rect width="600" height="750" fill="url(#silkGrad_{pid})"/>
        <rect width="600" height="750" fill="url(#{pid})"/>
        <!-- Macro Weave Crosshatch -->
        <rect x="0" y="460" width="600" height="165" fill="{dark}" opacity="0.9"/>
        <rect x="0" y="468" width="600" height="6" fill="{accent}" opacity="0.9"/>
        <rect x="0" y="612" width="600" height="6" fill="{accent}" opacity="0.9"/>
        {_temple_border(accent, 460)}
        <rect x="28" y="28" width="544" height="694" fill="none" stroke="{accent}" stroke-width="1.6" opacity="0.7"/>
        <text x="300" y="545" text-anchor="middle" font-family="Georgia, serif" font-size="22" letter-spacing="5" fill="{accent}">ZARI &amp; WEAVE DETAIL</text>
        '''

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 750" role="img" aria-label="{safe_name}">
  <defs>
    <linearGradient id="silkGrad_{pid}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{primary}"/>
      <stop offset="45%" stop-color="{dark}"/>
      <stop offset="75%" stop-color="{primary}"/>
      <stop offset="100%" stop-color="{dark}"/>
    </linearGradient>
    {motif}
  </defs>
  {composition}
  <!-- Bottom Editorial Caption Plate -->
  <rect x="34" y="655" width="532" height="64" rx="4" fill="#292321" fill-opacity="0.86" stroke="#C6A15B" stroke-width="1"/>
  <text x="300" y="680" text-anchor="middle" font-family="Georgia, serif" font-size="16" fill="#FAF6EF">{safe_name}</text>
  <text x="300" y="702" text-anchor="middle" font-family="Arial, sans-serif" font-size="11" letter-spacing="2" fill="#C6A15B">{safe_sub} · {view_label}</text>
  <!-- Clear SAMPLE Watermark -->
  <g transform="translate(300,320) rotate(-24)">
    <rect x="-185" y="-22" width="370" height="44" rx="22" fill="#292321" fill-opacity="0.48" stroke="#C6A15B" stroke-opacity="0.7" stroke-width="1.2"/>
    <text x="0" y="6" text-anchor="middle" font-family="Arial, sans-serif" font-size="13" font-weight="bold" letter-spacing="2.5" fill="#FAF6EF" fill-opacity="0.92">SAMPLE – REPLACE BEFORE LAUNCH</text>
  </g>
</svg>'''


def build_banner_svg(title: str, subtitle: str, primary: str = '#641C32', dark: str = '#3B0D1C', accent: str = '#C6A15B') -> str:
    safe_title = escape(title)
    safe_sub = escape(subtitle)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1400 620" role="img" aria-label="{safe_title}">
  <defs>
    <linearGradient id="heroGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{dark}"/>
      <stop offset="55%" stop-color="{primary}"/>
      <stop offset="100%" stop-color="#812C43"/>
    </linearGradient>
    <pattern id="heroPattern" width="64" height="64" patternUnits="userSpaceOnUse">
      <circle cx="32" cy="32" r="16" fill="none" stroke="{accent}" stroke-width="0.9" opacity="0.22"/>
      <polygon points="32,12 40,32 32,52 24,32" fill="{accent}" opacity="0.12"/>
    </pattern>
  </defs>
  <rect width="1400" height="620" fill="url(#heroGrad)"/>
  <rect width="1400" height="620" fill="url(#heroPattern)"/>
  <!-- Draping Silk Curves -->
  <path d="M820 0 C920 210, 1080 390, 1400 540 L1400 0 Z" fill="{dark}" opacity="0.55"/>
  <path d="M940 0 C1020 180, 1180 340, 1400 430 L1400 0 Z" fill="{accent}" opacity="0.16"/>
  <rect x="28" y="28" width="1344" height="564" fill="none" stroke="{accent}" stroke-width="1.5" opacity="0.55"/>
  <text x="90" y="255" font-family="Georgia, serif" font-size="46" fill="#FAF6EF" opacity="0.18">{safe_title}</text>
  <text x="90" y="305" font-family="Arial, sans-serif" font-size="16" letter-spacing="4" fill="{accent}" opacity="0.35">{safe_sub}</text>
</svg>'''


def ensure_sample_assets(products_data: list[dict]) -> None:
    """Generate deterministic local SVG assets for sample products and storefront banners."""
    base_static = Path(settings.BASE_DIR) / 'static' / 'images'
    samples_dir = base_static / 'samples'
    banners_dir = base_static / 'banners'
    samples_dir.mkdir(parents=True, exist_ok=True)
    banners_dir.mkdir(parents=True, exist_ok=True)

    # Banners
    (banners_dir / 'hero-luxury-saree.svg').write_text(
        build_banner_svg('Elegance Woven in Every Thread', 'HERITAGE SILKS & HANDLOOM ATELIER'),
        encoding='utf-8',
    )
    (banners_dir / 'editorial-loom.svg').write_text(
        build_banner_svg('Artisan Looms of India', 'TIMELESS CRAFT & ROYAL ZARI', '#144D3A', '#0B2F23', '#C6A15B'),
        encoding='utf-8',
    )
    (banners_dir / 'category-default.svg').write_text(
        build_banner_svg('Curated Saree Editions', 'SILK · COTTON · HANDLOOM · DESIGNER', '#641C32', '#3B0D1C', '#C6A15B'),
        encoding='utf-8',
    )
    (samples_dir / 'saree-placeholder.svg').write_text(
        build_product_svg('DEFAULT', 'Signature Heritage Saree', 'Pure Silk', 'Deep Maroon', 'Zari Work', 'India', 1),
        encoding='utf-8',
    )

    for prod in products_data:
        sku_slug = prod['sku'].lower()
        for view_idx in (1, 2, 3):
            target = samples_dir / f'{sku_slug}-v{view_idx}.svg'
            svg_content = build_product_svg(
                sku=prod['sku'],
                name=prod['name'],
                fabric=prod['fabric'],
                colour=prod['colour'],
                design=prod['design'],
                region=prod['region'],
                view_type=view_idx,
            )
            target.write_text(svg_content, encoding='utf-8')
