"""Compose a readable 3:1 campaign from recognised copy and the source artwork."""
import colorsys
import json
import re
from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

from app.utils.ad_artwork import FONTS

SIZE = (1080, 360)
PANEL = 402
FOOT = 294

_OCR_DIGIT_MAP = str.maketrans({
    'O': '0', 'o': '0', 'Q': '0',
    'I': '1', 'l': '1', '|': '1',
    'S': '5', 'B': '8',
})

_CTA_PATTERN = re.compile(
    r'^(?:apply|join|call|order|register|shop|book|sign\s+up|enrol[l]?|buy|visit|'
    r'contact|learn|get\s+started|get\s+yours|get\s+tickets?|subscribe|discover|'
    r'reserve|claim|start|try|download|whatsapp\s+us|dm\s+to\s+order|chat\s+with\s+us|'
    r'grab\s+yours|limited\s+slots)\b.{0,19}$',
    re.I,
)

_SECTION_HEADING_PATTERN = re.compile(
    r'^(?:key\s+highlights|highlights|benefits|features|what\s+you(?:\'ll|\s+will)?\s+(?:get|learn)|'
    r'our\s+services|services|courses(?:\s+included|\s+offered|\s+available)?|'
    r'programmes?(?:\s+available)?|programs?(?:\s+available)?|packages?(?:\s+available)?|'
    r'next\s+cohort|event\s+details|date\s*(?:&|and)\s*venue|schedule|venue|'
    r'pricing|prices|offers?|why\s+choose\s+us|requirements?|eligibility|who\s+should\s+attend|'
    r'menu|specials|new\s+arrivals|featured|agenda|topics)\b[:\s-]*$',
    re.I,
)

_ADDRESS_PATTERN = re.compile(
    r'\b(?:location|address|venue|floor|street|st\.|avenue|ave\.?|road|rd\.?|expressway|'
    r'building|suite|highway|junction|plaza|mall|estate|crescent|close|plot|layout|'
    r'house|tower|complex|chambers|centre|center|hotel|hall|arena|no\.\s*\d+)\b',
    re.I,
)

_URGENCY_PATTERN = re.compile(
    r'\b(?:limited|deadline|ends|early\s+bird|while\s+stocks|offer\s+valid|promo\s+ends|'
    r'hurry|closing\s+soon|register\s+before|slots?\s+left)\b',
    re.I,
)

_DATE_TIME_PATTERN = re.compile(
    r'\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|'
    r'aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|'
    r'mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?|'
    r'starts?:?|date:?|time:?|\d{1,2}\s*(?:am|pm))\b',
    re.I,
)

_PRICE_PATTERN = re.compile(
    r'(?:₦|NGN|\$|£|€)\s?\d[\d,.]*|\b\d{1,3}\s?%\s*off\b|\bfree\s+(?:entry|delivery|consultation|class|trial)\b',
    re.I,
)

_GENERIC_BRAND_SKIP = re.compile(
    r'^(?:welcome|special\s+offer|promo|promotion|advertisement|flyer|announcement|'
    r'breaking|new|sale|discount|hot\s+deal|limited\s+offer|now\s+open|admission\s+open)$',
    re.I,
)


STORY_DESIGNS = (
    {
        'id': 'editorial_split',
        'name': 'Editorial Luxe',
        'desc': 'Serif display typography, framed gallery card & elevated matte dock',
    },
    {
        'id': 'mirror_stage',
        'name': 'Mirror Asymmetric',
        'desc': 'Right-framed artwork, oversized scene numerals & kinetic slide reveal',
    },
    {
        'id': 'cinematic_spotlight',
        'name': 'Cinematic Spotlight',
        'desc': 'Atmospheric blurred stage, floating framed card & cross-dissolve',
    },
    {
        'id': 'swiss_magazine',
        'name': 'Swiss Grid Magazine',
        'desc': 'Architectural hairline grid with numbered 01–03 editorial rows',
    },
    {
        'id': 'angled_editorial',
        'name': 'Diagonal Kinetic',
        'desc': 'Precision diagonal artwork split, angled CTA dock & curtain glide',
    },
    {
        'id': 'bento_cards',
        'name': 'Modern Studio Bento',
        'desc': 'Rounded showcase tile & structured Bento highlight cards',
    },
)

DESIGN_IDS = tuple(d['id'] for d in STORY_DESIGNS)

# Hand-crafted agency-grade editorial colorways — strictly zero AI-slop hues
# (no neon indigo/purple, electric cyan, acid lime, highlighter yellow, or garish gradients).
STUDIO_PALETTES = (
    {'id': 'obsidian_champagne', 'name': 'Obsidian & Champagne', 'palette': ['#111317', '#e4c27a', '#8c96a6']},
    {'id': 'botanical_linen', 'name': 'Forest & Warm Linen', 'palette': ['#0e1d17', '#e8d7b7', '#7fa894']},
    {'id': 'midnight_amber', 'name': 'Midnight & Amber', 'palette': ['#0f1826', '#e8b35a', '#7c9cb8']},
    {'id': 'editorial_ivory', 'name': 'Archival Ivory', 'palette': ['#f5f2eb', '#161616', '#b83227']},
    {'id': 'espresso_cream', 'name': 'Espresso & Cream', 'palette': ['#1b1411', '#ebd4b0', '#c4865c']},
    {'id': 'alabaster_pine', 'name': 'Alabaster & Pine', 'palette': ['#f6f3ec', '#19372b', '#b57b3c']},
    {'id': 'graphite_terracotta', 'name': 'Graphite & Terracotta', 'palette': ['#161b21', '#e89678', '#8aa3b8']},
    {'id': 'bordeaux_gold', 'name': 'Bordeaux & Gold', 'palette': ['#211015', '#ebd09a', '#b87d88']},
    {'id': 'swiss_paper', 'name': 'Swiss Paper', 'palette': ['#f2f2ef', '#121212', '#234b6e']},
    {'id': 'carbon_sage', 'name': 'Carbon & Sage', 'palette': ['#131917', '#b7d6c2', '#d6b984']},
)


def _hex_to_rgb(value):
    s = value.lstrip('#')
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_to_hex(rgb):
    return '#%02x%02x%02x' % tuple(max(0, min(255, int(round(v)))) for v in rgb)


def _mix(c1, c2, ratio):
    t = max(0.0, min(1.0, float(ratio)))
    return tuple(int(round(a * (1.0 - t) + b * t)) for a, b in zip(c1, c2))


def _perceived_light(c):
    return (299 * c[0] + 587 * c[1] + 114 * c[2]) / 1000.0


def _rel_luminance(rgb):
    def chan(v):
        s = v / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4
    r, g, b = (chan(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast_ratio(c1, c2):
    l1, l2 = _rel_luminance(c1), _rel_luminance(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def is_ai_slop_color(color):
    """Detect cheap AI-slop / neon / fluorescent colors that degrade editorial ad craft."""
    rgb = _hex_to_rgb(color) if isinstance(color, str) else tuple(color)
    h, s, v = colorsys.rgb_to_hsv(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    # 1. Generic AI neon indigo / electric violet / purple slop (#6366f1, #4f46e5, #8b5cf6, #7c3aed, etc.)
    if 0.64 <= h <= 0.87 and s >= 0.34 and v >= 0.36:
        return True
    # 2. Electric cyan / neon aqua / laser teal (#00ffff, #06b6d4, #22d3ee)
    if 0.46 <= h <= 0.57 and s >= 0.44 and v >= 0.40:
        return True
    # 3. Acid lime / fluorescent green / highlighter chartreuse (#045f00, #edf26d, #39ff14, #84cc16)
    if 0.16 <= h <= 0.43 and ((s >= 0.48 and v >= 0.48) or (s >= 0.64 and v >= 0.26)):
        return True
    # 4. Hot neon magenta / fuchsia (#ff00ff, #ec4899)
    if 0.87 < h <= 0.96 and s >= 0.50 and v >= 0.44:
        return True
    # 5. Blinding oversaturated pure primaries (neon red/yellow/blue)
    if s >= 0.86 and v >= 0.82:
        return True
    return False


def _adjust_lightness(rgb, target_v=None, min_contrast_against=None, min_ratio=5.5, lighten=True, max_sat=None):
    h, s, v = colorsys.rgb_to_hsv(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    if max_sat is not None:
        s = min(s, max_sat)
    if target_v is not None:
        v = max(0.0, min(1.0, target_v))
    out = tuple(int(round(x * 255)) for x in colorsys.hsv_to_rgb(h, s, v))
    if min_contrast_against is None:
        return out
    for _ in range(30):
        if _contrast_ratio(out, min_contrast_against) >= min_ratio:
            return out
        if lighten:
            v = min(0.98, v + 0.04)
            if v >= 0.94:
                s = max(0.06, s - 0.06)
        else:
            v = max(0.04, v - 0.035)
            s = min(s, 0.34)
        out = tuple(int(round(x * 255)) for x in colorsys.hsv_to_rgb(h, s, v))
    return out


def _editorial_family_palette(hue_val, sat_val=0.4):
    """Map a flyer's dominant brand hue into a refined, zero-slop luxury editorial colorway."""
    if sat_val < 0.12:
        # Monochrome / neutral brand -> Editorial Obsidian + Warm Ivory + Terracotta Crimson
        return ((18, 20, 24), (237, 232, 220), (212, 116, 94))
    if hue_val < 0.055 or hue_val >= 0.94:
        # Crimson / Red / Burgundy brand -> Deep Bordeaux-Charcoal + Champagne Gold + Dusty Rose
        return ((31, 16, 20), (235, 207, 152), (206, 134, 138))
    if hue_val < 0.145:
        # Amber / Gold / Orange / Earth -> Deep Espresso + Warm Cream Gold + Burnished Terracotta
        return ((27, 20, 17), (236, 210, 166), (208, 138, 96))
    if hue_val < 0.45:
        # Green / Emerald / Lime / Olive -> Deep Forest Pine + Warm Champagne Linen + Botanical Sage
        return ((14, 30, 23), (233, 214, 176), (132, 178, 154))
    if hue_val < 0.67:
        # Teal / Maritime Blue / Navy -> Midnight Slate + Burnished Amber Gold + Coastal Steel
        return ((15, 24, 38), (232, 180, 92), (130, 164, 194))
    # Purple / Violet / Magenta -> Anti-slop rescue to Obsidian Charcoal + Champagne Gold + Warm Pewter
    return ((20, 20, 25), (228, 194, 122), (156, 162, 178))


def sanitize_anti_slop_palette(palette, fallback_image=None, allow_light=True):
    """Clean any AI-proposed or extracted 3-color palette to eliminate AI-slop & guarantee WCAG contrast."""
    if (
        not isinstance(palette, (list, tuple))
        or len(palette) != 3
        or not all(isinstance(c, str) and re.fullmatch(r'#[a-fA-F0-9]{6}', c.strip()) for c in palette)
    ):
        return _palette(fallback_image) if fallback_image is not None else list(STUDIO_PALETTES[0]['palette'])

    panel_rgb, accent_rgb, detail_rgb = [_hex_to_rgb(c.strip()) for c in palette]
    is_light = allow_light and _perceived_light(panel_rgb) >= 168

    if is_light:
        # Refine light surfaces into warm archival paper / stone (never tinted neon pastel)
        ph, ps, pv = colorsys.rgb_to_hsv(*(x / 255.0 for x in panel_rgb))
        if is_ai_slop_color(panel_rgb) or ps > 0.12 or pv < 0.90:
            panel_rgb = (245, 242, 235)
        else:
            panel_rgb = tuple(int(round(x * 255)) for x in colorsys.hsv_to_rgb(ph, min(ps, 0.08), max(0.93, min(0.97, pv))))
        # Accent on light ground must be deep refined ink (charcoal, forest, midnight, espresso)
        if is_ai_slop_color(accent_rgb) or _contrast_ratio(accent_rgb, panel_rgb) < 6.5:
            ah, asat, aval = colorsys.rgb_to_hsv(*(x / 255.0 for x in accent_rgb))
            if is_ai_slop_color(accent_rgb):
                accent_rgb = (22, 24, 28)
            else:
                accent_rgb = _adjust_lightness(accent_rgb, target_v=min(0.22, aval), min_contrast_against=panel_rgb, min_ratio=7.5, lighten=False, max_sat=0.38)
        else:
            accent_rgb = _adjust_lightness(accent_rgb, max_sat=0.40)
        # Detail on light ground: restrained editorial crimson / bronze / steel / forest
        if is_ai_slop_color(detail_rgb) or _contrast_ratio(detail_rgb, panel_rgb) < 3.6:
            detail_rgb = (184, 50, 39) if _perceived_light(accent_rgb) < 40 else (178, 122, 62)
        else:
            detail_rgb = _adjust_lightness(detail_rgb, min_contrast_against=panel_rgb, min_ratio=4.0, lighten=False, max_sat=0.58)
        return [_rgb_to_hex(c) for c in (panel_rgb, accent_rgb, detail_rgb)]

    # Dark ground mode: deep low-saturation luxury surface + luminous non-slop accent
    ph, ps, pv = colorsys.rgb_to_hsv(*(x / 255.0 for x in panel_rgb))
    if is_ai_slop_color(panel_rgb) or ps > 0.36 or pv > 0.24:
        fam_panel, fam_accent, fam_detail = _editorial_family_palette(ph, ps)
        panel_rgb = fam_panel
        if is_ai_slop_color(accent_rgb):
            accent_rgb = fam_accent
        if is_ai_slop_color(detail_rgb):
            detail_rgb = fam_detail
    else:
        panel_rgb = _adjust_lightness(panel_rgb, target_v=max(0.07, min(0.16, pv)), min_contrast_against=(255, 255, 255), min_ratio=7.5, lighten=False, max_sat=0.32)

    if _contrast_ratio(panel_rgb, (255, 255, 255)) < 7.5:
        panel_rgb = _adjust_lightness(panel_rgb, min_contrast_against=(255, 255, 255), min_ratio=7.8, lighten=False, max_sat=0.30)

    ah, asat, aval = colorsys.rgb_to_hsv(*(x / 255.0 for x in accent_rgb))
    if is_ai_slop_color(accent_rgb) or asat > 0.62:
        _, fam_accent, _ = _editorial_family_palette(ph, max(ps, 0.2))
        accent_rgb = fam_accent
    else:
        accent_rgb = _adjust_lightness(accent_rgb, max_sat=0.54)
    if _contrast_ratio(accent_rgb, panel_rgb) < 5.5:
        accent_rgb = _adjust_lightness(accent_rgb, min_contrast_against=panel_rgb, min_ratio=6.0, lighten=True, max_sat=0.48)
    if is_ai_slop_color(accent_rgb):
        accent_rgb = (232, 206, 154)

    dh, dsat, dval = colorsys.rgb_to_hsv(*(x / 255.0 for x in detail_rgb))
    if is_ai_slop_color(detail_rgb) or dsat > 0.56:
        _, _, fam_detail = _editorial_family_palette(ph, max(ps, 0.2))
        detail_rgb = fam_detail
    else:
        detail_rgb = _adjust_lightness(detail_rgb, max_sat=0.48)
    if _contrast_ratio(detail_rgb, panel_rgb) < 3.6:
        detail_rgb = _adjust_lightness(detail_rgb, min_contrast_against=panel_rgb, min_ratio=4.0, lighten=True, max_sat=0.44)
    if is_ai_slop_color(detail_rgb):
        detail_rgb = (154, 166, 180)

    return [_rgb_to_hex(c) for c in (panel_rgb, accent_rgb, detail_rgb)]


def _palette(image):
    """Extract the flyer's dominant brand mood and harmonize it into a zero-slop editorial palette."""
    swatch = image.resize((120, 120)).quantize(colors=24).convert('RGB')
    colours = sorted(swatch.getcolors(), reverse=True)

    # Identify meaningful brand chromatic pixels (exclude near-white/black background noise)
    brand_candidates = []
    for count, rgb in colours:
        h, s, v = colorsys.rgb_to_hsv(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
        if s >= 0.16 and 0.12 <= v <= 0.95:
            brand_candidates.append((count * (0.4 + s), h, s, v, rgb))

    if not brand_candidates:
        panel_rgb, accent_rgb, detail_rgb = _editorial_family_palette(0.0, 0.0)
        return [_rgb_to_hex(c) for c in (panel_rgb, accent_rgb, detail_rgb)]

    brand_candidates.sort(key=lambda item: item[0], reverse=True)
    _, dom_h, dom_s, _, _ = brand_candidates[0]
    fam_panel, fam_accent, fam_detail = _editorial_family_palette(dom_h, dom_s)

    # Gently inflect the curated family ground toward the flyer's actual dark hue (only if non-slop)
    panel_rgb = fam_panel
    if not is_ai_slop_color(brand_candidates[0][4]):
        # Subtly tint deep obsidian with the brand hue at restrained saturation (<= 0.28)
        tinted = tuple(int(round(x * 255)) for x in colorsys.hsv_to_rgb(dom_h, min(0.28, dom_s * 0.42), 0.13))
        if not is_ai_slop_color(tinted) and _contrast_ratio(tinted, (255, 255, 255)) >= 8.5:
            panel_rgb = _mix(fam_panel, tinted, 0.45)

    # Pick a refined secondary brand accent if present and non-slop; otherwise use the family accent
    accent_rgb = fam_accent
    for _, ch, cs, cv, crgb in brand_candidates[1:8]:
        hue_sep = min(abs(ch - dom_h), 1.0 - abs(ch - dom_h))
        if hue_sep >= 0.07 and not is_ai_slop_color(crgb):
            candidate = _adjust_lightness(
                crgb,
                target_v=max(0.76, min(0.92, cv)),
                min_contrast_against=panel_rgb,
                min_ratio=6.0,
                lighten=True,
                max_sat=0.44,
            )
            if not is_ai_slop_color(candidate) and _contrast_ratio(candidate, panel_rgb) >= 5.8:
                accent_rgb = candidate
                break

    detail_rgb = fam_detail
    # Final safety pass: guaranteed zero AI-slop + WCAG AAA on white & >= 5.5 on accent
    if _contrast_ratio(panel_rgb, (255, 255, 255)) < 7.5:
        panel_rgb = _adjust_lightness(panel_rgb, min_contrast_against=(255, 255, 255), min_ratio=7.8, lighten=False, max_sat=0.28)
    if _contrast_ratio(accent_rgb, panel_rgb) < 5.5 or is_ai_slop_color(accent_rgb):
        accent_rgb = _adjust_lightness(fam_accent, min_contrast_against=panel_rgb, min_ratio=6.0, lighten=True, max_sat=0.46)
    if _contrast_ratio(detail_rgb, panel_rgb) < 3.8 or is_ai_slop_color(detail_rgb):
        detail_rgb = _adjust_lightness(fam_detail, min_contrast_against=panel_rgb, min_ratio=4.2, lighten=True, max_sat=0.42)
    return [_rgb_to_hex(c) for c in (panel_rgb, accent_rgb, detail_rgb)]



def _border_color(small):
    w, h = small.size
    samples = []
    step_x = max(1, w // 12)
    step_y = max(1, h // 12)
    for x in range(0, w, step_x):
        samples.append(small.getpixel((x, 0)))
        samples.append(small.getpixel((x, h - 1)))
    for y in range(0, h, step_y):
        samples.append(small.getpixel((0, y)))
        samples.append(small.getpixel((w - 1, y)))
    # Pick median channel values for robustness against corner badges
    rs = sorted(c[0] for c in samples)
    gs = sorted(c[1] for c in samples)
    bs = sorted(c[2] for c in samples)
    mid = len(samples) // 2
    return (rs[mid], gs[mid], bs[mid])


def _hero(art, lines=None):
    """Find a dominant panel bounded by whitespace/margins, or crop cleanly above contact footer."""
    small = art.copy()
    small.thumbnail((300, 380))
    w, h = small.size
    border = _border_color(small)
    light_backdrop = min(border) >= 180

    mask = Image.new('L', small.size)
    if light_backdrop:
        mask.putdata([255 if min(c) < 180 else 0 for c in small.getdata()])
    else:
        br, bg, bb = border
        mask.putdata([
            255 if max(abs(c[0] - br), abs(c[1] - bg), abs(c[2] - bb)) > 36 else 0
            for c in small.getdata()
        ])

    levels = list(mask.resize((1, h), Image.Resampling.BOX).getdata())
    busy = [i for i, v in enumerate(levels) if v > 45]
    if busy:
        spans = []
        start = prev = busy[0]
        for y in busy[1:]:
            if y - prev > max(3, 0.018 * h):
                spans.append((start, prev + 1))
                start = y
            prev = y
        spans.append((start, prev + 1))
        top, end = max(spans, key=lambda span: sum(levels[slice(*span)]))
        if 0.13 * h <= (end - top) <= 0.84 * h:
            while end < h and levels[end] > 4:
                end += 1
            while top and levels[top - 1] > 4:
                top -= 1
            band = mask.crop((0, top, w, end)).resize((w, 1), Image.Resampling.BOX)
            columns = [i for i, val in enumerate(band.getdata()) if val > 12]
            if columns:
                return [
                    max(0.0, columns[0] / w - 0.02),
                    max(0.0, top / h - 0.003),
                    min(1.0, columns[-1] / w + 0.025),
                    min(1.0, end / h + 0.012),
                ]

    # Full-bleed dark/photo flyer fallback: trim off a bottom contact footer band if OCR located one.
    if lines:
        footer_ys = []
        for entry in lines:
            txt = entry.get('text', '')
            y0 = entry['box'][1]
            if y0 >= 0.76 and (_extract_phones(txt) or _extract_web(txt)):
                footer_ys.append(y0)
        if footer_ys:
            cut = max(0.62, min(footer_ys) - 0.025)
            return [0.0, 0.0, 1.0, round(min(1.0, cut), 4)]
    return [0, 0, 1, 1]


def _wordmark(art, upper):
    """Retain a small printed logo above the main design even when OCR misses it."""
    if not 0.035 < upper < 0.5:
        return None
    strip = art.crop((0, 0, art.width, int(upper * art.height)))
    background = Image.new('RGB', strip.size, strip.getpixel((0, 0)))
    channels = ImageChops.difference(strip, background).split()
    diff = ImageChops.lighter(ImageChops.lighter(*channels[:2]), channels[2])
    box = diff.point(lambda n: 255 if n > 120 else 0).getbbox()
    if not box:
        return None
    mark = strip.crop(box)
    if mark.width < art.width * 0.1 or mark.height < 4 or mark.width < 2 * mark.height:
        return None
    mark.putalpha(diff.crop(box).point(lambda n: min(255, max(0, (n - 64) * 2))))
    return ImageOps.contain(mark, (390, 35), Image.Resampling.LANCZOS)


def _clean_ocr_text(raw_text):
    text = raw_text.replace('\r', ' ').replace('\n', ' ')
    text = re.sub(r'\s+', ' ', text).strip(' \t\n|•_*·~`^—–»«›‹▸▪■●○◆◇✓✔✗>-')
    # Strip OCR bullet-dot misreads where "• Item" becomes "e Item" or "o Item"
    text = re.sub(r'^[eo°•»«›‹*]+\s+(?=[A-Z0-9₦$£€])', '', text)
    if '{' in text and ')' in text and '}' not in text:
        text = text.replace('{', '(')
    text = re.sub(r'^Ist (?=[Ff]loor)', '1st ', text)
    # Repair broken spaces inside obvious URLs and emails
    text = re.sub(r'\b(https?://|www\.)\s+([a-z0-9-])', r'\1\2', text, flags=re.I)
    text = re.sub(r'([a-z0-9-])\s*\.\s*(com\.ng|org\.ng|edu\.ng|gov\.ng|com|ng|org|net|co|io|ai|africa|uk)\b', r'\1.\2', text, flags=re.I)
    text = re.sub(r'([a-z0-9._%+-]+)\s*@\s*([a-z0-9.-]+\.[a-z]{2,})', r'\1@\2', text, flags=re.I)
    # Repair common OCR Naira symbol misreads on clearly comma-formatted amounts (e.g. N75,000 / #75,000 / NGN 75,000)
    text = re.sub(r'(?<!\w)(?:NGN\s*|[#N]\s?)(?=\d{1,3}(?:,\d{3})+(?:\.\d{2})?(?!\d))', '₦', text)
    # Fix common OCR 'lkeja' / 'Al' slip inside uppercase/title words
    text = re.sub(r'\blkeja\b', 'Ikeja', text)
    text = re.sub(r'\bAl\b(?=\s+(?:&|and|Tech|Bootcamp|Course|Training|Summit|Class))', 'AI', text)
    return text.strip(' \t\n|•_*·»«')


def _is_noise(text, confidence):
    if not text or len(text) < 2:
        return True
    non_space = re.sub(r'\s+', '', text)
    if not non_space:
        return True
    alnum = re.findall(r'[A-Za-z0-9₦$£€@]', non_space)
    if not alnum:
        return True
    ratio = len(alnum) / len(non_space)
    if ratio < 0.42 and confidence < 75:
        return True
    if len(non_space) <= 2 and not re.search(r'[₦$£€%]|\d', non_space) and confidence < 85:
        return True
    # Pure repeated characters like "=====", "oooo", "||||"
    if len(set(non_space.lower())) == 1 and len(non_space) >= 3:
        return True
    return False


def _extract_web(text):
    pattern = re.compile(
        r'(?:https?://|www\.)[\w./?=&%-]+|'
        r'[\w.+-]+@[\w.-]+\.[a-z]{2,}|'
        r'\b(?:[a-z0-9-]+\.)+(?:com\.ng|org\.ng|edu\.ng|gov\.ng|co\.uk|com|ng|net|org|co|io|ai|app|africa|store|shop|tech|media|info|biz|tv|edu)\b[\w./?=&%-]*',
        re.I,
    )
    hits = []
    for match in pattern.finditer(text):
        item = match.group(0).rstrip('.,;:!?)]}')
        if len(item) >= 4 and item not in hits:
            hits.append(item)
    return hits


def _canonical_phone_key(value):
    digits = re.sub(r'\D', '', value or '')
    if digits.startswith('234') and len(digits) == 13:
        return '0' + digits[3:]
    return digits


def _extract_phones(text):
    found = []
    seen_keys = set()

    def register(raw_num):
        cleaned = re.sub(r'\s+', ' ', raw_num).strip(' .,-/|')
        digits = re.sub(r'\D', '', cleaned)
        if not (8 <= len(digits) <= 15):
            return
        # Avoid matching years / date ranges like 2026-2027
        if re.fullmatch(r'(?:19|20)\d{2}[\s/-]+(?:19|20)\d{2}', cleaned):
            return
        key = _canonical_phone_key(cleaned)
        if key not in seen_keys:
            seen_keys.add(key)
            found.append(cleaned)

    for match in re.findall(r'(?<!\w)\+?\d[\d() .-]{6,}\d(?!\w)', text):
        register(match)

    # Second pass: repair OCR O/l/I/| confusions inside phone-like runs (e.g. +234 8l4 826 l585 or 08O12345678)
    if not found or re.search(r'(?:\+234|tel|phone|call|whatsapp|hotline|mobile)', text, re.I):
        candidate_re = re.compile(r'(?<!\w)\+?[\dOoIl|][\dOoIl|() .-]{7,}[\dOoIl|](?!\w)')
        for raw in candidate_re.findall(text):
            letters = sum(1 for ch in raw if ch in 'OoIl|')
            digits_raw = sum(1 for ch in raw if ch.isdigit())
            # Require predominantly digits so ordinary words are never converted
            if digits_raw >= 6 and letters <= 4:
                repaired = raw.translate(_OCR_DIGIT_MAP)
                repaired = re.sub(r'\s+', ' ', repaired).strip(' .,-/|')
                register(repaired)
    return found


def _order_entries(entries):
    """Order OCR entries cleanly, preserving 2-column sections and merging split baselines."""
    if len(entries) <= 1:
        return entries
    ordered = sorted(entries, key=lambda e: (round((e['box'][1] + e['box'][3]) / 2, 3), e['box'][0]))

    # Merge tiny horizontal splits on the exact same baseline (only when very close)
    merged = []
    for item in ordered:
        if merged:
            prev = merged[-1]
            px0, py0, px1, py1 = prev['box']
            x0, y0, x1, y1 = item['box']
            p_mid = (py0 + py1) / 2
            c_mid = (y0 + y1) / 2
            p_h = max(0.01, py1 - py0)
            gap = x0 - px1
            same_row = abs(p_mid - c_mid) <= min(0.014, p_h * 0.55)
            # Only merge tight horizontal continuations (never merge distinct 2-column cells or separated contact pairs)
            if same_row and -0.008 <= gap <= 0.028 and not (_extract_phones(prev['text']) or _extract_web(prev['text'])):
                prev['text'] = f"{prev['text']} {item['text']}".strip()
                prev['box'] = [min(px0, x0), min(py0, y0), max(px1, x1), max(py1, y1)]
                prev['confidence'] = (prev['confidence'] + item['confidence']) / 2
                continue
        merged.append(dict(item))

    # Detect clean 2-column zones (left col x1 <= 0.54, right col x0 >= 0.44 in overlapping y band)
    # Group items into vertical clusters separated by full-width spanning lines.
    result = []
    bucket = []

    def flush_bucket():
        if not bucket:
            return
        left_col = [e for e in bucket if e['box'][2] <= 0.54]
        right_col = [e for e in bucket if e['box'][0] >= 0.44 and e not in left_col]
        others = [e for e in bucket if e not in left_col and e not in right_col]
        if len(left_col) >= 2 and len(right_col) >= 2 and not others:
            left_y = (min(e['box'][1] for e in left_col), max(e['box'][3] for e in left_col))
            right_y = (min(e['box'][1] for e in right_col), max(e['box'][3] for e in right_col))
            overlap = min(left_y[1], right_y[1]) - max(left_y[0], right_y[0])
            if overlap > 0.03:
                result.extend(sorted(left_col, key=lambda e: e['box'][1]))
                result.extend(sorted(right_col, key=lambda e: e['box'][1]))
                bucket.clear()
                return
        result.extend(bucket)
        bucket.clear()

    for entry in merged:
        x0, _, x1, _ = entry['box']
        spans_center = x0 < 0.42 and x1 > 0.58
        if spans_center:
            flush_bucket()
            result.append(entry)
        else:
            bucket.append(entry)
    flush_bucket()
    return result


def _clean_cta_label(text):
    cleaned = text.strip(' .!?:;-•')
    if cleaned.isupper() and len(cleaned) > 4:
        return cleaned.capitalize()
    return cleaned


def _suggest_campaign_url(site, phones):
    val = (site or '').strip()
    if val:
        if '@' in val and not val.startswith('@') and not val.lower().startswith('http'):
            return f'mailto:{val}'
        if val.startswith('@'):
            handle = re.sub(r'[^A-Za-z0-9._-]', '', val[1:])
            return f'https://instagram.com/{handle}' if handle else ''
        if re.match(r'^https?://', val, re.I):
            return val
        if '.' in val and ' ' not in val:
            return f'https://{val}'
    for p in phones:
        digits = re.sub(r'\D', '', p)
        if digits.startswith('0') and len(digits) == 11 and digits[1] in '789':
            digits = '234' + digits[1:]
        if 10 <= len(digits) <= 15:
            return f'https://wa.me/{digits}'
    return ''


def analyse(art, raw, use_ai=False, exclude_design=None):
    """Analyse recognised flyer lines (+ optional Vision/LLM Smart Director) into banner scenes."""
    lines = json.loads(raw)
    if not isinstance(lines, list) or len(lines) > 300:
        raise ValueError('Choose a flyer with fewer lines.')

    validated = []
    for line in lines:
        if not isinstance(line, dict) or not isinstance(line.get('text'), str):
            raise ValueError('Invalid recognised text.')
        box = line.get('box')
        if not isinstance(box, (list, tuple)) or len(box) != 4:
            raise ValueError('Invalid text location.')
        x, y, r, b = box
        if not (0 <= x < r <= 1 and 0 <= y < b <= 1):
            raise ValueError('Invalid text location.')
        confidence = float(line.get('confidence', 80))
        cleaned = _clean_ocr_text(line['text'])
        if not 2 <= len(cleaned) <= 180:
            continue
        validated.append({
            'text': cleaned,
            'raw_text': line['text'],
            'box': [float(x), float(y), float(r), float(b)],
            'confidence': confidence,
        })

    ordered = _order_entries(validated)
    hero = _hero(art, ordered)
    small_chk = art.copy()
    small_chk.thumbnail((120, 120))
    light_backdrop = min(_border_color(small_chk)) >= 180
    framed_hero = hero != [0, 0, 1, 1] and hero[1] > 0.03 and hero[3] < 0.85

    brand = action = site = ''
    phones, address, extras, offers, points, headline, unsure = [], [], [], [], [], [], []
    sections = []  # list of (heading, items) when explicit section headers are found
    active_section = None
    heading = ''

    def _add_phone_list(nums):
        existing_keys = {_canonical_phone_key(p) for p in phones}
        for num in nums:
            key = _canonical_phone_key(num)
            if key and key not in existing_keys:
                existing_keys.add(key)
                phones.append(num)

    for entry in ordered:
        text = entry['text']
        x, y, r, b = entry['box']
        middle = (y + b) / 2.0
        confidence = entry['confidence']

        webs = _extract_web(text)
        numbers = _extract_phones(text)

        # Handle lines containing website/email + social handle or separator (e.g. "www.apex.ng | @apex")
        if webs:
            if not site:
                site = webs[0]
            for extra_web in webs[1:]:
                if extra_web != site and extra_web not in extras:
                    extras.append(extra_web)
            # Also check if a phone number or @handle shares the same footer line
            if numbers:
                _add_phone_list(numbers)
            handles = re.findall(r'(?<!\w)@[A-Za-z0-9._]{2,30}', text)
            for h in handles:
                if h.lower() != site.lower() and h not in extras:
                    extras.append(h)
            continue

        if numbers:
            _add_phone_list(numbers)
            continue

        if re.fullmatch(r'(?:contact[s]?|visit|call|tel|phone|whatsapp|location|address|hotline|email)[:\s-]*', text, re.I):
            continue

        if _is_noise(text, confidence):
            if confidence >= 20 and len(text) >= 2:
                unsure.append(text)
            continue

        if confidence < 36 or (len(text) <= 4 and confidence < 70 and not _PRICE_PATTERN.search(text)):
            unsure.append(text)
            continue

        if _CTA_PATTERN.fullmatch(text):
            if not action:
                action = _clean_cta_label(text)
            continue

        if framed_hero and middle < hero[1] and not brand:
            brand = text
            continue

        if not framed_hero and middle < 0.16 and not brand and len(text) <= 48 and not _GENERIC_BRAND_SKIP.fullmatch(text) and not _PRICE_PATTERN.search(text):
            brand = text
            continue

        if framed_hero and hero[1] <= middle <= hero[3] and x < hero[2] and r > hero[0]:
            headline.append(text)
            # Always keep explicit prices/discounts, and keep multi-word hero offers on dark-card flyers.
            if _PRICE_PATTERN.search(text) or (not light_backdrop and len(text.split()) >= 3):
                offers.append(text)
            continue

        if _SECTION_HEADING_PATTERN.match(text):
            sec_title = text.rstrip(': -').strip()
            if sec_title.isupper():
                sec_title = sec_title.title()
            else:
                sec_title = sec_title[:1].upper() + sec_title[1:]
            heading = sec_title
            active_section = (sec_title, [])
            sections.append(active_section)
            continue

        if _ADDRESS_PATTERN.search(text) or (address and middle > 0.87 and len(text) > 10):
            cleaned_addr = re.sub(r'^(?:location|address|venue)\b[ :]*', '', text, flags=re.I).strip()
            if cleaned_addr:
                if active_section is not None and re.search(r'cohort|event|venue|schedule', active_section[0], re.I):
                    active_section[1].append(cleaned_addr)
                else:
                    address.append(cleaned_addr)
            continue

        if _URGENCY_PATTERN.search(text):
            extras.insert(0, text)
            continue

        if text.startswith('@') or (text.isupper() and len(text) > 5 and middle > 0.78 and active_section is None):
            extras.append(text)
            continue

        if active_section is not None:
            active_section[1].append(text)
            continue

        if (len(text) > 33 or len(text.split()) >= 6) and not (middle < 0.42 and len(text) <= 56):
            points.append(text)
        else:
            offers.append(text)

    training = re.search(
        r'\b(training|skills|classes|courses?|internship|programmes?|bootcamp|academy)\b',
        ' '.join([brand] + headline + points + offers + [s[0] for s in sections]),
        re.I,
    )
    pages = []

    def add(title, items):
        deduped = []
        seen = set()
        for it in items:
            s = it.strip()
            if not s:
                continue
            k = s.lower()
            if k not in seen:
                seen.add(k)
                deduped.append(s)
        if deduped:
            pages.append(dict(title=title, items=deduped))

    # Build scenes cleanly while preserving exact deterministic output on standard framed flyers
    if offers:
        add('Programmes available' if training else 'Featured offer', offers)
    for sec_title, sec_items in sections:
        if sec_items:
            add(sec_title, sec_items)
    if points:
        add(heading if (heading and not sections) else 'Highlights', points)

    if address or extras:
        if not brand and any(t.startswith('&') for t in extras):
            unsure.extend(t for t in extras if t.isupper())
            extras = [t for t in extras if not t.isupper()]
        title = extras.pop(0) if extras and re.search('limited|deadline|offer', extras[0], re.I) else 'Contact details'
        add(title, ([' '.join(address)] if address else []) + extras or [title])

    # If the flyer only had display text inside the hero box, surface it cleanly rather than an empty slide
    if not pages and headline:
        add(brand or 'Featured offer', headline[:5])
    if not pages:
        fallback_item = site or action or brand or ' '.join(phones)
        add('More information', [fallback_item] if fallback_item else ['Review and enter your flyer highlights'])

    # Trim oversized page count to max 6 scenes by keeping richest scenes
    if len(pages) > 6:
        pages = pages[:6]

    lead_title = pages[0]['title'] if pages else ''
    campaign_title = (
        f'{brand} — {lead_title}'
        if (brand and lead_title and brand.lower() not in lead_title.lower() and lead_title not in ('Overview', 'More information', 'Featured offer'))
        else (brand or lead_title or 'Sponsored campaign')
    )[:80]

    brand_palette = _palette(art)
    picked_design = pick_design(art, brand=brand, title=lead_title, exclude=exclude_design)
    base = dict(
        brand=brand,
        action=action,
        site=site,
        phones=list(dict.fromkeys(phones)),
        pages=pages,
        hero=hero,
        palette=list(brand_palette),
        brand_palette=list(brand_palette),
        design=picked_design,
        design_options=list(STORY_DESIGNS),
        palette_presets=list(STUDIO_PALETTES),
        uncertain=unsure,
        original=[line['raw_text'] for line in validated],
        campaign_title=campaign_title,
        campaign_url=_suggest_campaign_url(site, phones),
        reader_mode='ocr_smart',
        reader_note='Multi-pass contrast OCR extracted and structured the flyer copy.',
    )

    if use_ai:
        try:
            from app.utils.ad_vision import enhance_flyer_analysis
            enhanced = enhance_flyer_analysis(art, ordered, base)
            if exclude_design and enhanced.get('design') == exclude_design:
                enhanced['design'] = pick_design(art, brand=enhanced.get('brand', brand), title=lead_title, exclude=exclude_design)
            return enhanced
        except Exception:
            pass
    return base


def pick_design(art=None, *, brand='', title='', variation=0, exclude=None):
    """Select an advanced layout design deterministically with variety across flyers & generations."""
    import hashlib
    h = hashlib.md5()
    if art is not None:
        tiny = art.resize((24, 24), Image.Resampling.BOX).convert('RGB')
        h.update(tiny.tobytes())
    h.update(f'{brand}|{title}|{variation}'.encode('utf-8', errors='ignore'))
    idx = int.from_bytes(h.digest()[:4], 'big') % len(DESIGN_IDS)
    chosen = DESIGN_IDS[idx]
    if exclude and chosen == exclude:
        chosen = DESIGN_IDS[(idx + 1) % len(DESIGN_IDS)]
    return chosen


def _theme_tokens(panel_hex, accent_hex, detail_hex):
    """Build a complete, WCAG-verified visual token set supporting both dark luxury and light editorial palettes."""
    panel_rgb = _hex_to_rgb(panel_hex)
    accent_rgb = _hex_to_rgb(accent_hex)
    detail_rgb = _hex_to_rgb(detail_hex)
    is_light = _perceived_light(panel_rgb) >= 152

    ink = (18, 20, 24) if is_light else (250, 249, 246)
    ink_muted = _mix(ink, panel_rgb, 0.36)
    hairline = _mix(ink, panel_rgb, 0.84 if not is_light else 0.80)
    surface = _mix(panel_rgb, (255, 255, 255), 0.56) if is_light else _mix(panel_rgb, (255, 255, 255), 0.065)
    surface_alt = _mix(panel_rgb, (0, 0, 0), 0.04) if is_light else _mix(panel_rgb, (255, 255, 255), 0.105)
    surface_border = _mix(ink, panel_rgb, 0.82 if is_light else 0.80)

    if is_light:
        # On light editorial paper, let the refined 3rd editorial colour (crimson/bronze/steel) lead small accents
        # while deep ink/forest anchors typography and the bottom dock.
        if _contrast_ratio(detail_rgb, panel_rgb) >= 3.4:
            accent_on_panel = detail_rgb
        elif _contrast_ratio(accent_rgb, panel_rgb) >= 3.6:
            accent_on_panel = accent_rgb
        else:
            accent_on_panel = ink
    elif _contrast_ratio(accent_rgb, panel_rgb) >= 3.6:
        accent_on_panel = accent_rgb
    elif _contrast_ratio(detail_rgb, panel_rgb) >= 3.6:
        accent_on_panel = detail_rgb
    else:
        accent_on_panel = ink

    if _contrast_ratio(detail_rgb, panel_rgb) >= 3.2:
        detail_on_panel = detail_rgb
    else:
        detail_on_panel = accent_on_panel

    # Executive footer dock (never a blinding neon full-width bar)
    if is_light:
        footer_bg = accent_rgb if _perceived_light(accent_rgb) < 92 else (18, 20, 24)
        footer_ink = (250, 249, 246)
        footer_muted = _mix(footer_ink, footer_bg, 0.22)
        footer_rule = detail_on_panel if _contrast_ratio(detail_on_panel, panel_rgb) >= 2.2 else footer_bg
        cta_bg = (250, 249, 246)
        cta_ink = footer_bg
    else:
        footer_bg = _mix(panel_rgb, (0, 0, 0), 0.38)
        footer_ink = (247, 246, 242)
        footer_muted = _mix(footer_ink, footer_bg, 0.22)
        footer_rule = accent_on_panel
        cta_bg = accent_on_panel
        cta_ink = (15, 17, 21) if _perceived_light(cta_bg) >= 132 else (255, 255, 255)
        if _contrast_ratio(cta_ink, cta_bg) < 4.5:
            cta_ink = (12, 14, 18) if _rel_luminance(cta_bg) > 0.28 else (255, 255, 255)

    pill_inactive = _mix(ink, panel_rgb, 0.72)
    return {
        'is_light': is_light,
        'panel_rgb': panel_rgb,
        'accent_rgb': accent_rgb,
        'detail_rgb': detail_rgb,
        'ink': ink,
        'ink_muted': ink_muted,
        'hairline': hairline,
        'surface': surface,
        'surface_alt': surface_alt,
        'surface_border': surface_border,
        'accent_on_panel': accent_on_panel,
        'detail_on_panel': detail_on_panel,
        'footer_bg': footer_bg,
        'footer_ink': footer_ink,
        'footer_muted': footer_muted,
        'footer_rule': footer_rule,
        'cta_bg': cta_bg,
        'cta_ink': cta_ink,
        'pill_inactive': pill_inactive,
    }


@lru_cache(maxsize=90)
def _font(size, weight=700):
    return ImageFont.truetype(str(FONTS / f'Inter-{weight}-normal.ttf'), size)


@lru_cache(maxsize=48)
def _serif_font(size):
    path = FONTS / 'NotoSerif-700-normal.ttf'
    if path.exists():
        return ImageFont.truetype(str(path), size)
    return _font(size, 800)


def _fit(text, width, size, minimum=14, weight=700):
    for pt in range(size, minimum - 1, -1):
        font = _font(pt, weight)
        if font.getlength(text) <= width:
            return font
    raise ValueError('Shorten the line “' + text[:36] + '…” or move part to a new line.')


def _fit_soft(text, width, size, minimum=12, weight=700, serif=False):
    """Fit single-line text gracefully, trimming only as a last resort inside narrow tiles."""
    loader = (lambda pt: _serif_font(pt)) if serif else (lambda pt: _font(pt, weight))
    for pt in range(size, minimum - 1, -1):
        font = loader(pt)
        if font.getlength(text) <= width:
            return text, font
    font = loader(minimum)
    trimmed = text
    while len(trimmed) > 4 and font.getlength(trimmed + '…') > width:
        trimmed = trimmed[:-1].rstrip(' ,;:-')
    return (trimmed + '…') if trimmed != text else text, font


def _wrap(text, font, width):
    lines = ['']
    for word in text.split():
        candidate = (lines[-1] + ' ' + word).strip()
        if font.getlength(candidate) <= width:
            lines[-1] = candidate
        else:
            if font.getlength(word) > width:
                raise ValueError('Shorten this word or add a space in “' + word[:30] + '…”.')
            lines.append(word)
    return lines


def _wrap_soft(text, font, width, max_lines=3):
    """Wrap text cleanly without crashing on tight card widths."""
    lines = ['']
    for word in text.split():
        candidate = (lines[-1] + ' ' + word).strip()
        if font.getlength(candidate) <= width:
            lines[-1] = candidate
        else:
            if not lines[-1]:
                piece = word
                while len(piece) > 3 and font.getlength(piece + '…') > width:
                    piece = piece[:-1]
                lines[-1] = piece + ('…' if piece != word else '')
            else:
                lines.append(word)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            last = lines[-1]
            while len(last) > 3 and font.getlength(last + '…') > width:
                last = last[:-1].rstrip(' ,;:-')
            lines[-1] = last + '…'
            break
    return [ln for ln in lines if ln] or [text[:24]]


def _fit_heading(title, width, *, serif=False, max_pt=36, min_pt=17):
    """Fit a scene heading on 1 crisp line if possible, or wrap cleanly to 2 lines."""
    loader = (lambda pt: _serif_font(pt)) if serif else (lambda pt: _font(pt, 800))
    for pt in range(max_pt, max(min_pt + 4, 21), -1):
        font = loader(pt)
        if font.getlength(title) <= width:
            return [title], font
    for pt in range(min(max_pt - 4, 28), min_pt - 1, -1):
        font = loader(pt)
        try:
            wrapped = _wrap(title, font, width)
        except ValueError:
            continue
        if len(wrapped) <= 2:
            return wrapped, font
    font = loader(min_pt)
    return _wrap_soft(title, font, width, max_lines=2), font


def _pages(pages):
    """Pack variable-length lists without ellipsising any terms."""
    for page in pages:
        if not isinstance(page, dict) or not isinstance(page.get('items'), list):
            raise ValueError('Review each scene before creating the banner.')
        title = page['title'].strip()
        items = [s.strip() for s in page['items'] if s.strip()]
        if not title or not items or len(items) > 40 or any(len(s) > 300 for s in [title] + items):
            raise ValueError('Each scene needs a short heading and at least one detail.')
        if len(items) >= 5 and max(_font(19, 600).getlength(s) for s in items) <= 278:
            for i in range(0, len(items), 6):
                yield title, items[i:i + 6], 2
        else:
            group, count = [], 0
            for item in items:
                length = len(_wrap(item, _font(20, 600), 576))
                if length > 6:
                    raise ValueError('Break long paragraphs into shorter points.')
                if group and (count + length > 6 or len(group) == 4):
                    yield title, group, 1
                    group, count = [], 0
                group.append(item)
                count += length
            if group:
                yield title, group, 1


def _fit_body_layout(items, cols, col_w, avail_h, *, max_pt=23, min_pt=14, weight=600):
    """Choose optimal crisp font size and wrapped line groups for body items."""
    if cols == 2:
        longest = max(items, key=lambda s: _font(20, weight).getlength(s))
        font = _font(min_pt, weight)
        for pt in range(min(max_pt, 20), min_pt - 1, -1):
            cand = _font(pt, weight)
            if cand.getlength(longest) <= col_w:
                font = cand
                break
        groups = [_wrap_soft(s, font, col_w, max_lines=2) for s in items]
        return font, groups

    best_font = _font(min_pt, weight)
    best_groups = [_wrap_soft(s, best_font, col_w, max_lines=3) for s in items]
    for pt in range(max_pt, min_pt - 1, -1):
        cand_font = _font(pt, weight)
        try:
            cand_groups = [_wrap(s, cand_font, col_w) for s in items]
        except ValueError:
            continue
        total_lines = sum(map(len, cand_groups))
        line_h = pt + 5
        min_gaps = max(0, len(items) - 1) * 7
        fits = (total_lines * line_h + min_gaps) <= avail_h and total_lines <= 6
        orphan = any(len(g) > 1 and len(g[-1].split()) == 1 for g in cand_groups)
        best_font, best_groups = cand_font, cand_groups
        if fits and not orphan:
            return best_font, best_groups
        if fits and pt <= 18:
            return best_font, best_groups
    return best_font, best_groups


def _frame_hero_panel(crop, panel_rgb, target_size=(PANEL, FOOT)):
    """Compose artwork cleanly into target_size without jarring edge seams."""
    tw, th = target_size
    hero = ImageOps.contain(crop, (tw, th), Image.Resampling.LANCZOS)
    hx, hy = (tw - hero.width) // 2, (th - hero.height) // 2
    tiny = crop.resize((24, 24), Image.Resampling.BOX)
    corner = tiny.getpixel((0, 0))
    uniform = sum(max(abs(a - b) for a, b in zip(px, corner)) < 18 for px in tiny.getdata()) > 160
    if uniform or (hx == 0 and hy == 0):
        frame = Image.new('RGB', (tw, th), corner)
    else:
        blur_bg = ImageOps.fit(crop, (tw, th), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(14))
        frame = Image.blend(blur_bg, Image.new('RGB', (tw, th), panel_rgb), 0.62)
    frame.paste(hero, (hx, hy))
    return frame


def _paste_rounded_card(canvas, crop, box, radius, *, panel_rgb, border_rgb, shadow=True):
    """Paste an elevated, softly shadowed, rounded-corner artwork card onto canvas."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    card = _frame_hero_panel(crop, panel_rgb, (w, h)).convert('RGBA')

    # Anti-aliased 2x rounded mask
    mask_hi = Image.new('L', (w * 2, h * 2), 0)
    ImageDraw.Draw(mask_hi).rounded_rectangle((0, 0, w * 2 - 1, h * 2 - 1), radius=radius * 2, fill=255)
    mask = mask_hi.resize((w, h), Image.Resampling.LANCZOS)

    if shadow:
        pad = 16
        sh = Image.new('RGBA', (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
        sh_draw = ImageDraw.Draw(sh)
        sh_draw.rounded_rectangle((pad, pad + 4, pad + w, pad + h + 4), radius=radius, fill=(0, 0, 0, 72))
        sh = sh.filter(ImageFilter.GaussianBlur(7))
        canvas.paste(sh, (x0 - pad, y0 - pad), sh)

    canvas.paste(card, (x0, y0), mask)
    if border_rgb is not None:
        ImageDraw.Draw(canvas).rounded_rectangle((x0, y0, x1 - 1, y1 - 1), radius=radius, outline=border_rgb, width=1)


def _draw_progress_pills(pen, count, active_idx, x_right, y_mid, active_rgb, inactive_rgb, *, width=96):
    gap = 5
    pill_w = (width - gap * max(0, count - 1)) / max(1, count)
    x0 = x_right - width
    for i in range(count):
        px = x0 + i * (pill_w + gap)
        active = i == active_idx
        pen.rounded_rectangle(
            (px, y_mid - (3 if active else 2), px + pill_w, y_mid + (3 if active else 2)),
            radius=3,
            fill=active_rgb if active else inactive_rgb,
        )


def _draw_cta_arrow(d, cx, cy, color, style='diag'):
    if style == 'right':
        d.line([(cx - 8, cy), (cx + 6, cy)], fill=color, width=2)
        d.line([(cx + 1, cy - 5), (cx + 6, cy), (cx + 1, cy + 5)], fill=color, width=2)
    else:
        d.line([(cx - 5, cy + 5), (cx + 5, cy - 5)], fill=color, width=2)
        d.line([(cx - 3, cy - 5), (cx + 5, cy - 5), (cx + 5, cy + 3)], fill=color, width=2)


def _draw_footer(canvas, t, cta, site, phone, variant='standard'):
    """Draw a refined, zero-slop persistent bottom contact dock (y=300..360 pixel-identical across frames)."""
    d = ImageDraw.Draw(canvas)
    y_mid = 327

    if variant == 'angled' and cta:
        # Dramatic two-tone angled CTA wedge on the left + deep matte contact strip on the right
        d.rectangle((0, FOOT, 1079, 359), fill=t['footer_bg'])
        cta_txt, cta_font = _fit_soft(cta, 180, 18, 13, 800)
        wedge_top = max(210, min(286, int(cta_font.getlength(cta_txt)) + 82))
        wedge_bot = wedge_top - 22
        # 2x supersampled anti-aliased wedge
        hi = Image.new('RGBA', (340 * 2, 66 * 2), (0, 0, 0, 0))
        ImageDraw.Draw(hi).polygon(
            [(0, 0), (wedge_top * 2, 0), (wedge_bot * 2, 66 * 2), (0, 66 * 2)],
            fill=t['cta_bg'] + (255,),
        )
        wedge_img = hi.resize((340, 66), Image.Resampling.LANCZOS)
        canvas.paste(wedge_img, (0, FOOT), wedge_img)
        d = ImageDraw.Draw(canvas)
        d.rectangle((wedge_top, FOOT, 1079, FOOT), fill=t['footer_rule'])
        d.text((28, y_mid), cta_txt, font=cta_font, anchor='lm', fill=t['cta_ink'])
        _draw_cta_arrow(d, min(wedge_bot - 18, int(28 + cta_font.getlength(cta_txt) + 20)), y_mid, t['cta_ink'], 'right')
        start = wedge_top + 26
        avail = 1054 - start
        if site and phone:
            site_w = min(360, int(avail * 0.45))
            phone_w = avail - site_w - 24
            st, sf = _fit_soft(site, site_w, 19, 13, 600)
            pt, pf = _fit_soft(phone, phone_w, 18, 13, 600)
            d.text((start, y_mid), st, font=sf, anchor='lm', fill=t['footer_ink'])
            d.text((1054, y_mid), pt, font=pf, anchor='rm', fill=t['footer_muted'])
        elif site:
            st, sf = _fit_soft(site, avail, 20, 13, 600)
            d.text((start, y_mid), st, font=sf, anchor='lm', fill=t['footer_ink'])
        elif phone:
            pt, pf = _fit_soft(phone, avail, 19, 13, 600)
            d.text((1054, y_mid), pt, font=pf, anchor='rm', fill=t['footer_ink'])
        return

    # Base dock fill + crisp 1px architectural hairline at y=294
    d.rectangle((0, FOOT, 1079, 359), fill=t['footer_bg'])
    d.rectangle((0, FOOT, 1079, FOOT), fill=t['footer_rule'])

    if variant == 'mirror':
        # Reversed dock: contacts on left, commanding pill CTA aligned right beneath right-side artwork
        right_limit = 1054
        if cta:
            cta_txt, cta_font = _fit_soft(cta, 185, 18, 13, 700)
            cta_w = max(148, min(240, int(cta_font.getlength(cta_txt)) + 60))
            cta_left = 1056 - cta_w
            d.rounded_rectangle((cta_left, FOOT + 11, 1056, 349), radius=22, fill=t['cta_bg'])
            d.text((cta_left + (cta_w - 22) // 2, y_mid), cta_txt, font=cta_font, anchor='mm', fill=t['cta_ink'])
            _draw_cta_arrow(d, 1056 - 24, y_mid, t['cta_ink'], 'right')
            right_limit = cta_left - 28
        start = 32
        avail = max(120, right_limit - start)
        if site and phone:
            site_w = min(340, int(avail * 0.44))
            phone_w = avail - site_w - 30
            st, sf = _fit_soft(site, site_w, 19, 13, 600)
            pt, pf = _fit_soft(phone, phone_w, 18, 13, 600)
            d.text((start, y_mid), st, font=sf, anchor='lm', fill=t['footer_ink'])
            sep_x = int(start + sf.getlength(st) + 16)
            if sep_x < right_limit - int(pf.getlength(pt)) - 14:
                d.line([(sep_x, y_mid - 10), (sep_x, y_mid + 10)], fill=_mix(t['footer_ink'], t['footer_bg'], 0.65), width=1)
            d.text((right_limit, y_mid), pt, font=pf, anchor='rm', fill=t['footer_muted'])
        elif site:
            st, sf = _fit_soft(site, avail, 20, 13, 600)
            d.text((start, y_mid), st, font=sf, anchor='lm', fill=t['footer_ink'])
        elif phone:
            pt, pf = _fit_soft(phone, avail, 19, 13, 600)
            d.text((start, y_mid), pt, font=pf, anchor='lm', fill=t['footer_ink'])
        return

    if variant == 'swiss':
        # Swiss Grid inverted dock with sharp 4px CTA and vertical structural axis at x=398
        start = 24
        if cta:
            cta_label = cta.upper()
            cta_txt, cta_font = _fit_soft(cta_label, 190, 15, 12, 800)
            cta_w = max(150, min(246, int(cta_font.getlength(cta_txt)) + 56))
            cta_right = 20 + cta_w
            d.rounded_rectangle((20, FOOT + 11, cta_right, 349), radius=4, fill=t['cta_bg'])
            d.text((20 + (cta_w - 20) // 2, y_mid), cta_txt, font=cta_font, anchor='mm', fill=t['cta_ink'])
            _draw_cta_arrow(d, cta_right - 22, y_mid, t['cta_ink'], 'right')
            start = max(422, cta_right + 28)
        else:
            start = 422
        d.line([(398, FOOT + 1), (398, 359)], fill=_mix(t['footer_ink'], t['footer_bg'], 0.76), width=1)
        avail = 1054 - start
        if site and phone:
            site_w = min(310, int(avail * 0.45))
            phone_w = avail - site_w - 20
            st, sf = _fit_soft(site, site_w, 18, 12, 600)
            pt, pf = _fit_soft(phone, phone_w, 17, 12, 600)
            d.text((start, y_mid), st, font=sf, anchor='lm', fill=t['footer_ink'])
            d.text((1054, y_mid), pt, font=pf, anchor='rm', fill=t['footer_muted'])
        elif site:
            st, sf = _fit_soft(site, avail, 19, 13, 600)
            d.text((start, y_mid), st, font=sf, anchor='lm', fill=t['footer_ink'])
        elif phone:
            pt, pf = _fit_soft(phone, avail, 18, 13, 600)
            d.text((1054, y_mid), pt, font=pf, anchor='rm', fill=t['footer_ink'])
        return

    # Standard refined dock (editorial_split, cinematic_spotlight, bento_cards)
    start = 28
    if cta:
        cta_txt, cta_font = _fit_soft(cta, 185, 18, 13, 700)
        cta_w = max(148, min(236, int(cta_font.getlength(cta_txt)) + 60))
        cta_right = 20 + cta_w
        d.rounded_rectangle((20, FOOT + 11, cta_right, 349), radius=22, fill=t['cta_bg'])
        d.text((20 + (cta_w - 22) // 2, y_mid), cta_txt, font=cta_font, anchor='mm', fill=t['cta_ink'])
        _draw_cta_arrow(d, cta_right - 24, y_mid, t['cta_ink'], 'diag')
        start = cta_right + 28
    avail = 1054 - start
    if site and phone:
        site_w = min(360, int(avail * 0.46))
        phone_w = avail - site_w - 24
        st, sf = _fit_soft(site, site_w, 19, 13, 600)
        pt, pf = _fit_soft(phone, phone_w, 18, 13, 600)
        d.text((start, y_mid), st, font=sf, anchor='lm', fill=t['footer_ink'])
        d.text((1054, y_mid), pt, font=pf, anchor='rm', fill=t['footer_muted'])
    elif site:
        st, sf = _fit_soft(site, avail, 20, 13, 600)
        d.text((start, y_mid), st, font=sf, anchor='lm', fill=t['footer_ink'])
    elif phone:
        pt, pf = _fit_soft(phone, avail, 19, 13, 600)
        d.text((1054, y_mid), pt, font=pf, anchor='rm', fill=t['footer_ink'])


def _draw_brand_mark(canvas, d, art, y_crop, brand, x, y_mid, max_w, color, accent_color, *, badge=False, size=14):
    logo = _wordmark(art, y_crop) if not brand else None
    if logo:
        scaled = ImageOps.contain(logo, (min(260, max_w), 28), Image.Resampling.LANCZOS)
        canvas.paste(scaled, (x, y_mid - scaled.height // 2), scaled)
        return
    label = (brand or 'SPONSORED').upper()
    txt, font = _fit_soft(label, max_w - (24 if badge else 18), size, 11, 800)
    if badge:
        bw = int(font.getlength(txt)) + 20
        d.rounded_rectangle((x, y_mid - 12, x + bw, y_mid + 12), radius=4, outline=accent_color, width=1)
        d.text((x + 10, y_mid), txt, font=font, fill=accent_color, anchor='lm')
    else:
        d.rectangle((x, y_mid - 5, x + 7, y_mid + 5), fill=accent_color)
        d.text((x + 16, y_mid), txt, font=font, fill=color, anchor='lm')


def _render_editorial_split(art, crop, y_crop, t, brand, cta, site, phone, pages):
    """Design 1: Editorial Luxe — Serif display typography, inset gallery card, hairline structure."""
    base = Image.new('RGB', SIZE, t['panel_rgb'])
    d = ImageDraw.Draw(base)
    # Subtle gallery recess on left
    stage_bg = _mix(t['panel_rgb'], (0, 0, 0), 0.16) if not t['is_light'] else _mix(t['panel_rgb'], (0, 0, 0), 0.04)
    d.rectangle((0, 0, 412, FOOT - 1), fill=stage_bg)
    d.line([(412, 0), (412, FOOT - 1)], fill=t['hairline'], width=1)
    _paste_rounded_card(base, crop, (16, 14, 396, 280), 10, panel_rgb=t['panel_rgb'], border_rgb=t['surface_border'], shadow=True)
    d = ImageDraw.Draw(base)

    left = 442
    _draw_brand_mark(base, d, art, y_crop, brand, left, 32, 460, t['accent_on_panel'], t['accent_on_panel'], size=14)
    d.line([(left, 52), (1048, 52)], fill=t['hairline'], width=1)
    _draw_footer(base, t, cta, site, phone, 'standard')

    cards, holds = [], []
    for index, (title, items, cols) in enumerate(pages):
        card = base.copy()
        pen = ImageDraw.Draw(card)
        _draw_progress_pills(pen, len(pages), index, 1048, 32, t['accent_on_panel'], t['pill_inactive'], width=92)

        heading_lines, heading_font = _fit_heading(title, 606, serif=True, max_pt=33, min_pt=18)
        if len(heading_lines) == 1:
            pen.text((left, 84), heading_lines[0], font=heading_font, fill=t['ink'], anchor='lm')
            rule_y = 110
            copy_top = 128
        else:
            lh = heading_font.size + 4
            pen.text((left, 75), heading_lines[0], font=heading_font, fill=t['ink'], anchor='lm')
            pen.text((left, 75 + lh), heading_lines[1], font=heading_font, fill=t['ink'], anchor='lm')
            rule_y = 75 + lh + heading_font.size // 2 + 8
            copy_top = rule_y + 14
        pen.rectangle((left, rule_y, left + 42, rule_y + 2), fill=t['accent_on_panel'])

        avail_h = max(108, FOOT - copy_top - 12)
        col_w = 274 if cols == 2 else 578
        font, groups = _fit_body_layout(items, cols, col_w, avail_h, max_pt=21, min_pt=15, weight=600)
        rows = (len(groups) + cols - 1) // cols
        lh = font.size + 5
        count = sum(map(len, groups)) if cols == 1 else sum(max(1, len(g)) for g in groups[:rows])
        gap = max(6, min(16, (avail_h - count * lh) // max(1, rows - 1)))
        top = copy_top
        for i, group in enumerate(groups):
            px = left + (i // rows) * 310
            if i == rows:
                top = copy_top
            cy = top + lh // 2
            pen.rectangle((px, cy - 1, px + 11, cy + 1), fill=t['accent_on_panel'])
            for line in group:
                pen.text((px + 22, top + lh // 2), line, font=font, fill=t['ink'], anchor='lm')
                top += lh
            top += gap
        cards.append(card)
        holds.append(max(4200, min(8300, 180 * len(' '.join(items).split()) + 1300)))

    return cards, holds, {'mode': 'lift', 'zone': (422, 56, 1080, FOOT), 'split_y': 122, 'pills': (940, 16, 1060, 48)}


def _render_mirror_stage(art, crop, y_crop, t, brand, cta, site, phone, pages):
    """Design 2: Mirror Asymmetric — Copy left, artwork framed right, oversized scene numerals."""
    base = Image.new('RGB', SIZE, t['panel_rgb'])
    d = ImageDraw.Draw(base)
    stage_bg = _mix(t['panel_rgb'], (0, 0, 0), 0.18) if not t['is_light'] else _mix(t['panel_rgb'], (0, 0, 0), 0.04)
    d.rectangle((674, 0, 1079, FOOT - 1), fill=stage_bg)
    d.rectangle((672, 0, 674, FOOT - 1), fill=t['accent_on_panel'])
    _paste_rounded_card(base, crop, (690, 14, 1064, 280), 8, panel_rgb=t['panel_rgb'], border_rgb=t['surface_border'], shadow=True)
    d = ImageDraw.Draw(base)

    left = 34
    _draw_brand_mark(base, d, art, y_crop, brand, left, 32, 430, t['accent_on_panel'], t['accent_on_panel'], badge=True, size=12)
    _draw_footer(base, t, cta, site, phone, 'mirror')

    cards, holds = [], []
    ghost_color = _mix(t['ink'], t['panel_rgb'], 0.90 if not t['is_light'] else 0.89)
    for index, (title, items, cols) in enumerate(pages):
        card = base.copy()
        pen = ImageDraw.Draw(card)
        # Clean oversized typographic scene numeral with dedicated right clearance
        pen.text((650, 74), f'{index + 1:02d}', font=_font(64, 800), fill=ghost_color, anchor='rm')
        _draw_progress_pills(pen, len(pages), index, 648, 30, t['accent_on_panel'], t['pill_inactive'], width=84)

        heading_lines, heading_font = _fit_heading(title, 520, serif=False, max_pt=33, min_pt=18)
        if len(heading_lines) == 1:
            pen.text((left, 84), heading_lines[0], font=heading_font, fill=t['ink'], anchor='lm')
            copy_top = 122
        else:
            lh = heading_font.size + 4
            pen.text((left, 75), heading_lines[0], font=heading_font, fill=t['ink'], anchor='lm')
            pen.text((left, 75 + lh), heading_lines[1], font=heading_font, fill=t['ink'], anchor='lm')
            copy_top = 75 + lh + heading_font.size // 2 + 18

        avail_h = max(108, FOOT - copy_top - 12)
        col_w = 280 if cols == 2 else 590
        font, groups = _fit_body_layout(items, cols, col_w, avail_h, max_pt=21, min_pt=15, weight=600)
        rows = (len(groups) + cols - 1) // cols
        lh = font.size + 5
        count = sum(map(len, groups)) if cols == 1 else sum(max(1, len(g)) for g in groups[:rows])
        gap = max(6, min(15, (avail_h - count * lh) // max(1, rows - 1)))
        top = copy_top
        for i, group in enumerate(groups):
            px = left + (i // rows) * 310
            if i == rows:
                top = copy_top
            block_h = len(group) * lh
            pen.rectangle((px, top + 3, px + 3, top + block_h - 4), fill=t['accent_on_panel'])
            for line in group:
                pen.text((px + 16, top + lh // 2), line, font=font, fill=t['ink'], anchor='lm')
                top += lh
            top += gap
        cards.append(card)
        holds.append(max(4200, min(8300, 180 * len(' '.join(items).split()) + 1300)))

    return cards, holds, {'mode': 'slide_x', 'zone': (18, 52, 666, FOOT), 'pills': (548, 16, 656, 48)}


def _render_cinematic_spotlight(art, crop, y_crop, t, brand, cta, site, phone, pages):
    """Design 3: Cinematic Spotlight — Atmospheric blurred canvas, floating spotlight card, serif headlines."""
    blur = ImageOps.fit(crop, (1080, FOOT), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(24))
    atm = Image.blend(blur, Image.new('RGB', (1080, FOOT), t['panel_rgb']), 0.84)
    # Smooth horizontal matte veil so the editorial copy side has effortless AAA legibility
    veil = Image.new('RGB', (1080, FOOT), t['panel_rgb'])
    grad = Image.new('L', (1080, 1))
    grad.putdata([int(min(255, max(0, (x - 280) * 255 / 300))) for x in range(1080)])
    atm.paste(veil, (0, 0), grad.resize((1080, FOOT)))

    base = Image.new('RGB', SIZE, t['panel_rgb'])
    base.paste(atm, (0, 0))
    _paste_rounded_card(base, crop, (24, 16, 392, 278), 12, panel_rgb=t['panel_rgb'], border_rgb=t['accent_on_panel'], shadow=True)
    d = ImageDraw.Draw(base)

    left = 428
    _draw_brand_mark(base, d, art, y_crop, brand, left, 32, 460, t['accent_on_panel'], t['accent_on_panel'], size=13)
    _draw_footer(base, t, cta, site, phone, 'standard')

    cards, holds = [], []
    for index, (title, items, cols) in enumerate(pages):
        card = base.copy()
        pen = ImageDraw.Draw(card)
        counter = f'{index + 1:02d} / {len(pages):02d}'
        pen.text((1048, 32), counter, font=_font(13, 700), fill=t['ink_muted'], anchor='rm')

        heading_lines, heading_font = _fit_heading(title, 618, serif=True, max_pt=35, min_pt=18)
        if len(heading_lines) == 1:
            pen.text((left, 82), heading_lines[0], font=heading_font, fill=t['ink'], anchor='lm')
            copy_top = 122
        else:
            lh = heading_font.size + 4
            pen.text((left, 72), heading_lines[0], font=heading_font, fill=t['ink'], anchor='lm')
            pen.text((left, 72 + lh), heading_lines[1], font=heading_font, fill=t['ink'], anchor='lm')
            copy_top = 72 + lh + heading_font.size // 2 + 16
        pen.line([(left, copy_top - 10), (1048, copy_top - 10)], fill=t['hairline'], width=1)

        avail_h = max(106, FOOT - copy_top - 12)
        col_w = 282 if cols == 2 else 590
        font, groups = _fit_body_layout(items, cols, col_w, avail_h, max_pt=21, min_pt=15, weight=600)
        rows = (len(groups) + cols - 1) // cols
        lh = font.size + 5
        count = sum(map(len, groups)) if cols == 1 else sum(max(1, len(g)) for g in groups[:rows])
        gap = max(6, min(15, (avail_h - count * lh) // max(1, rows - 1)))
        top = copy_top
        for i, group in enumerate(groups):
            px = left + (i // rows) * 314
            if i == rows:
                top = copy_top
            cy = top + lh // 2
            # Crisp editorial chevron bullet
            pen.line([(px + 2, cy - 4), (px + 7, cy), (px + 2, cy + 4)], fill=t['accent_on_panel'], width=2)
            for line in group:
                pen.text((px + 18, top + lh // 2), line, font=font, fill=t['ink'], anchor='lm')
                top += lh
            top += gap
        cards.append(card)
        holds.append(max(4200, min(8300, 180 * len(' '.join(items).split()) + 1300)))

    return cards, holds, {'mode': 'dissolve', 'zone': (416, 16, 1080, FOOT)}


def _render_swiss_magazine(art, crop, y_crop, t, brand, cta, site, phone, pages):
    """Design 4: Swiss Grid Magazine — Precision 1px grid lines, tabular counters & numbered 01–03 rows."""
    base = Image.new('RGB', SIZE, t['panel_rgb'])
    d = ImageDraw.Draw(base)
    # Top architectural metadata rail
    d.rectangle((0, 0, 5, 47), fill=t['accent_on_panel'])
    d.line([(0, 48), (1079, 48)], fill=t['hairline'], width=1)
    d.line([(398, 0), (398, FOOT - 1)], fill=t['hairline'], width=1)
    _draw_brand_mark(base, d, art, y_crop, brand, 22, 24, 354, t['ink'], t['accent_on_panel'], size=14)
    _paste_rounded_card(base, crop, (16, 60, 382, 280), 3, panel_rgb=t['panel_rgb'], border_rgb=t['hairline'], shadow=False)
    _draw_footer(base, t, cta, site, phone, 'swiss')

    left = 424
    cards, holds = [], []
    for index, (title, items, cols) in enumerate(pages):
        card = base.copy()
        pen = ImageDraw.Draw(card)
        # Top-right Swiss scene telemetry inside metadata rail
        pen.text((1052, 24), f'SCENE {index + 1:02d} / {len(pages):02d}', font=_font(12, 700), fill=t['ink_muted'], anchor='rm')
        _draw_progress_pills(pen, len(pages), index, 938, 24, t['accent_on_panel'], t['pill_inactive'], width=86)

        heading_lines, heading_font = _fit_heading(title, 624, serif=False, max_pt=32, min_pt=18)
        if len(heading_lines) == 1:
            pen.text((left, 82), heading_lines[0], font=heading_font, fill=t['ink'], anchor='lm')
            copy_top = 114
        else:
            lh = heading_font.size + 3
            pen.text((left, 72), heading_lines[0], font=heading_font, fill=t['ink'], anchor='lm')
            pen.text((left, 72 + lh), heading_lines[1], font=heading_font, fill=t['ink'], anchor='lm')
            copy_top = 72 + lh + heading_font.size // 2 + 12

        avail_h = max(112, FOOT - copy_top - 10)
        col_w = 266 if cols == 2 else 576
        font, groups = _fit_body_layout(items, cols, col_w, avail_h, max_pt=20, min_pt=14, weight=600)
        rows = (len(groups) + cols - 1) // cols
        lh = font.size + 5
        num_font = _font(max(12, min(15, font.size - 3)), 800)
        count = sum(map(len, groups)) if cols == 1 else sum(max(1, len(g)) for g in groups[:rows])
        gap = max(8, min(16, (avail_h - count * lh) // max(1, rows)))
        top = copy_top
        for i, group in enumerate(groups):
            col_idx = i // rows
            px = left + col_idx * 316
            if i == rows:
                top = copy_top
            # Subtle Swiss horizontal rule above each numbered row
            rule_end = (px + 296) if cols == 2 else 1052
            pen.line([(px, top - 4), (rule_end, top - 4)], fill=t['hairline'], width=1)
            pen.text((px, top + lh // 2), f'{i + 1:02d}', font=num_font, fill=t['accent_on_panel'], anchor='lm')
            for line in group:
                pen.text((px + 30, top + lh // 2), line, font=font, fill=t['ink'], anchor='lm')
                top += lh
            top += gap
        cards.append(card)
        holds.append(max(4200, min(8300, 180 * len(' '.join(items).split()) + 1300)))

    return cards, holds, {'mode': 'shutter_x', 'zone': (400, 50, 1080, FOOT), 'pills': (840, 6, 1064, 44)}


def _render_angled_editorial(art, crop, y_crop, t, brand, cta, site, phone, pages):
    """Design 5: Diagonal Kinetic — Anti-aliased diagonal artwork split, angled CTA dock, curtain glide."""
    base = Image.new('RGB', SIZE, t['panel_rgb'])
    hero_w = 446
    hero_img = _frame_hero_panel(crop, t['panel_rgb'], (hero_w, FOOT))
    # 2x supersampled anti-aliased trapezoid mask for razor-smooth diagonal cut
    mask_hi = Image.new('L', (hero_w * 2, FOOT * 2), 0)
    ImageDraw.Draw(mask_hi).polygon([(0, 0), (440 * 2, 0), (380 * 2, FOOT * 2), (0, FOOT * 2)], fill=255)
    mask = mask_hi.resize((hero_w, FOOT), Image.Resampling.LANCZOS)
    base.paste(hero_img, (0, 0), mask)

    # Anti-aliased double architectural diagonal seam ribbon
    seam_hi = Image.new('RGBA', (1080 * 2, FOOT * 2), (0, 0, 0, 0))
    sd = ImageDraw.Draw(seam_hi)
    sd.polygon([(440 * 2, 0), (446 * 2, 0), (386 * 2, FOOT * 2), (380 * 2, FOOT * 2)], fill=t['accent_on_panel'] + (255,))
    sd.polygon([(450 * 2, 0), (452 * 2, 0), (392 * 2, FOOT * 2), (390 * 2, FOOT * 2)], fill=t['detail_on_panel'] + (190,))
    seam = seam_hi.resize((1080, FOOT), Image.Resampling.LANCZOS)
    base.paste(seam, (0, 0), seam)

    d = ImageDraw.Draw(base)
    left = 468
    _draw_brand_mark(base, d, art, y_crop, brand, left, 32, 430, t['ink'], t['accent_on_panel'], badge=True, size=12)
    _draw_footer(base, t, cta, site, phone, 'angled')

    cards, holds = [], []
    for index, (title, items, cols) in enumerate(pages):
        card = base.copy()
        pen = ImageDraw.Draw(card)
        _draw_progress_pills(pen, len(pages), index, 1048, 32, t['accent_on_panel'], t['pill_inactive'], width=90)

        heading_lines, heading_font = _fit_heading(title, 580, serif=False, max_pt=33, min_pt=18)
        if len(heading_lines) == 1:
            pen.text((left, 82), heading_lines[0], font=heading_font, fill=t['ink'], anchor='lm')
            copy_top = 120
        else:
            lh = heading_font.size + 4
            pen.text((left, 72), heading_lines[0], font=heading_font, fill=t['ink'], anchor='lm')
            pen.text((left, 72 + lh), heading_lines[1], font=heading_font, fill=t['ink'], anchor='lm')
            copy_top = 72 + lh + heading_font.size // 2 + 16

        avail_h = max(108, FOOT - copy_top - 12)
        col_w = 268 if cols == 2 else 556
        font, groups = _fit_body_layout(items, cols, col_w, avail_h, max_pt=20, min_pt=14, weight=600)
        rows = (len(groups) + cols - 1) // cols
        lh = font.size + 5
        count = sum(map(len, groups)) if cols == 1 else sum(max(1, len(g)) for g in groups[:rows])
        gap = max(8, min(14, (avail_h - count * lh - rows * 10) // max(1, rows - 1)))
        top = copy_top
        for i, group in enumerate(groups):
            px = left + (i // rows) * 296
            if i == rows:
                top = copy_top
            block_h = len(group) * lh
            pad_y = 5
            box_top = top - pad_y
            box_bot = top + block_h + pad_y
            row_w = 282 if cols == 2 else 580
            pen.rounded_rectangle((px, box_top, px + row_w, box_bot), radius=5, fill=t['surface'])
            pen.rectangle((px, box_top, px + 4, box_bot), fill=t['accent_on_panel'])
            for line in group:
                pen.text((px + 16, top + lh // 2), line, font=font, fill=t['ink'], anchor='lm')
                top += lh
            top += gap + pad_y * 2
        cards.append(card)
        holds.append(max(4200, min(8300, 180 * len(' '.join(items).split()) + 1300)))

    return cards, holds, {'mode': 'slide_x', 'zone': (456, 52, 1080, FOOT), 'pills': (940, 16, 1060, 48)}


def _render_bento_cards(art, crop, y_crop, t, brand, cta, site, phone, pages):
    """Design 6: Modern Studio Bento — Inset rounded showcase tile + structured Bento highlight cards."""
    base = Image.new('RGB', SIZE, t['panel_rgb'])
    _paste_rounded_card(base, crop, (18, 14, 396, 280), 14, panel_rgb=t['panel_rgb'], border_rgb=t['surface_border'], shadow=True)
    _draw_footer(base, t, cta, site, phone, 'standard')

    cards, holds = [], []
    bx0, bx1 = 412, 1060
    bw = bx1 - bx0
    for index, (title, items, cols) in enumerate(pages):
        card = base.copy()
        pen = ImageDraw.Draw(card)

        # Top Bento Hero Card (y=14..116)
        pen.rounded_rectangle((bx0, 14, bx1, 114), radius=12, fill=t['surface'], outline=t['surface_border'], width=1)
        _draw_brand_mark(card, pen, art, y_crop, brand, bx0 + 18, 36, 440, t['accent_on_panel'], t['accent_on_panel'], size=12)
        _draw_progress_pills(pen, len(pages), index, bx1 - 18, 36, t['accent_on_panel'], t['pill_inactive'], width=78)

        heading_lines, heading_font = _fit_heading(title, bw - 36, serif=True, max_pt=28, min_pt=16)
        if len(heading_lines) == 1:
            pen.text((bx0 + 18, 80), heading_lines[0], font=heading_font, fill=t['ink'], anchor='lm')
        else:
            lh = heading_font.size + 3
            pen.text((bx0 + 18, 66), heading_lines[0], font=heading_font, fill=t['ink'], anchor='lm')
            pen.text((bx0 + 18, 66 + lh), heading_lines[1], font=heading_font, fill=t['ink'], anchor='lm')

        # Lower Bento Highlight Mini-Cards (y=126..280)
        grid_top, grid_bot = 126, 280
        grid_h = grid_bot - grid_top
        n = len(items)
        use_two_cols = cols == 2 or (n >= 4 and max(_font(16, 600).getlength(s) for s in items) <= 270)
        grid_cols = 2 if use_two_cols else 1
        grid_rows = (n + grid_cols - 1) // grid_cols
        gap_x, gap_y = 10, 9
        tile_w = (bw - gap_x * (grid_cols - 1)) // grid_cols
        tile_h = max(34, (grid_h - gap_y * (grid_rows - 1)) // max(1, grid_rows))

        inner_w = tile_w - 34
        font_pt = 19 if (grid_cols == 1 and grid_rows <= 2) else (16 if grid_rows <= 3 else 14)
        for i, item in enumerate(items[:grid_cols * grid_rows]):
            if grid_cols == 2:
                r = i // 2
                c = i % 2
            else:
                r, c = i, 0
            tx0 = bx0 + c * (tile_w + gap_x)
            ty0 = grid_top + r * (tile_h + gap_y)
            tx1 = tx0 + tile_w
            ty1 = min(grid_bot, ty0 + tile_h)
            pen.rounded_rectangle((tx0, ty0, tx1, ty1), radius=10, fill=t['surface'], outline=t['surface_border'], width=1)
            bar_pad = max(8, (ty1 - ty0) // 4)
            pen.rounded_rectangle((tx0 + 10, ty0 + bar_pad, tx0 + 14, ty1 - bar_pad), radius=2, fill=t['accent_on_panel'])

            # Fit item cleanly inside this tile (1 or 2 lines)
            f = _font(font_pt, 600)
            lines = _wrap_soft(item, f, inner_w, max_lines=2 if (ty1 - ty0) >= 44 else 1)
            if len(lines) == 2 and (f.size * 2 + 6) > (ty1 - ty0 - 8):
                f = _font(max(13, font_pt - 2), 600)
                lines = _wrap_soft(item, f, inner_w, max_lines=2)
            lh = f.size + 3
            block_h = len(lines) * lh
            cy_start = (ty0 + ty1 - block_h) // 2
            for li, ln in enumerate(lines):
                pen.text((tx0 + 24, cy_start + li * lh + lh // 2), ln, font=f, fill=t['ink'], anchor='lm')

        cards.append(card)
        holds.append(max(4200, min(8300, 180 * len(' '.join(items).split()) + 1300)))

    return cards, holds, {'mode': 'lift', 'zone': (406, 10, 1070, FOOT), 'split_y': 120, 'pills': (960, 18, 1052, 54)}


def _encode_story_gif(cards, holds, t, anim):
    """Build a crisp, palette-optimized animated GIF with per-design signature motion & immutable footer."""
    # Quantize across all scene cards for smooth gradients & zero banding
    strip = Image.new('RGB', (SIZE[0], SIZE[1] * min(len(cards), 4)))
    for i, c in enumerate(cards[:4]):
        strip.paste(c, (0, i * SIZE[1]))
    pal = strip.quantize(colors=248)

    encoded, durations = [], []

    def append(frame, delay):
        encoded.append(frame.quantize(palette=pal, dither=Image.Dither.NONE))
        durations.append(delay)

    mode = anim.get('mode', 'lift')
    zx0, zy0, zx1, zy1 = anim.get('zone', (PANEL + 2, 56, 1080, FOOT))
    pills_box = anim.get('pills')
    runner_rgb = t['accent_on_panel'] if not t['is_light'] else t['detail_on_panel']

    for index, card in enumerate(cards):
        append(card, holds[index])
        if len(cards) == 1:
            # Subtle living hairline shimmer strictly on y=294..297 (keeps y=300..360 pixel-identical)
            for step in range(1, 7):
                f = card.copy()
                cursor = int(1080 * step / 6)
                ImageDraw.Draw(f).rectangle((max(0, cursor - 220), FOOT, cursor, FOOT + 2), fill=runner_rgb)
                append(f, 80)
            continue

        next_card = cards[(index + 1) % len(cards)]
        for step in range(1, 13):
            f = card.copy()
            if pills_box and step >= 6:
                f.paste(next_card.crop(pills_box), pills_box[:2])

            if mode == 'dissolve':
                # Smooth cinematic cross-dissolve + micro-lift over atmospheric backdrop
                t_norm = step / 12.0
                eased = t_norm * t_norm * (3.0 - 2.0 * t_norm)
                a_blk = card.crop((zx0, zy0, zx1, zy1))
                b_blk = next_card.crop((zx0, zy0, zx1, zy1))
                blended = Image.blend(a_blk, b_blk, eased)
                f.paste(blended, (zx0, zy0))
            elif mode == 'shutter_x':
                # Crisp Swiss mechanical wipe reveal left-to-right across the grid cell
                t_norm = step / 12.0
                eased = 1.0 - (1.0 - t_norm) ** 3
                cut = zx0 + max(1, int((zx1 - zx0) * eased))
                f.paste(next_card.crop((zx0, zy0, cut, zy1)), (zx0, zy0))
                if cut < zx1 - 2:
                    ImageDraw.Draw(f).rectangle((cut - 2, zy0, cut, zy1 - 1), fill=t['accent_on_panel'])
            elif mode == 'slide_x':
                # Kinetic horizontal slide-fade across the copy canvas
                t_norm = step / 12.0
                src = card if t_norm < 0.5 else next_card
                amount = (2 * t_norm if t_norm < 0.5 else 2 - 2 * t_norm) ** 2
                blk = src.crop((zx0, zy0, zx1, zy1))
                plain = Image.new('RGB', blk.size, t['panel_rgb'])
                f.paste(plain, (zx0, zy0))
                dx = round(amount * 34)
                moved = Image.blend(blk, plain, amount)
                if t_norm < 0.5:
                    f.paste(moved.crop((dx, 0, blk.width, blk.height)), (zx0, zy0))
                else:
                    f.paste(moved.crop((0, 0, blk.width - dx, blk.height)), (zx0 + dx, zy0))
            else:
                # Staggered vertical editorial lift (headline / top card first, then lower copy / Bento grid)
                split_y = anim.get('split_y', 124)
                for delay, top_y, bottom_y in ((0, zy0, split_y), (2, split_y, zy1)):
                    t_norm = max(0.0, min(1.0, (step - delay) / 10.0))
                    src = card if t_norm < 0.5 else next_card
                    amount = (2 * t_norm if t_norm < 0.5 else 2 - 2 * t_norm) ** 2
                    blk = src.crop((zx0, top_y, zx1, bottom_y))
                    plain = Image.new('RGB', blk.size, t['panel_rgb'])
                    f.paste(plain, (zx0, top_y))
                    dy = round(amount * 24)
                    moved = Image.blend(blk, plain, amount)
                    if t_norm < 0.5:
                        f.paste(moved.crop((0, dy, blk.width, blk.height)), (zx0, top_y))
                    else:
                        f.paste(moved.crop((0, 0, blk.width, blk.height - dy)), (zx0, top_y + dy))

            # Hairline progress runner strictly on y=294..296 (above y=300 so contact dock stays immutable)
            cursor = int(1080 * step / 12)
            ImageDraw.Draw(f).rectangle((max(0, cursor - 180), FOOT, cursor, FOOT + 2), fill=runner_rgb)
            append(f, 58)

    out = BytesIO()
    encoded[0].save(out, 'GIF', save_all=True, append_images=encoded[1:], loop=0, duration=durations, optimize=False)
    return out.getvalue()


_DESIGN_RENDERERS = {
    'editorial_split': _render_editorial_split,
    'mirror_stage': _render_mirror_stage,
    'cinematic_spotlight': _render_cinematic_spotlight,
    'swiss_magazine': _render_swiss_magazine,
    'angled_editorial': _render_angled_editorial,
    'bento_cards': _render_bento_cards,
}


def render_story(art, raw):
    if not raw or len(raw) > 18000:
        raise ValueError('Review the recognised details before generating the banner.')
    script = json.loads(raw)
    if not isinstance(script, dict):
        raise ValueError('Invalid ad details.')
    palette = script['palette']
    if not isinstance(palette, list) or len(palette) != 3 or not all(re.fullmatch('#[a-fA-F0-9]{6}', c) for c in palette):
        raise ValueError('Select three colours.')
    brand, cta, site = [script[k].strip() for k in ('brand', 'action', 'site')]
    phones = script['phones']
    if not isinstance(phones, list) or not all(isinstance(p, str) for p in phones):
        raise ValueError('Check the contact numbers.')
    phone = '    /    '.join(phones)
    if not isinstance(script['pages'], list) or len(script['pages']) > 8:
        raise ValueError('Choose up to eight scenes.')
    if max(map(len, (brand, cta, site, phone))) > 120:
        raise ValueError('Shorten the brand name, button or contact line.')
    x, y, r, b = script['hero']
    if not (0 <= x < r <= 1 and 0 <= y < b <= 1):
        raise ValueError('Adjust the artwork bounds.')
    crop = art.crop((int(x * art.width), int(y * art.height), round(r * art.width), round(b * art.height)))
    if min(crop.size) < 5:
        raise ValueError('Choose a larger artwork area.')
    pages = list(_pages(script['pages']))
    if not 1 <= len(pages) <= 8:
        raise ValueError('Use one to eight scenes. Group shorter items or remove duplicates.')

    requested_design = str(script.get('design') or '').strip().lower()
    if requested_design in _DESIGN_RENDERERS:
        design_id = requested_design
    elif requested_design == 'auto':
        design_id = pick_design(
            art,
            brand=brand,
            title=pages[0][0],
            variation=script.get('variation', 0),
            exclude=script.get('exclude_design'),
        )
    else:
        design_id = 'editorial_split'

    tokens = _theme_tokens(*palette)
    renderer = _DESIGN_RENDERERS[design_id]
    cards, holds, anim = renderer(art, crop, y, tokens, brand, cta, site, phone, pages)
    return _encode_story_gif(cards, holds, tokens, anim)
