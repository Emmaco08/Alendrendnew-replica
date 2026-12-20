"""PSG image branding and social cards. Style keys persist in site settings."""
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
    'atlas',
    'folio',
    'signal',
)
_AUTO_ROTATE_STYLES = (
    'tilted-light',
    'cyber-dark',
    'bbc-broadcast',
    'editorial-split',
    'glass-spotlight',
    'atlas',
    'folio',
    'signal',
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
    """Inset black and white signature, sized to the source photograph."""
    width, height = img_rgba.size
    tile = max(16, min(52, width // 28, height // 10))
    pad = tile // 3
    gap = max(2, tile // 8)
    plate = Image.new('RGBA', (width, tile + 2 * pad), 'black')
    used = _draw_psg_tiles(ImageDraw.Draw(plate), pad, pad, tile, gap, suffix=label)
    plate = plate.crop((0, 0, min(width, used + pad * 2), plate.height))
    plate.thumbnail((max(1, width // 3), max(1, height // 6)), Image.Resampling.LANCZOS)
    result = img_rgba.copy()
    inset = min(width, height) // 30
    result.alpha_composite(plate, (inset, height - inset - plate.height))
    return result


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


# Paper, ink, section rule. All artwork is rendered at final share resolution.
PALETTES = {
    'tilted-light': ('#fff4de', '#26201b', '#ba441d'),
    'cyber-dark': ('#0c203e', '#ffffff', '#82ccff'),
    'bbc-broadcast': ('#151515', '#ffffff', '#ffcc59'),
    'editorial-split': ('#ffffff', '#101010', '#333333'),
    'crimson-breaking': ('#a20e22', '#ffffff', '#ffdac9'),
    'atlas': ('#102642', '#fefbf4', '#79ddce'),
    'folio': ('#f8eee1', '#25170d', '#992521'),
    'signal': ('#ffda43', '#161616', '#161616'),
    'glass-spotlight': ('#003f38', '#ffffff', '#a6edc9'),
}


def _headline(draw, title, kind, x, width, ink):
    for size in range(76, 39, -4):
        font = _load_font(kind, size)
        step = round(size * 1.22)
        lines = _wrap_lines(draw, title, font, width, 360 // step)
        if not lines or not lines[-1].endswith('…'):
            break
    y = 328 - len(lines) * step // 2
    for line in lines:
        while len(line) > 1 and draw.textlength(line, font=font) > width:
            line = line[:-2] + '…'
        draw.text((x, y), line, font=font, fill=ink, anchor='lt')
        y += step


def _fit_photo_editorial(photo: Image.Image, target_size: tuple[int, int]) -> Image.Image:
    """
    Fit an editorial photo into `target_size` for 1200x630 OpenGraph cards:
    - If a vertical/portrait photo (ratio < 1.15) is placed in a notably wider frame
      (e.g., 9:16 inside 16:9 or 1200x630), render a broadcast-grade blurred, darkened
      ambient backdrop and center the full uncropped portrait with a crisp hairline frame.
    - Otherwise use face-safe upper-third crop (`centering=(0.5, 0.25)`).
    """
    tw, th = target_size
    rgb = photo.convert('RGB')
    pw, ph = rgb.size
    if pw <= 0 or ph <= 0:
        return Image.new('RGB', (tw, th), '#101114')

    photo_ratio = pw / float(ph)
    target_ratio = tw / float(max(1, th))
    if photo_ratio < 1.15 and (target_ratio / max(0.01, photo_ratio)) >= 1.32:
        bg = ImageOps.fit(rgb, (tw, th), method=Image.Resampling.LANCZOS)
        bg = bg.filter(ImageFilter.GaussianBlur(radius=max(14, min(32, tw // 36))))
        bg = Image.blend(bg, Image.new('RGB', (tw, th), (10, 11, 14)), 0.56)

        fg = ImageOps.contain(rgb, (tw, th), method=Image.Resampling.LANCZOS)
        fx = (tw - fg.width) // 2
        fy = (th - fg.height) // 2

        # Soft studio shadow behind centered vertical photo
        shadow = Image.new('RGBA', (tw, th), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(shadow)
        pad = max(4, min(14, tw // 90))
        sdraw.rectangle((max(0, fx - pad), max(0, fy - pad), min(tw, fx + fg.width + pad), min(th, fy + fg.height + pad)), fill=(0, 0, 0, 160))
        shadow = shadow.filter(ImageFilter.GaussianBlur(radius=max(8, pad)))
        composed = Image.alpha_composite(bg.convert('RGBA'), shadow).convert('RGB')
        composed.paste(fg, (fx, fy))
        cdraw = ImageDraw.Draw(composed)
        cdraw.rectangle((fx, fy, fx + fg.width - 1, fy + fg.height - 1), outline=(230, 232, 236), width=1)
        return composed

    return ImageOps.fit(rgb, (tw, th), method=Image.Resampling.LANCZOS, centering=(0.5, 0.25))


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
    """Render a publication-grade 1200x630 PNG OpenGraph card in the selected editorial style."""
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

    photo = None if chosen == 'atlas' else _fetch_photo(image_url)

    paper, ink, accent = PALETTES[chosen]
    img = Image.new('RGB', (OG_W, OG_H), paper)
    x, width = 54, 1092
    if chosen == 'atlas':
        # Orthographic grid, cropped beyond the right edge.
        draw = ImageDraw.Draw(img)
        for r in (40, 100, 160, 220, 280, 340):
            draw.ellipse((1060-r, 315-280, 1060+r, 315+280), outline=accent, width=3)
        for y in range(-210, 211, 70):
            half = int(340 * (1 - (y / 280) ** 2) ** .5)
            draw.line((1060-half, 315+y, 1060+half, 315+y), fill=accent, width=3)
        for px, py in [(890, 245), (960, 315), (1080, 455)]:
            draw.ellipse((px-10, py-10, px+10, py+10), fill=ink)
        width = 602
    elif chosen == 'folio':
        draw = ImageDraw.Draw(img)
        draw.rectangle((0, 0, 22, OG_H), fill=accent)
        draw.rectangle((1178, 0, 1199, OG_H), fill=accent)
        if photo:
            img.paste(_fit_photo_editorial(photo, (428, 506)), (710, 62))
            width = 610
        else:
            draw.rectangle((773, 0, 1200, 630), fill=accent)
            for row, letter in enumerate('PSG'):
                draw.text((986, 110+row*200), letter, font=_load_font('serif_bold',175), fill=paper, anchor='mm')
            width = 650
    elif chosen == 'signal':
        width = 606
        if photo:
            img.paste(_fit_photo_editorial(photo, (502, 630)), (698, 0))
        else:
            draw = ImageDraw.Draw(img)
            draw.rectangle((698, 0, 1200, 630), fill=ink)
            _draw_psg_tiles(draw, 769, 235, 110, 15, paper, ink, suffix=None)
            draw.text((949, 393), 'GLOBAL MEDIA', font=_load_font('sans_extrabold',44), fill=paper, anchor='mm')
    elif photo and chosen == 'bbc-broadcast':
        img = _fit_photo_editorial(photo, img.size)
        img = Image.blend(img, Image.new('RGB', img.size, 'black'), 0.62)
    elif photo:
        left = chosen in ('editorial-split', 'glass-spotlight')
        inset = 36 if chosen in ('tilted-light', 'glass-spotlight') else 0
        img.paste(_fit_photo_editorial(photo, (500 - inset, OG_H - 2 * inset)),
                  (inset if left else 700, inset))
        x, width = (552 if left else 54), 594
    draw = ImageDraw.Draw(img)
    _draw_psg_tiles(draw, x, 48, 48, 7, ink, paper, suffix=None)
    label = 'BREAKING NEWS' if is_breaking else category_name.upper()
    small = _load_font('sans_bold', 24)
    draw.text((x + 185, 72), _wrap_lines(draw, label, small, width - 190, 1)[0] if label.strip() else 'NEWS',
              font=small, fill=accent, anchor='lm')
    draw.rectangle((x, 120, x + width, 124), fill=accent)
    face = 'serif_bold' if chosen in ('editorial-split', 'tilted-light', 'bbc-broadcast', 'folio', 'atlas') else 'sans_bold'
    _headline(draw, title, face, x, width, ink)
    draw.line((x, 529, x + width, 529), fill=accent, width=2)
    draw.text((x, 567), domain, font=small, fill=ink, anchor='lm')

    buf = io.BytesIO()
    img.save(buf, format='PNG', optimize=True)
    return buf.getvalue()
