"""PSG image branding and social cards. Style keys persist in site settings."""
from __future__ import annotations

import io
import os
from urllib.parse import urlsplit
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
    'horizon',
    'dispatch',
    'aperture',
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
    'horizon',
    'dispatch',
    'aperture',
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
    from flask import current_app, has_app_context
    from app.utils.image_redactor import fetch_safe_image_bytes

    if not image_url:
        return None
    try:
        url = image_url.strip()
        if url.startswith('//'):
            url = 'https:' + url
        if url.startswith(('/uploads/', '/static/')):
            url = urlsplit(url).path
        app = current_app if has_app_context() else None
        raw, _ = fetch_safe_image_bytes(
            url, upload_folder=app.config.get('UPLOAD_FOLDER') if app else None,
            static_folder=app.static_folder if app else None, timeout=5)
        with Image.open(io.BytesIO(raw)) as image:
            if image.width * image.height > 32_000_000:
                return None
            image.draft('RGB', (1200, 630))
            return ImageOps.exif_transpose(image).convert('RGB')
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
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
    'atlas': ('#0a2136', '#fefbf4', '#79ddce'),
    'horizon': ('#101319', '#ffffff', '#ffdb92'),
    'dispatch': ('#f6f4ed', '#161519', '#ac1630'),
    'aperture': ('#192c70', '#fffdf9', '#ffdb67'),
    'folio': ('#f8eee1', '#25170d', '#992521'),
    'signal': ('#ffda43', '#161616', '#161616'),
    'glass-spotlight': ('#003f38', '#ffffff', '#a6edc9'),
}


def _headline(draw, title, kind, x, width, ink, *, top=150, bottom=506, align_bottom=False):
    # Measure actual ink, including descenders, before committing to a size.
    title = ' '.join(title.split())[:400]
    height = bottom - top
    for size in range(76, 35, -2):
        font = _load_font(kind, size)
        step = round(size * 1.19)
        lines = _wrap_lines(draw, title, font, width, max(1, height // step))
        if not lines:
            return
        if ' '.join(lines) == title and all(font.getlength(v) <= width for v in lines):
            break
    # Balance the final lines without changing the headline or point size.
    for i in range(len(lines)-1, 0, -1):
        prev, sep, word = lines[i-1].rpartition(' ')
        if not sep:
            continue
        trial = word + ' ' + lines[i]
        if font.getlength(trial) <= width and font.getlength(prev) > font.getlength(lines[i]):
            lines[i-1], lines[i] = prev, trial
    y = bottom - len(lines)*step if align_bottom else top + (height-len(lines)*step)//2
    for line in lines:
        while len(line) > 1 and font.getlength(line) > width:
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
    jpeg: bool = False,
) -> bytes:
    """Render a publication-grade 1200x630 OpenGraph card in the selected editorial style."""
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
    if image_url and photo is None:
        # Retry temporary origin failures promptly instead of caching the
        # text-only fallback for a full day on the CDN.
        from flask import after_this_request, has_request_context
        if has_request_context():
            @after_this_request
            def short_cache(response):
                response.headers['Cache-Control'] = 'public, max-age=60, s-maxage=60'
                return response

    paper, ink, accent = PALETTES[chosen]
    img = Image.new('RGB', (OG_W, OG_H), paper)
    x, width = 54, 1092
    # Reserve an uninterrupted photo area on every template. The two panoramic
    # treatments shade the type area only, keeping the rest of the image bright.
    panoramic = photo is not None and chosen in ('bbc-broadcast', 'horizon')
    if panoramic:
        img = _fit_photo_editorial(photo, img.size)
        vertical = chosen == 'horizon'
        mask = Image.new('L', (1, 630) if vertical else (1200, 1))
        mask.putdata([round(242 * (i/629)**.68) if vertical else
                      round(212 * min(1, (1199-i)/590)) for i in range(max(mask.size))])
        img = Image.composite(Image.new('RGB', img.size, '#070910'), img, mask.resize(img.size))
        if not vertical:
            width = 680
    elif photo:
        # x, y, width, height of image, then the text column.
        frames = {
            'folio': (700, 48, 452, 534, 54, 596),
            'atlas': (653, 0, 547, 630, 50, 553),
            'tilted-light': (662, 32, 506, 566, 48, 566),
            'editorial-split': (0, 0, 550, 630, 598, 554),
            'glass-spotlight': (32, 32, 506, 566, 586, 566),
            'dispatch': (0, 0, 586, 630, 628, 530),
            'aperture': (626, 58, 574, 514, 48, 536),
        }
        px, py, pw, ph, x, width = frames.get(chosen, (672, 0, 528, 630, 48, 576))
        fitted = _fit_photo_editorial(photo, (pw, ph))
        if chosen == 'aperture':
            mask = Image.new('L', fitted.size, 255)
            ImageDraw.Draw(mask).polygon([(0,0),(82,0),(0,ph)],fill=0)
            img.paste(fitted,(px,py),mask)
        else:
            img.paste(fitted, (px,py))
        pen = ImageDraw.Draw(img)
        if chosen == 'dispatch':
            pen.rectangle((586,0,1199,14),fill=accent)
        elif chosen == 'atlas':
            pen.rectangle((px-7,0,px-1,629),fill=accent)
        elif chosen == 'folio':
            pen.rectangle((px-7,py-7,px+pw+6,py+ph+6),outline=accent,width=2)
    draw = ImageDraw.Draw(img)
    label = 'BREAKING NEWS' if is_breaking else (category_name or 'News').upper()
    small = _load_font('sans_bold', 24)
    label = (_wrap_lines(draw, label, small, width-190, 1) or ['NEWS'])[0]
    face = 'serif_bold' if chosen in ('editorial-split','tilted-light','bbc-broadcast','folio','atlas','dispatch') else 'sans_extrabold'
    if chosen == 'horizon' and photo:
        draw.rectangle((38,34,236+round(small.getlength(label))+24,110),fill=paper)
        _draw_psg_tiles(draw, 52, 48, 48, 7, ink, paper, suffix=None)
        draw.text((236,72),label,font=small,fill=accent,anchor='lm')
        _headline(draw,title,face,x,width,ink,top=234,bottom=545,align_bottom=True)
    else:
        _draw_psg_tiles(draw, x, 48, 48, 7, ink, paper, suffix=None)
        draw.text((x+185,72),label,font=small,fill=accent,anchor='lm')
        draw.rectangle((x,120,x+width,124),fill=accent)
        _headline(draw,title,face,x,width,ink)
        draw.line((x,529,x+width,529),fill=accent,width=2)
    draw.text((x,567),domain,font=small,fill=ink,anchor='lm')

    buf = io.BytesIO()
    if jpeg:
        # Leave room for thumbnail fetchers with small download budgets.
        for quality in (87, 76, 62, 45, 30):
            buf.seek(0)
            buf.truncate()
            img.convert('RGB').save(buf, format='JPEG', quality=quality, optimize=True)
            if buf.tell() <= 280_000:
                break
    else:
        img.save(buf, format='PNG', optimize=True)
    return buf.getvalue()


def render_site_logo_og_card(
    *,
    site_name: str = 'PSG Global Media',
    jpeg: bool = False,
) -> bytes:
    """Render a minimalist BBC-style monochrome 1200x630 brand card with centered [P][S][G] tiles and site name."""
    img = Image.new('RGB', (OG_W, OG_H), (0, 0, 0))
    draw = ImageDraw.Draw(img)

    tile_size = 124
    tile_gap = 20
    tiles_w = tile_size * 3 + tile_gap * 2  # 412px (~34% width, BBC broadcast proportion)

    cleaned = ' '.join((site_name or 'PSG Global Media').strip().split())
    upper_name = cleaned.upper()
    if upper_name.startswith('PSG '):
        wordmark = upper_name[4:].strip()
    elif upper_name == 'PSG':
        wordmark = 'GLOBAL MEDIA'
    else:
        wordmark = upper_name or 'GLOBAL MEDIA'

    font_size = 38 if len(wordmark) <= 16 else max(24, int(38 * 16 / len(wordmark)))
    name_font = _load_font('sans_extrabold', font_size)

    # Measure individual glyphs so we can optically align wordmark flush with the [P][S][G] tiles.
    char_widths = []
    for ch in wordmark:
        if ch == ' ':
            char_widths.append(font_size * 0.42)
        else:
            bb = draw.textbbox((0, 0), ch, font=name_font)
            char_widths.append(float(bb[2] - bb[0]))

    raw_text_w = sum(char_widths)
    if len(wordmark) > 1 and raw_text_w < tiles_w:
        tracking = min(14.0, (tiles_w - raw_text_w) / (len(wordmark) - 1))
    else:
        tracking = 2.0

    total_text_w = raw_text_w + tracking * max(0, len(wordmark) - 1)
    # Cap width if a very long custom site_name was configured.
    if total_text_w > OG_W - 160:
        scale = (OG_W - 160) / total_text_w
        font_size = max(18, int(font_size * scale))
        name_font = _load_font('sans_extrabold', font_size)
        char_widths = [
            font_size * 0.42 if ch == ' ' else float(draw.textbbox((0, 0), ch, font=name_font)[2] - draw.textbbox((0, 0), ch, font=name_font)[0])
            for ch in wordmark
        ]
        tracking = 2.0
        total_text_w = sum(char_widths) + tracking * max(0, len(wordmark) - 1)

    ref_bb = draw.textbbox((0, 0), 'M', font=name_font)
    wordmark_h = ref_bb[3] - ref_bb[1]
    v_gap = 34
    block_h = tile_size + v_gap + wordmark_h
    top_y = (OG_H - block_h) // 2
    tiles_x = (OG_W - tiles_w) // 2

    _draw_psg_tiles(
        draw,
        tiles_x,
        top_y,
        tile_size=tile_size,
        gap=tile_gap,
        tile_bg=(255, 255, 255),
        tile_fg=(0, 0, 0),
        suffix=None,
    )

    cursor_x = (OG_W - total_text_w) / 2.0
    text_y = top_y + tile_size + v_gap
    for ch, cw in zip(wordmark, char_widths):
        if ch != ' ':
            bb = draw.textbbox((0, 0), ch, font=name_font)
            draw.text((cursor_x - bb[0], text_y - ref_bb[1]), ch, font=name_font, fill=(255, 255, 255))
        cursor_x += cw + tracking

    buf = io.BytesIO()
    if jpeg:
        # 4:4:4 subsampling=0 keeps crisp white-on-black tile edges razor sharp (~24 KB).
        img.save(buf, format='JPEG', quality=92, subsampling=0, optimize=True)
    else:
        img.save(buf, format='PNG', optimize=True)
    return buf.getvalue()

