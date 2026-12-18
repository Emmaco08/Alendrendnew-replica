"""
PSG Global Media — Broadcast Image Cover Watermark & Multi-Style 1200x630 OpenGraph Generator.

1. `apply_psg_cover_watermark(image_bytes)`:
   Stamps the BBC-style `[P][S][G] NEWS` bottom-left broadcast cover onto article photos
   (cleanly covering any upstream bottom-left broadcaster badge when mirroring permitted
   AI newsroom images to Cloudflare R2).

2. `render_article_og_card(...)`:
   Generates crisp 1200x630 PNG social-share OpenGraph cards in 4 editorial styles:
     - `tilted-light`   : Soft ambient light gradient, tilted framed photo, domain pill, black CTA
     - `broadcast-dark` : High-contrast obsidian black, vivid accent stripe, right offset-framed photo
     - `bbc-editorial`  : Full-bleed broadcast photo with dark bottom scrim & red newsroom kicker
     - `magazine-split` : Crisp monochrome white/photo split with bold serif headline
"""

from __future__ import annotations

import io
import os
import textwrap
import urllib.request
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

OG_W = 1200
OG_H = 630
OG_STYLES = ('tilted-light', 'broadcast-dark', 'bbc-editorial', 'magazine-split')

_FONT_CANDIDATES = {
    'sans_bold': [
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
        '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
        '/usr/share/fonts/TTF/DejaVuSans-Bold.ttf',
    ],
    'sans': [
        '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
        '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf',
        '/usr/share/fonts/TTF/DejaVuSans.ttf',
    ],
    'serif_bold': [
        '/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf',
        '/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf',
        '/usr/share/fonts/TTF/DejaVuSerif-Bold.ttf',
    ],
}


def _load_font(kind: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in _FONT_CANDIDATES.get(kind, ()):
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _draw_psg_tiles(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    tile_size: int = 28,
    gap: int = 5,
    tile_bg: tuple = (255, 255, 255, 255),
    tile_fg: tuple = (0, 0, 0, 255),
    suffix: str | None = 'NEWS',
    suffix_fg: tuple = (255, 255, 255, 255),
) -> int:
    """Draw [P][S][G] + optional NEWS suffix and return total width."""
    font = _load_font('sans_bold', max(12, int(tile_size * 0.66)))
    cx = x
    for letter in ('P', 'S', 'G'):
        draw.rectangle([cx, y, cx + tile_size, y + tile_size], fill=tile_bg)
        bbox = draw.textbbox((0, 0), letter, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw.text(
            (cx + (tile_size - tw) / 2, y + (tile_size - th) / 2 - bbox[1]),
            letter,
            font=font,
            fill=tile_fg,
        )
        cx += tile_size + gap

    if suffix:
        s_font = _load_font('sans_bold', max(12, int(tile_size * 0.72)))
        sb = draw.textbbox((0, 0), suffix, font=s_font)
        sh = sb[3] - sb[1]
        cx += max(3, gap)
        draw.text((cx, y + (tile_size - sh) / 2 - sb[1]), suffix, font=s_font, fill=suffix_fg)
        cx += (sb[2] - sb[0])

    return cx - x


def apply_psg_cover_watermark(image_bytes: bytes, label: str = 'NEWS') -> bytes:
    """
    Stamp a crisp BBC-style `[P][S][G] NEWS` broadcast cover onto the bottom-left corner
    of an image, cleanly masking any upstream bottom-left broadcaster badge.
    Returns optimized JPEG bytes.
    """
    img = Image.open(io.BytesIO(image_bytes))
    img = ImageOps.exif_transpose(img).convert('RGBA')
    w, h = img.size

    # Scale tile size proportionally to image width
    tile_size = max(18, min(42, int(w * 0.032)))
    gap = max(3, int(tile_size * 0.16))
    pad_x = max(12, int(tile_size * 0.45))
    pad_y = max(8, int(tile_size * 0.32))
    margin_x = max(14, int(w * 0.022))
    margin_y = max(14, int(h * 0.035))

    # Measure badge dimensions
    overlay = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)

    s_font = _load_font('sans_bold', max(12, int(tile_size * 0.72)))
    sb = odraw.textbbox((0, 0), label, font=s_font)
    badge_w = (tile_size * 3) + (gap * 3) + (sb[2] - sb[0]) + (pad_x * 2) + 6
    badge_h = tile_size + (pad_y * 2)

    # Solid-backed dark broadcast plate cleanly covers any upstream bottom-left logo
    plate_x0 = max(0, margin_x - 6)
    plate_y0 = max(0, h - margin_y - badge_h)
    plate_x1 = min(w, plate_x0 + badge_w + 10)
    plate_y1 = min(h, h - margin_y + 4)

    odraw.rectangle([plate_x0, plate_y0, plate_x1, plate_y1], fill=(10, 10, 12, 232))
    # Crisp 3px red editorial accent on left edge of the cover plate
    odraw.rectangle([plate_x0, plate_y0, plate_x0 + 4, plate_y1], fill=(187, 25, 25, 255))

    _draw_psg_tiles(
        odraw,
        x=plate_x0 + pad_x + 4,
        y=plate_y0 + pad_y,
        tile_size=tile_size,
        gap=gap,
        tile_bg=(255, 255, 255, 255),
        tile_fg=(0, 0, 0, 255),
        suffix=label,
        suffix_fg=(255, 255, 255, 255),
    )

    out = Image.alpha_composite(img, overlay).convert('RGB')
    buf = io.BytesIO()
    out.save(buf, format='JPEG', quality=88, optimize=True)
    return buf.getvalue()


def _fetch_photo(image_url: str | None) -> Image.Image | None:
    if not image_url or not image_url.startswith(('http://', 'https://')):
        return None
    try:
        req = urllib.request.Request(
            image_url,
            headers={'User-Agent': 'Mozilla/5.0 (compatible; PSGGlobalMediaBot/1.0)'},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = resp.read(4_500_000)
        if not raw or len(raw) < 400:
            return None
        return ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert('RGB')
    except Exception:
        return None


def _wrap_lines(draw: ImageDraw.ImageDraw, text: str, font, max_w: int, max_lines: int) -> list[str]:
    words = (text or '').strip().split()
    if not words:
        return []
    lines: list[str] = []
    cur = ''
    for word in words:
        trial = f'{cur} {word}'.strip()
        bw = draw.textbbox((0, 0), trial, font=font)[2]
        if bw <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
            if len(lines) == max_lines - 1:
                break
    if cur:
        # Append remaining words if we broke early, truncating cleanly with ellipsis
        used = sum(len(l.split()) for l in lines)
        rem = ' '.join(words[used:])
        while rem and draw.textbbox((0, 0), rem, font=font)[2] > max_w:
            if ' ' in rem:
                rem = rem.rsplit(' ', 1)[0].rstrip('.,;:') + '…'
            else:
                rem = rem[:-2] + '…'
        lines.append(rem)
    return lines[:max_lines]


def _make_rounded_mask(w: int, h: int, radius: int) -> Image.Image:
    mask = Image.new('L', (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w, h], radius=radius, fill=255)
    return mask


def _render_tilted_light(title: str, category: str, domain: str, photo: Image.Image | None) -> Image.Image:
    """Style 1: Soft ambient light gradient + tilted framed photo + domain pill + black CTA."""
    canvas = Image.new('RGB', (OG_W, OG_H), (247, 247, 249))

    if photo is not None:
        # Soft blurred ambient color bleed on the left half
        bg = ImageOps.fit(photo, (OG_W, OG_H)).filter(ImageFilter.GaussianBlur(radius=42))
        white = Image.new('RGB', (OG_W, OG_H), (252, 252, 253))
        # Horizontal fade mask: visible soft color on left, pure crisp white on right
        grad = Image.new('L', (OG_W, OG_H))
        gdraw = ImageDraw.Draw(grad)
        for x in range(OG_W):
            t = min(1.0, max(0.0, (x / (OG_W * 0.62))))
            alpha = int(175 + 80 * t)
            gdraw.line([(x, 0), (x, OG_H)], fill=alpha)
        canvas = Image.composite(white, bg, grad)

    canvas_rgba = canvas.convert('RGBA')

    # Left tilted framed photo
    card_w, card_h = 415, 455
    if photo is not None:
        framed = ImageOps.fit(photo, (card_w, card_h)).convert('RGBA')
    else:
        framed = Image.new('RGBA', (card_w, card_h), (20, 22, 26, 255))

    # Stamp [P][S][G] NEWS on bottom-left of framed photo
    fdraw = ImageDraw.Draw(framed)
    fdraw.rectangle([16, card_h - 54, 194, card_h - 16], fill=(10, 10, 12, 232))
    fdraw.rectangle([16, card_h - 54, 20, card_h - 16], fill=(187, 25, 25, 255))
    _draw_psg_tiles(fdraw, x=28, y=card_h - 46, tile_size=22, gap=4, suffix='NEWS')

    # White border + rounded mask
    border = 8
    holder = Image.new('RGBA', (card_w + border * 2, card_h + border * 2), (255, 255, 255, 0))
    hdraw = ImageDraw.Draw(holder)
    hdraw.rounded_rectangle([0, 0, card_w + border * 2, card_h + border * 2], radius=24, fill=(255, 255, 255, 255))
    mask = _make_rounded_mask(card_w, card_h, 18)
    holder.paste(framed, (border, border), mask)

    rotated = holder.rotate(6, resample=Image.Resampling.BICUBIC, expand=True)
    # Soft drop shadow
    shadow = Image.new('RGBA', rotated.size, (0, 0, 0, 0))
    shadow.paste((0, 0, 0, 58), (0, 0), rotated.split()[3])
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=14))

    px, py = 46, (OG_H - rotated.height) // 2
    canvas_rgba.alpha_composite(shadow, (px + 8, py + 12))
    canvas_rgba.alpha_composite(rotated, (px, py))

    draw = ImageDraw.Draw(canvas_rgba)
    rx = 545
    max_tw = OG_W - rx - 60

    # Domain pill badge
    pill_font = _load_font('sans_bold', 21)
    pill_text = f'{domain}  •  {category.upper()}'
    pb = draw.textbbox((0, 0), pill_text, font=pill_font)
    pw = (pb[2] - pb[0]) + 34
    ph = 40
    draw.rounded_rectangle([rx, 130, rx + pw, 130 + ph], radius=20, fill=(232, 234, 238, 255))
    draw.text((rx + 17, 130 + (ph - (pb[3] - pb[1])) / 2 - pb[1]), pill_text, font=pill_font, fill=(38, 40, 44, 255))

    # Bold editorial headline
    h_font = _load_font('sans_bold', 48)
    lines = _wrap_lines(draw, title, h_font, max_tw, max_lines=4)
    ty = 198
    for line in lines:
        draw.text((rx, ty), line, font=h_font, fill=(10, 10, 12, 255))
        ty += 58

    # Crisp black pill CTA
    cta_y = min(OG_H - 115, ty + 28)
    cta_font = _load_font('sans_bold', 24)
    cta_text = 'Read Full Story  →'
    cb = draw.textbbox((0, 0), cta_text, font=cta_font)
    cw = (cb[2] - cb[0]) + 54
    ch = 58
    draw.rounded_rectangle([rx, cta_y, rx + cw, cta_y + ch], radius=29, fill=(0, 0, 0, 255))
    draw.text((rx + 27, cta_y + (ch - (cb[3] - cb[1])) / 2 - cb[1]), cta_text, font=cta_font, fill=(255, 255, 255, 255))

    return canvas_rgba.convert('RGB')


def _render_broadcast_dark(title: str, excerpt: str, category: str, domain: str, photo: Image.Image | None) -> Image.Image:
    """Style 2: High-contrast obsidian black card with vivid accent bar & offset-framed right photo."""
    canvas = Image.new('RGBA', (OG_W, OG_H), (6, 7, 9, 255))
    draw = ImageDraw.Draw(canvas)

    accent = (200, 255, 0, 255)  # Electric broadcast lime-yellow from reference Screenshot 2
    # Left vertical accent bar
    draw.rectangle([0, 0, 12, OG_H], fill=accent)

    # Top-left [P][S][G] + PSG Global Media lockup
    _draw_psg_tiles(draw, x=56, y=46, tile_size=34, gap=6, suffix=None)
    brand_font = _load_font('sans_bold', 27)
    draw.text((190, 50), 'PSG Global Media', font=brand_font, fill=(255, 255, 255, 255))

    # Headline
    h_font = _load_font('sans_bold', 46)
    lines = _wrap_lines(draw, title, h_font, max_w=600, max_lines=4)
    ty = 132
    for line in lines:
        draw.text((56, ty), line, font=h_font, fill=(255, 255, 255, 255))
        ty += 56

    # Subtle rule + excerpt
    rule_y = min(392, ty + 18)
    draw.line([(56, rule_y), (636, rule_y)], fill=(48, 52, 58, 255), width=1)
    ex_font = _load_font('sans', 20)
    ex_lines = _wrap_lines(draw, excerpt or f'Authoritative coverage on {domain}', ex_font, max_w=580, max_lines=3)
    ey = rule_y + 18
    for el in ex_lines:
        draw.text((56, ey), el, font=ex_font, fill=(182, 187, 196, 255))
        ey += 28

    # Vivid accent CTA button
    cta_y = OG_H - 104
    draw.rectangle([56, cta_y, 294, cta_y + 56], fill=accent)
    cta_font = _load_font('sans_bold', 20)
    draw.text((82, cta_y + 16), 'READ FULL STORY', font=cta_font, fill=(0, 0, 0, 255))

    # Right side: status kicker + offset-framed photo
    k_font = _load_font('sans_bold', 17)
    draw.ellipse([716, 44, 730, 58], fill=accent)
    draw.text((740, 41), f'LIVE DESK  •  {domain.upper()}', font=k_font, fill=accent)

    px, py, pw, ph = 706, 118, 418, 418
    # Offset accent shadow frame
    draw.rectangle([px + 14, py + 14, px + pw + 14, py + ph + 14], fill=accent)

    if photo is not None:
        framed = ImageOps.fit(photo, (pw, ph)).convert('RGBA')
    else:
        framed = Image.new('RGBA', (pw, ph), (28, 30, 34, 255))
    # Cover bottom-left of photo with [P][S][G] NEWS
    fdraw = ImageDraw.Draw(framed)
    fdraw.rectangle([14, ph - 48, 178, ph - 14], fill=(10, 10, 12, 232))
    fdraw.rectangle([14, ph - 48, 18, ph - 14], fill=(187, 25, 25, 255))
    _draw_psg_tiles(fdraw, x=24, y=ph - 41, tile_size=20, gap=4, suffix='NEWS')

    canvas.alpha_composite(framed, (px, py))
    draw.rectangle([px, py, px + pw, py + ph], outline=(58, 62, 70, 255), width=2)

    # Top-left overlapping category badge on photo
    cat_text = (category or 'NEWS').upper()[:22]
    cb = draw.textbbox((0, 0), cat_text, font=k_font)
    bw = (cb[2] - cb[0]) + 34
    draw.rectangle([px + 20, py - 22, px + 20 + bw, py + 18], fill=accent)
    draw.text((px + 37, py - 12), cat_text, font=k_font, fill=(0, 0, 0, 255))

    return canvas.convert('RGB')


def _render_bbc_editorial(title: str, category: str, domain: str, photo: Image.Image | None) -> Image.Image:
    """Style 3: Classic BBC full-bleed broadcast photo with dark bottom scrim & red kicker."""
    if photo is not None:
        base = ImageOps.fit(photo, (OG_W, OG_H)).convert('RGBA')
    else:
        base = Image.new('RGBA', (OG_W, OG_H), (16, 18, 22, 255))

    # Rich dark bottom gradient scrim
    scrim = Image.new('RGBA', (OG_W, OG_H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(scrim)
    for y in range(int(OG_H * 0.28), OG_H):
        t = max(0.0, (y - OG_H * 0.28) / (OG_H * 0.72))
        alpha = int(min(242, (t ** 1.45) * 245))
        sdraw.line([(0, y), (OG_W, y)], fill=(0, 0, 0, alpha))
    base = Image.alpha_composite(base, scrim)
    draw = ImageDraw.Draw(base)

    # Top-left [P][S][G] NEWS broadcast plate
    draw.rectangle([48, 42, 290, 92], fill=(0, 0, 0, 220))
    draw.rectangle([48, 42, 54, 92], fill=(187, 25, 25, 255))
    _draw_psg_tiles(draw, x=66, y=52, tile_size=30, gap=5, suffix='NEWS')

    # Category kicker bar
    cat_font = _load_font('sans_bold', 20)
    cat_text = (category or 'NEWS').upper()
    cb = draw.textbbox((0, 0), cat_text, font=cat_font)
    draw.rectangle([48, 355, 48 + (cb[2] - cb[0]) + 28, 391], fill=(187, 25, 25, 255))
    draw.text((62, 362), cat_text, font=cat_font, fill=(255, 255, 255, 255))

    # Bold serif headline
    h_font = _load_font('serif_bold', 48)
    lines = _wrap_lines(draw, title, h_font, max_w=OG_W - 110, max_lines=3)
    ty = 408
    for line in lines:
        draw.text((48, ty), line, font=h_font, fill=(255, 255, 255, 255))
        ty += 58

    # Domain footer
    d_font = _load_font('sans_bold', 18)
    draw.text((48, OG_H - 42), f'{domain}  •  Independent Nigerian & Global Journalism', font=d_font, fill=(205, 210, 216, 255))

    return base.convert('RGB')


def _render_magazine_split(title: str, excerpt: str, category: str, domain: str, photo: Image.Image | None) -> Image.Image:
    """Style 4: Crisp BBC monochrome white/photo 50-50 editorial split."""
    canvas = Image.new('RGBA', (OG_W, OG_H), (255, 255, 255, 255))
    draw = ImageDraw.Draw(canvas)

    # Top monochrome bar
    draw.rectangle([0, 0, OG_W, 10], fill=(0, 0, 0, 255))
    draw.rectangle([0, 0, 220, 10], fill=(187, 25, 25, 255))

    # Right half edge-to-edge photo
    split_x = 610
    pw = OG_W - split_x
    if photo is not None:
        framed = ImageOps.fit(photo, (pw, OG_H - 10)).convert('RGBA')
    else:
        framed = Image.new('RGBA', (pw, OG_H - 10), (22, 24, 28, 255))
    fdraw = ImageDraw.Draw(framed)
    fdraw.rectangle([20, OG_H - 70, 224, OG_H - 26], fill=(10, 10, 12, 232))
    fdraw.rectangle([20, OG_H - 70, 25, OG_H - 26], fill=(187, 25, 25, 255))
    _draw_psg_tiles(fdraw, x=34, y=OG_H - 61, tile_size=26, gap=5, suffix='NEWS')
    canvas.alpha_composite(framed, (split_x, 10))

    # Left column: [P][S][G] + Category + Serif Headline + Excerpt + Domain
    _draw_psg_tiles(
        draw,
        x=48,
        y=46,
        tile_size=30,
        gap=5,
        tile_bg=(0, 0, 0, 255),
        tile_fg=(255, 255, 255, 255),
        suffix='GLOBAL MEDIA',
        suffix_fg=(0, 0, 0, 255),
    )

    k_font = _load_font('sans_bold', 18)
    draw.text((48, 108), (category or 'NEWS').upper(), font=k_font, fill=(187, 25, 25, 255))

    h_font = _load_font('serif_bold', 42)
    lines = _wrap_lines(draw, title, h_font, max_w=split_x - 92, max_lines=5)
    ty = 144
    for line in lines:
        draw.text((48, ty), line, font=h_font, fill=(0, 0, 0, 255))
        ty += 52

    ex_font = _load_font('sans', 19)
    ex_lines = _wrap_lines(draw, excerpt or '', ex_font, max_w=split_x - 92, max_lines=2)
    ey = min(478, ty + 14)
    for el in ex_lines:
        draw.text((48, ey), el, font=ex_font, fill=(84, 86, 88, 255))
        ey += 27

    draw.line([(48, OG_H - 68), (split_x - 44, OG_H - 68)], fill=(224, 226, 230, 255), width=2)
    d_font = _load_font('sans_bold', 18)
    draw.text((48, OG_H - 50), domain, font=d_font, fill=(0, 0, 0, 255))

    return canvas.convert('RGB')


def render_article_og_card(
    *,
    title: str,
    excerpt: str = '',
    category_name: str = 'News',
    image_url: str | None = None,
    domain: str = 'psgglobalmedia.com.ng',
    style: str = 'auto',
    article_id: int = 1,
) -> bytes:
    """Render a 1200x630 PNG OpenGraph card in one of 4 styles."""
    chosen = (style or 'auto').strip().lower()
    if chosen not in OG_STYLES:
        chosen = OG_STYLES[abs(int(article_id or 1)) % len(OG_STYLES)]

    photo = _fetch_photo(image_url)

    if chosen == 'tilted-light':
        img = _render_tilted_light(title, category_name, domain, photo)
    elif chosen == 'broadcast-dark':
        img = _render_broadcast_dark(title, excerpt, category_name, domain, photo)
    elif chosen == 'magazine-split':
        img = _render_magazine_split(title, excerpt, category_name, domain, photo)
    else:
        img = _render_bbc_editorial(title, category_name, domain, photo)

    buf = io.BytesIO()
    img.save(buf, format='PNG', optimize=True)
    return buf.getvalue()
