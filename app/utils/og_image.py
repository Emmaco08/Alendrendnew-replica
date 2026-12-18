"""
PSG Global Media — Broadcast Image Cover Watermark & 6-Style 1200x630 OpenGraph Generator.

Uses bundled Inter & Noto Serif static TTF fonts in `app/static/fonts/` so Vercel Linux
Serverless renders genuine publication-grade typography every time.

1. `apply_psg_cover_watermark(image_bytes)`:
   Stamps the BBC-exact `[P][S][G] NEWS` bottom-left broadcast cover plate onto photos,
   cleanly masking any upstream bottom-left broadcaster badge (including BBC's bottom-left mark).

2. `render_article_og_card(...)`:
   Generates crisp 1200x630 PNG social-share OpenGraph cards in 6 editorial styles:
     - `tilted-light`     : Ambient photo-color glow -> crisp white, tilted framed photo, domain pill, black pill CTA
     - `cyber-dark`       : Deep obsidian black, electric lime-yellow accent bar & offset-framed photo, bold italic headline
     - `bbc-broadcast`    : Full-bleed broadcast photo, multi-stop dark scrim, crimson kicker, Noto Serif headline
     - `editorial-split`  : Crisp monochrome 50/50 white & edge-to-edge photo split with Noto Serif typography
     - `crimson-breaking` : High-urgency breaking news broadcast card (auto-picked for breaking stories)
     - `glass-spotlight`  : Blurred photographic backdrop, frosted dark editorial panel, framed inset photo
"""

from __future__ import annotations

import io
import os
import urllib.request
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

OG_W = 1200
OG_H = 630
OG_STYLES = (
    'tilted-light',
    'cyber-dark',
    'bbc-broadcast',
    'editorial-split',
    'crimson-breaking',
    'glass-spotlight',
)
_AUTO_ROTATE_STYLES = (
    'tilted-light',
    'cyber-dark',
    'bbc-broadcast',
    'editorial-split',
    'glass-spotlight',
)

_FONTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'static', 'fonts'))

_FONT_MAP = {
    'sans_extrabold': [
        os.path.join(_FONTS_DIR, 'Inter-800-normal.ttf'),
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    ],
    'sans_bold': [
        os.path.join(_FONTS_DIR, 'Inter-700-normal.ttf'),
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    ],
    'sans_semibold': [
        os.path.join(_FONTS_DIR, 'Inter-600-normal.ttf'),
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    ],
    'sans': [
        os.path.join(_FONTS_DIR, 'Inter-400-normal.ttf'),
        '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
    ],
    'sans_extrabold_italic': [
        os.path.join(_FONTS_DIR, 'Inter-800-italic.ttf'),
        os.path.join(_FONTS_DIR, 'Inter-700-italic.ttf'),
        '/usr/share/fonts/truetype/liberation/LiberationSans-BoldItalic.ttf',
    ],
    'sans_bold_italic': [
        os.path.join(_FONTS_DIR, 'Inter-700-italic.ttf'),
        '/usr/share/fonts/truetype/liberation/LiberationSans-BoldItalic.ttf',
    ],
    'serif_bold': [
        os.path.join(_FONTS_DIR, 'NotoSerif-700-normal.ttf'),
        '/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf',
    ],
}


def _load_font(kind: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in _FONT_MAP.get(kind, ()):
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
    tile_size: int = 30,
    gap: int = 5,
    tile_bg: tuple = (255, 255, 255, 255),
    tile_fg: tuple = (0, 0, 0, 255),
    suffix: str | None = 'NEWS',
    suffix_fg: tuple = (255, 255, 255, 255),
) -> int:
    """Draw BBC-exact [P][S][G] tiles + optional NEWS suffix and return total width."""
    font = _load_font('sans_extrabold', max(12, int(tile_size * 0.72)))
    cx = x
    for letter in ('P', 'S', 'G'):
        draw.rectangle([cx, y, cx + tile_size, y + tile_size], fill=tile_bg)
        bb = draw.textbbox((0, 0), letter, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        draw.text(
            (cx + (tile_size - tw) / 2 - bb[0], y + (tile_size - th) / 2 - bb[1]),
            letter,
            font=font,
            fill=tile_fg,
        )
        cx += tile_size + gap

    if suffix:
        s_font = _load_font('sans_extrabold', max(12, int(tile_size * 0.78)))
        sb = draw.textbbox((0, 0), suffix, font=s_font)
        sh = sb[3] - sb[1]
        cx += max(4, int(gap * 1.15))
        draw.text((cx - sb[0], y + (tile_size - sh) / 2 - sb[1]), suffix, font=s_font, fill=suffix_fg)
        cx += (sb[2] - sb[0])

    return cx - x


def _stamp_psg_cover_on_rgba(img_rgba: Image.Image, label: str = 'NEWS', compact: bool = False) -> Image.Image:
    """
    Composite the crisp BBC-exact `[P][S][G] NEWS` bottom-left cover plate onto an RGBA image.
    Geometry is calibrated to cover BBC's bottom-left watermark zone completely with zero peeking edges.
    """
    w, h = img_rgba.size
    scale = 0.032 if not compact else 0.044
    tile_size = max(18, min(46, int(w * scale)))
    gap = max(3, int(tile_size * 0.16))
    pad_x = max(11, int(tile_size * 0.42))
    pad_y = max(8, int(tile_size * 0.30))

    # Calibrated bottom-left coordinates matching BBC's watermark zone with zero peeking edges
    margin_x = 0 if compact else max(12, int(w * 0.015))
    margin_y = max(14, int(h * (0.048 if compact else 0.052)))

    overlay = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)

    s_font = _load_font('sans_extrabold', max(12, int(tile_size * 0.78)))
    sb = odraw.textbbox((0, 0), label, font=s_font)
    content_w = (tile_size * 3) + (gap * 3) + max(4, int(gap * 1.15)) + (sb[2] - sb[0])
    # Wide solid opaque plate guarantees 100% coverage of any upstream bottom-left broadcaster badge
    min_cover_w = int(w * (0.40 if compact else 0.255))
    plate_w = max(content_w + pad_x * 2 + 12, min_cover_w)
    plate_h = max(tile_size + pad_y * 2 + 4, int(h * (0.115 if compact else 0.105)))

    plate_x0 = margin_x
    plate_y1 = h - margin_y
    plate_y0 = max(0, plate_y1 - plate_h)
    plate_x1 = min(w - 4, plate_x0 + plate_w)

    # 100% solid opaque obsidian plate (zero ghosting!) + BBC crimson left accent bar
    odraw.rectangle([plate_x0, plate_y0, plate_x1, plate_y1], fill=(10, 10, 12, 255))
    accent_w = max(4, int(tile_size * 0.16))
    odraw.rectangle([plate_x0, plate_y0, plate_x0 + accent_w, plate_y1], fill=(187, 25, 25, 255))

    # Center tiles inside plate
    ty = plate_y0 + (plate_h - tile_size) // 2
    tx = plate_x0 + accent_w + max(12, int((plate_w - accent_w - content_w) // 2))
    _draw_psg_tiles(
        odraw,
        x=tx,
        y=ty,
        tile_size=tile_size,
        gap=gap,
        tile_bg=(255, 255, 255, 255),
        tile_fg=(0, 0, 0, 255),
        suffix=label,
        suffix_fg=(255, 255, 255, 255),
    )
    return Image.alpha_composite(img_rgba, overlay)


def apply_psg_cover_watermark(image_bytes: bytes, label: str = 'NEWS') -> bytes:
    """
    Stamp the BBC-exact `[P][S][G] NEWS` bottom-left broadcast cover onto image bytes.
    Returns high-quality optimized JPEG bytes.
    """
    img = Image.open(io.BytesIO(image_bytes))
    img = ImageOps.exif_transpose(img).convert('RGBA')
    out = _stamp_psg_cover_on_rgba(img, label=label, compact=False).convert('RGB')
    buf = io.BytesIO()
    out.save(buf, format='JPEG', quality=90, optimize=True)
    return buf.getvalue()


def _fetch_photo(image_url: str | None) -> Image.Image | None:
    if not image_url or not image_url.startswith(('http://', 'https://')):
        return None
    try:
        req = urllib.request.Request(
            image_url,
            headers={'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36'},
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            raw = resp.read(5_000_000)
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
    idx = 0
    while idx < len(words) and len(lines) < max_lines:
        if len(lines) == max_lines - 1:
            rem = ' '.join(words[idx:])
            while rem and draw.textbbox((0, 0), rem, font=font)[2] > max_w:
                if ' ' in rem:
                    rem = rem.rsplit(' ', 1)[0].rstrip('.,;:') + '…'
                else:
                    rem = rem[:-2] + '…'
            lines.append(rem)
            break
        cur = words[idx]
        idx += 1
        while idx < len(words):
            trial = f'{cur} {words[idx]}'
            if draw.textbbox((0, 0), trial, font=font)[2] <= max_w:
                cur = trial
                idx += 1
            else:
                break
        lines.append(cur)
    return lines


def _rounded_mask(w: int, h: int, radius: int) -> Image.Image:
    mask = Image.new('L', (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w, h], radius=radius, fill=255)
    return mask


def _draw_pill(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    font,
    bg: tuple,
    fg: tuple,
    pad_x: int = 24,
    height: int = 44,
    radius: int | None = None,
) -> tuple[int, int]:
    bb = draw.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pw = tw + pad_x * 2
    rad = height // 2 if radius is None else radius
    draw.rounded_rectangle([x, y, x + pw, y + height], radius=rad, fill=bg)
    draw.text((x + pad_x - bb[0], y + (height - th) / 2 - bb[1]), text, font=font, fill=fg)
    return pw, height


# -------------------------------------------------------------------------
# STYLE 1: TILTED LIGHT EDITORIAL (Matches Screenshot 1 — Ambient Glow + Tilted Photo + Pill CTA)
# -------------------------------------------------------------------------
def _render_tilted_light(title: str, category: str, domain: str, photo: Image.Image | None) -> Image.Image:
    canvas = Image.new('RGB', (OG_W, OG_H), (248, 248, 250))

    if photo is not None:
        # Soft luminous ambient glow extracted from photo fading cleanly to pure white on right
        bg = ImageOps.fit(photo, (OG_W, OG_H)).filter(ImageFilter.GaussianBlur(radius=60))
        white = Image.new('RGB', (OG_W, OG_H), (255, 255, 255))
        grad = Image.new('L', (OG_W, OG_H))
        gdraw = ImageDraw.Draw(grad)
        for x in range(OG_W):
            t = min(1.0, max(0.0, x / (OG_W * 0.56)))
            # Smooth ease-out curve from ~62% white on far left to 100% white by center-right
            alpha = int(158 + 97 * (1.0 - (1.0 - t) ** 2))
            gdraw.line([(x, 0), (x, OG_H)], fill=alpha)
        canvas = Image.composite(white, bg, grad)

    canvas_rgba = canvas.convert('RGBA')

    # Tilted rounded framed photo on left (cleanly covered with [P][S][G] NEWS)
    card_w, card_h = 418, 452
    if photo is not None:
        framed = ImageOps.fit(photo, (card_w, card_h)).convert('RGBA')
    else:
        framed = Image.new('RGBA', (card_w, card_h), (18, 20, 24, 255))
    framed = _stamp_psg_cover_on_rgba(framed, label='NEWS', compact=True)

    border = 7
    holder = Image.new('RGBA', (card_w + border * 2, card_h + border * 2), (255, 255, 255, 0))
    ImageDraw.Draw(holder).rounded_rectangle(
        [0, 0, card_w + border * 2, card_h + border * 2],
        radius=26,
        fill=(255, 255, 255, 255),
    )
    holder.paste(framed, (border, border), _rounded_mask(card_w, card_h, 20))

    rotated = holder.rotate(7, resample=Image.Resampling.BICUBIC, expand=True)
    # Soft natural shadow behind tilted photo
    sh = Image.new('RGBA', rotated.size, (0, 0, 0, 0))
    sh.paste((15, 18, 24, 52), (0, 0), rotated.split()[3])
    sh = sh.filter(ImageFilter.GaussianBlur(radius=18))

    px = 42
    py = (OG_H - rotated.height) // 2
    canvas_rgba.alpha_composite(sh, (px + 10, py + 16))
    canvas_rgba.alpha_composite(rotated, (px, py))

    draw = ImageDraw.Draw(canvas_rgba)
    rx = 548
    max_tw = OG_W - rx - 58

    # Subtle domain pill + category kicker
    pill_font = _load_font('sans_semibold', 20)
    pw, _ = _draw_pill(draw, rx, 126, domain, pill_font, bg=(233, 235, 239, 255), fg=(48, 50, 56, 255), pad_x=20, height=38)
    cat_font = _load_font('sans_extrabold', 16)
    draw.text((rx + pw + 14, 136), (category or 'NEWS').upper(), font=cat_font, fill=(187, 25, 25, 255))

    # Crisp Inter ExtraBold headline
    h_font = _load_font('sans_extrabold', 46)
    lines = _wrap_lines(draw, title, h_font, max_tw, max_lines=4)
    ty = 190
    for line in lines:
        draw.text((rx, ty), line, font=h_font, fill=(8, 9, 12, 255))
        ty += 56

    # Black pill CTA with soft shadow (just like Screenshot 1)
    cta_y = min(OG_H - 122, ty + 28)
    cta_font = _load_font('sans_bold', 22)
    cta_text = 'Read Full Story'
    cbb = draw.textbbox((0, 0), cta_text, font=cta_font)
    cta_w = (cbb[2] - cbb[0]) + 56
    cta_h = 56

    btn_sh = Image.new('RGBA', (OG_W, OG_H), (0, 0, 0, 0))
    ImageDraw.Draw(btn_sh).rounded_rectangle(
        [rx, cta_y + 8, rx + cta_w, cta_y + cta_h + 8],
        radius=28,
        fill=(0, 0, 0, 54),
    )
    btn_sh = btn_sh.filter(ImageFilter.GaussianBlur(radius=10))
    canvas_rgba = Image.alpha_composite(canvas_rgba, btn_sh)
    draw = ImageDraw.Draw(canvas_rgba)
    _draw_pill(draw, rx, cta_y, cta_text, cta_font, bg=(0, 0, 0, 255), fg=(255, 255, 255, 255), pad_x=28, height=cta_h)

    return canvas_rgba.convert('RGB')


# -------------------------------------------------------------------------
# STYLE 2: CYBER BROADCAST DARK (Matches Screenshot 2 — Obsidian + Vivid Lime Accent + Offset Frame)
# -------------------------------------------------------------------------
def _render_cyber_dark(title: str, excerpt: str, category: str, domain: str, photo: Image.Image | None) -> Image.Image:
    canvas = Image.new('RGBA', (OG_W, OG_H), (5, 6, 8, 255))
    draw = ImageDraw.Draw(canvas)

    accent = (206, 255, 0, 255)  # Electric broadcast lime-yellow from Screenshot 2
    # Left full-height electric edge bar
    draw.rectangle([0, 0, 12, OG_H], fill=accent)

    # Top-left white square icon box with [P][S][G] + bold italic brand wordmark
    draw.rectangle([58, 46, 122, 110], fill=(255, 255, 255, 255))
    _draw_psg_tiles(
        draw,
        x=64,
        y=69,
        tile_size=15,
        gap=3,
        tile_bg=(0, 0, 0, 255),
        tile_fg=(255, 255, 255, 255),
        suffix=None,
    )
    brand_font = _load_font('sans_extrabold_italic', 28)
    draw.text((140, 62), 'PSG Global Media', font=brand_font, fill=(255, 255, 255, 255))

    # High-impact bold italic headline
    h_font = _load_font('sans_extrabold_italic', 46)
    lines = _wrap_lines(draw, title, h_font, max_w=590, max_lines=4)
    ty = 142
    for line in lines:
        draw.text((58, ty), line, font=h_font, fill=(255, 255, 255, 255))
        ty += 56

    # Hairline rule + summary excerpt
    rule_y = min(392, ty + 16)
    draw.line([(58, rule_y), (626, rule_y)], fill=(45, 49, 56, 255), width=1)
    ex_font = _load_font('sans', 19)
    ex_lines = _wrap_lines(draw, excerpt or f'Independent reporting & verified updates on {domain}.', ex_font, max_w=568, max_lines=3)
    ey = rule_y + 18
    for el in ex_lines:
        draw.text((58, ey), el, font=ex_font, fill=(176, 181, 190, 255))
        ey += 27

    # Sharp bottom hairline + vivid accent button
    draw.line([(58, OG_H - 122), (626, OG_H - 122)], fill=(38, 42, 48, 255), width=1)
    cta_y = OG_H - 98
    draw.rectangle([58, cta_y, 286, cta_y + 54], fill=accent)
    cta_font = _load_font('sans_extrabold', 19)
    cbb = draw.textbbox((0, 0), 'READ FULL STORY', font=cta_font)
    draw.text((58 + (228 - (cbb[2] - cbb[0])) / 2 - cbb[0], cta_y + (54 - (cbb[3] - cbb[1])) / 2 - cbb[1]), 'READ FULL STORY', font=cta_font, fill=(0, 0, 0, 255))

    # Right column: live indicator + offset lime-framed square photo + overlapping category tag
    k_font = _load_font('sans_extrabold_italic', 17)
    draw.ellipse([718, 42, 732, 56], fill=accent)
    draw.text((742, 39), f'LIVE DISPATCH  ·  {domain.upper()}', font=k_font, fill=accent)

    px, py, pw, ph = 706, 118, 412, 412
    # Offset vivid accent shadow block behind photo
    draw.rectangle([px + 15, py + 15, px + pw + 15, py + ph + 15], fill=accent)

    if photo is not None:
        framed = ImageOps.fit(photo, (pw, ph)).convert('RGBA')
    else:
        framed = Image.new('RGBA', (pw, ph), (26, 28, 34, 255))
    framed = _stamp_psg_cover_on_rgba(framed, label='NEWS', compact=True)
    canvas.alpha_composite(framed, (px, py))
    draw.rectangle([px, py, px + pw, py + ph], outline=(56, 60, 68, 255), width=2)

    # Overlapping electric-lime top-left tag on photo
    tag_font = _load_font('sans_extrabold', 17)
    tag_text = (category or 'NEWS').upper()[:22]
    tb = draw.textbbox((0, 0), tag_text, font=tag_font)
    tw = (tb[2] - tb[0]) + 34
    draw.rectangle([px + 22, py - 24, px + 22 + tw, py + 18], fill=accent)
    draw.text((px + 39 - tb[0], py - 24 + (42 - (tb[3] - tb[1])) / 2 - tb[1]), tag_text, font=tag_font, fill=(0, 0, 0, 255))

    return canvas.convert('RGB')


# -------------------------------------------------------------------------
# STYLE 3: BBC BROADCAST EDITORIAL (Full-bleed photo + multi-stop scrim + Noto Serif)
# -------------------------------------------------------------------------
def _render_bbc_broadcast(title: str, category: str, domain: str, photo: Image.Image | None) -> Image.Image:
    if photo is not None:
        base = ImageOps.fit(photo, (OG_W, OG_H)).convert('RGBA')
    else:
        base = Image.new('RGBA', (OG_W, OG_H), (16, 18, 22, 255))

    # Top subtle dark vignette + rich bottom scrim for maximum text legibility
    scrim = Image.new('RGBA', (OG_W, OG_H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(scrim)
    for y in range(0, 140):
        t = max(0.0, 1.0 - (y / 140.0))
        sdraw.line([(0, y), (OG_W, y)], fill=(0, 0, 0, int(115 * t)))
    for y in range(int(OG_H * 0.25), OG_H):
        if y >= OG_H - 125:
            alpha = 255
        else:
            t = max(0.0, (y - OG_H * 0.25) / (OG_H * 0.75 - 125))
            alpha = int(min(255, (t ** 1.35) * 255))
        sdraw.line([(0, y), (OG_W, y)], fill=(8, 9, 12, alpha))
    base = Image.alpha_composite(base, scrim)
    draw = ImageDraw.Draw(base)

    # Top BBC red hairline
    draw.rectangle([0, 0, OG_W, 7], fill=(187, 25, 25, 255))

    # Top-left crisp [P][S][G] NEWS masthead plate
    draw.rectangle([48, 40, 286, 94], fill=(0, 0, 0, 224))
    draw.rectangle([48, 40, 54, 94], fill=(187, 25, 25, 255))
    _draw_psg_tiles(draw, x=66, y=51, tile_size=32, gap=5, suffix='NEWS')

    # Crimson category bar
    cat_font = _load_font('sans_extrabold', 19)
    cat_text = (category or 'NEWS').upper()
    cb = draw.textbbox((0, 0), cat_text, font=cat_font)
    draw.rectangle([48, 344, 48 + (cb[2] - cb[0]) + 30, 382], fill=(187, 25, 25, 255))
    draw.text((63 - cb[0], 344 + (38 - (cb[3] - cb[1])) / 2 - cb[1]), cat_text, font=cat_font, fill=(255, 255, 255, 255))

    # Authoritative Noto Serif Bold headline
    h_font = _load_font('serif_bold', 48)
    lines = _wrap_lines(draw, title, h_font, max_w=OG_W - 104, max_lines=3)
    ty = 398
    for line in lines:
        draw.text((48, ty), line, font=h_font, fill=(255, 255, 255, 255))
        ty += 58

    d_font = _load_font('sans_semibold', 18)
    draw.text((48, OG_H - 44), f'{domain}   |   Independent Nigerian & Global Journalism', font=d_font, fill=(210, 214, 220, 255))

    return base.convert('RGB')


# -------------------------------------------------------------------------
# STYLE 4: EDITORIAL SPLIT (Pure BBC Monochrome 50/50 White & Photo)
# -------------------------------------------------------------------------
def _render_editorial_split(title: str, excerpt: str, category: str, domain: str, photo: Image.Image | None) -> Image.Image:
    canvas = Image.new('RGBA', (OG_W, OG_H), (255, 255, 255, 255))
    draw = ImageDraw.Draw(canvas)

    # Top black/crimson editorial rule
    draw.rectangle([0, 0, OG_W, 10], fill=(0, 0, 0, 255))
    draw.rectangle([0, 0, 240, 10], fill=(187, 25, 25, 255))

    split_x = 605
    pw = OG_W - split_x
    if photo is not None:
        framed = ImageOps.fit(photo, (pw, OG_H - 10)).convert('RGBA')
    else:
        framed = Image.new('RGBA', (pw, OG_H - 10), (20, 22, 26, 255))
    framed = _stamp_psg_cover_on_rgba(framed, label='NEWS', compact=True)
    canvas.alpha_composite(framed, (split_x, 10))

    # Left monochrome column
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

    k_font = _load_font('sans_extrabold', 17)
    draw.rectangle([48, 106, 72, 110], fill=(187, 25, 25, 255))
    draw.text((82, 98), (category or 'NEWS').upper(), font=k_font, fill=(187, 25, 25, 255))

    h_font = _load_font('serif_bold', 42)
    lines = _wrap_lines(draw, title, h_font, max_w=split_x - 92, max_lines=5)
    ty = 136
    for line in lines:
        draw.text((48, ty), line, font=h_font, fill=(0, 0, 0, 255))
        ty += 52

    ex_font = _load_font('sans', 19)
    ex_lines = _wrap_lines(draw, excerpt or '', ex_font, max_w=split_x - 92, max_lines=2)
    ey = min(474, ty + 14)
    for el in ex_lines:
        draw.text((48, ey), el, font=ex_font, fill=(78, 82, 88, 255))
        ey += 27

    draw.line([(48, OG_H - 70), (split_x - 44, OG_H - 70)], fill=(224, 226, 230, 255), width=2)
    d_font = _load_font('sans_bold', 18)
    draw.text((48, OG_H - 50), f'{domain}  →', font=d_font, fill=(0, 0, 0, 255))

    return canvas.convert('RGB')


# -------------------------------------------------------------------------
# STYLE 5: CRIMSON BREAKING (Urgent BBC Breaking Alert Card)
# -------------------------------------------------------------------------
def _render_crimson_breaking(title: str, excerpt: str, category: str, domain: str, photo: Image.Image | None) -> Image.Image:
    canvas = Image.new('RGBA', (OG_W, OG_H), (14, 14, 17, 255))
    draw = ImageDraw.Draw(canvas)

    # Bold BBC crimson top masthead band
    draw.rectangle([0, 0, OG_W, 108], fill=(187, 25, 25, 255))
    _draw_psg_tiles(draw, x=48, y=35, tile_size=36, gap=6, suffix='NEWS')
    live_font = _load_font('sans_extrabold', 19)
    _draw_pill(draw, OG_W - 280, 32, '●  BREAKING NEWS', live_font, bg=(255, 255, 255, 255), fg=(187, 25, 25, 255), pad_x=20, height=44, radius=4)

    # Left headline column
    cat_font = _load_font('sans_bold', 18)
    draw.text((48, 144), f'{(category or "NEWS").upper()}  ·  DEVELOPING STORY', font=cat_font, fill=(239, 68, 68, 255))

    h_font = _load_font('sans_extrabold', 46)
    lines = _wrap_lines(draw, title, h_font, max_w=610, max_lines=4)
    ty = 182
    for line in lines:
        draw.text((48, ty), line, font=h_font, fill=(255, 255, 255, 255))
        ty += 56

    ex_font = _load_font('sans', 19)
    ex_lines = _wrap_lines(draw, excerpt or '', ex_font, max_w=590, max_lines=2)
    ey = min(465, ty + 18)
    for el in ex_lines:
        draw.text((48, ey), el, font=ex_font, fill=(195, 198, 206, 255))
        ey += 27

    draw.text((48, OG_H - 52), f'{domain}  |  Live Coverage', font=_load_font('sans_bold', 18), fill=(255, 255, 255, 255))

    # Right framed photo
    px, py, pw, ph = 702, 144, 450, 442
    if photo is not None:
        framed = ImageOps.fit(photo, (pw, ph)).convert('RGBA')
    else:
        framed = Image.new('RGBA', (pw, ph), (32, 34, 40, 255))
    framed = _stamp_psg_cover_on_rgba(framed, label='NEWS', compact=True)
    canvas.alpha_composite(framed, (px, py))
    draw.rectangle([px, py, px + pw, py + ph], outline=(255, 255, 255, 230), width=4)

    return canvas.convert('RGB')


# -------------------------------------------------------------------------
# STYLE 6: GLASS SPOTLIGHT (Blurred Editorial Backdrop + Dark Frosted Panel)
# -------------------------------------------------------------------------
def _render_glass_spotlight(title: str, excerpt: str, category: str, domain: str, photo: Image.Image | None) -> Image.Image:
    if photo is not None:
        bg = ImageOps.fit(photo, (OG_W, OG_H)).filter(ImageFilter.GaussianBlur(radius=32)).convert('RGBA')
        tint = Image.new('RGBA', (OG_W, OG_H), (8, 10, 14, 168))
        canvas = Image.alpha_composite(bg, tint)
    else:
        canvas = Image.new('RGBA', (OG_W, OG_H), (16, 18, 22, 255))

    # Centered frosted dark glass container
    panel = Image.new('RGBA', (OG_W, OG_H), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(panel)
    pdraw.rounded_rectangle([40, 40, OG_W - 40, OG_H - 40], radius=20, fill=(12, 14, 18, 218), outline=(255, 255, 255, 45), width=2)
    canvas = Image.alpha_composite(canvas, panel)
    draw = ImageDraw.Draw(canvas)

    # Top-left [P][S][G] NEWS
    _draw_psg_tiles(draw, x=76, y=74, tile_size=28, gap=5, suffix='NEWS')
    _draw_pill(draw, 336, 72, (category or 'NEWS').upper(), _load_font('sans_extrabold', 15), bg=(187, 25, 25, 255), fg=(255, 255, 255, 255), pad_x=16, height=32, radius=4)

    # Left serif headline + excerpt + white pill CTA
    h_font = _load_font('serif_bold', 42)
    lines = _wrap_lines(draw, title, h_font, max_w=560, max_lines=4)
    ty = 140
    for line in lines:
        draw.text((76, ty), line, font=h_font, fill=(255, 255, 255, 255))
        ty += 52

    ex_font = _load_font('sans', 19)
    ex_lines = _wrap_lines(draw, excerpt or '', ex_font, max_w=550, max_lines=2)
    ey = min(408, ty + 16)
    for el in ex_lines:
        draw.text((76, ey), el, font=ex_font, fill=(195, 200, 208, 255))
        ey += 27

    _draw_pill(draw, 76, OG_H - 122, f'Read on {domain}  →', _load_font('sans_bold', 19), bg=(255, 255, 255, 255), fg=(0, 0, 0, 255), pad_x=24, height=48)

    # Right sharp inset photo
    px, py, pw, ph = 674, 74, 450, 482
    if photo is not None:
        framed = ImageOps.fit(photo, (pw, ph)).convert('RGBA')
    else:
        framed = Image.new('RGBA', (pw, ph), (28, 30, 36, 255))
    framed = _stamp_psg_cover_on_rgba(framed, label='NEWS', compact=True)
    canvas.paste(framed, (px, py), _rounded_mask(pw, ph, 14))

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
    is_breaking: bool = False,
) -> bytes:
    """Render a publication-grade 1200x630 PNG OpenGraph card in one of 6 editorial styles."""
    chosen = (style or 'auto').strip().lower()
    # Backwards-compatible aliases from previous version
    aliases = {
        'broadcast-dark': 'cyber-dark',
        'bbc-editorial': 'bbc-broadcast',
        'magazine-split': 'editorial-split',
    }
    chosen = aliases.get(chosen, chosen)

    if chosen not in OG_STYLES:
        if is_breaking:
            chosen = 'crimson-breaking'
        else:
            chosen = _AUTO_ROTATE_STYLES[abs(int(article_id or 1)) % len(_AUTO_ROTATE_STYLES)]

    photo = _fetch_photo(image_url)

    if chosen == 'tilted-light':
        img = _render_tilted_light(title, category_name, domain, photo)
    elif chosen == 'cyber-dark':
        img = _render_cyber_dark(title, excerpt, category_name, domain, photo)
    elif chosen == 'editorial-split':
        img = _render_editorial_split(title, excerpt, category_name, domain, photo)
    elif chosen == 'crimson-breaking':
        img = _render_crimson_breaking(title, excerpt, category_name, domain, photo)
    elif chosen == 'glass-spotlight':
        img = _render_glass_spotlight(title, excerpt, category_name, domain, photo)
    else:
        img = _render_bbc_broadcast(title, category_name, domain, photo)

    buf = io.BytesIO()
    img.save(buf, format='PNG', optimize=True)
    return buf.getvalue()
