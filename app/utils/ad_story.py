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


def _hex_to_rgb(value):
    s = value.lstrip('#')
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_to_hex(rgb):
    return '#%02x%02x%02x' % tuple(max(0, min(255, int(round(v)))) for v in rgb)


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


def _adjust_lightness(rgb, target_v=None, min_contrast_against=None, min_ratio=5.5, lighten=True):
    h, s, v = colorsys.rgb_to_hsv(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    if target_v is not None:
        v = max(0.0, min(1.0, target_v))
    out = tuple(int(round(x * 255)) for x in colorsys.hsv_to_rgb(h, s, v))
    if min_contrast_against is None:
        return out
    for _ in range(28):
        if _contrast_ratio(out, min_contrast_against) >= min_ratio:
            return out
        if lighten:
            v = min(1.0, v + 0.045)
            if v >= 0.98:
                s = max(0.08, s - 0.08)
        else:
            v = max(0.04, v - 0.04)
        out = tuple(int(round(x * 255)) for x in colorsys.hsv_to_rgb(h, s, v))
    return out


def _palette(image):
    swatch = image.resize((120, 120)).quantize(colors=24).convert('RGB')
    colours = sorted(swatch.getcolors(), reverse=True)

    def hue(c):
        return colorsys.rgb_to_hsv(c[0] / 255.0, c[1] / 255.0, c[2] / 255.0)[0]

    def chroma(c):
        return max(c) - min(c)

    dark = next((c for _, c in colours if _perceived_light(c) < 88 and max(c) < 135 and chroma(c) > 22), None)
    dark = dark or next((c for _, c in colours if _perceived_light(c) < 88 and max(c) < 135), None)
    if dark is None:
        chromatic = [c for _, c in colours if chroma(c) > 35]
        if chromatic:
            dark = _adjust_lightness(chromatic[0], target_v=0.19)
        else:
            dark = (16, 22, 34)
    # Guarantee crisp WCAG AAA contrast for white body copy on the panel
    if _contrast_ratio(dark, (255, 255, 255)) < 7.0:
        dark = _adjust_lightness(dark, min_contrast_against=(255, 255, 255), min_ratio=7.2, lighten=False)

    bright = [
        (n, c) for n, c in colours
        if _perceived_light(c) > _perceived_light(dark) + 85 and chroma(c) > 38
    ]
    bright.sort(
        key=lambda pair: (pair[0] ** 0.35) * chroma(pair[1]) * (1.8 if _contrast_ratio(pair[1], dark) >= 4.5 else 0.7),
        reverse=True,
    )
    accent = bright[0][1] if bright else (242, 200, 68)
    # Guarantee accent pops sharply on dark panel AND holds dark text on the contact strip
    if _contrast_ratio(accent, dark) < 5.5:
        accent = _adjust_lightness(accent, min_contrast_against=dark, min_ratio=5.8, lighten=True)
    if accent == dark:
        accent = (242, 242, 242)

    detail = next(
        (c for _, c in bright if min(abs(hue(c) - hue(accent)), 1 - abs(hue(c) - hue(accent))) > 0.08),
        None,
    )
    if detail is None:
        # Build a clean complementary highlight tint from accent
        ah, asat, aval = colorsys.rgb_to_hsv(accent[0] / 255.0, accent[1] / 255.0, accent[2] / 255.0)
        detail = tuple(int(round(x * 255)) for x in colorsys.hsv_to_rgb((ah + 0.14) % 1.0, max(0.35, asat * 0.78), min(1.0, max(0.75, aval))))
    if _contrast_ratio(detail, dark) < 3.4:
        detail = _adjust_lightness(detail, min_contrast_against=dark, min_ratio=3.8, lighten=True)
    return [_rgb_to_hex(c) for c in (dark, accent, detail)]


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


def analyse(art, raw, use_ai=False):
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

    base = dict(
        brand=brand,
        action=action,
        site=site,
        phones=list(dict.fromkeys(phones)),
        pages=pages,
        hero=hero,
        palette=_palette(art),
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
            return enhance_flyer_analysis(art, ordered, base)
        except Exception:
            pass
    return base


@lru_cache(maxsize=90)
def _font(size, weight=700):
    return ImageFont.truetype(str(FONTS / f'Inter-{weight}-normal.ttf'), size)


def _fit(text, width, size, minimum=14, weight=700):
    for pt in range(size, minimum - 1, -1):
        font = _font(pt, weight)
        if font.getlength(text) <= width:
            return font
    raise ValueError('Shorten the line “' + text[:36] + '…” or move part to a new line.')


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


def _fit_heading(title, width):
    """Fit a scene heading on 1 crisp line if possible, or wrap cleanly to 2 lines."""
    for pt in range(38, 22, -1):
        font = _font(pt, 800)
        if font.getlength(title) <= width:
            return [title], font
    for pt in range(28, 17, -1):
        font = _font(pt, 800)
        try:
            wrapped = _wrap(title, font, width)
        except ValueError:
            continue
        if len(wrapped) <= 2:
            return wrapped, font
    font = _fit(title, width, 24, 16, 800)
    return [title], font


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


def _frame_hero_panel(crop, panel_rgb):
    """Compose the 402x294 hero artwork cleanly without jarring edge seams."""
    hero = ImageOps.contain(crop, (PANEL, FOOT), Image.Resampling.LANCZOS)
    hx, hy = (PANEL - hero.width) // 2, (FOOT - hero.height) // 2
    # Check if crop borders are uniform flat color or rich photographic/gradient artwork
    tiny = crop.resize((24, 24), Image.Resampling.BOX)
    corner = tiny.getpixel((0, 0))
    uniform = sum(max(abs(a - b) for a, b in zip(px, corner)) < 18 for px in tiny.getdata()) > 160
    if uniform or (hx == 0 and hy == 0):
        frame = Image.new('RGB', (PANEL, FOOT), corner)
    else:
        blur_bg = ImageOps.fit(crop, (PANEL, FOOT), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(14))
        frame = Image.blend(blur_bg, Image.new('RGB', (PANEL, FOOT), panel_rgb), 0.58)
    frame.paste(hero, (hx, hy))
    return frame


def render_story(art, raw):
    if not raw or len(raw) > 18000:
        raise ValueError('Review the recognised details before generating the banner.')
    script = json.loads(raw)
    if not isinstance(script, dict):
        raise ValueError('Invalid ad details.')
    palette = script['palette']
    if not isinstance(palette, list) or len(palette) != 3 or not all(re.fullmatch('#[a-fA-F0-9]{6}', c) for c in palette):
        raise ValueError('Select three colours.')
    navy, gold, blue = palette
    navy_rgb, gold_rgb, blue_rgb = _hex_to_rgb(navy), _hex_to_rgb(gold), _hex_to_rgb(blue)
    panel_ink = '#ffffff' if _perceived_light(navy_rgb) < 148 else '#111827'
    strip_ink = (
        navy if _contrast_ratio(navy_rgb, gold_rgb) >= 4.2
        else ('#111827' if _perceived_light(gold_rgb) >= 135 else '#ffffff')
    )
    cta_bg = navy if _contrast_ratio(navy_rgb, gold_rgb) >= 3.2 else ('#111827' if _perceived_light(gold_rgb) >= 135 else '#ffffff')
    cta_ink = '#ffffff' if _perceived_light(_hex_to_rgb(cta_bg)) < 148 else '#111827'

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

    base = Image.new('RGB', SIZE, navy)
    d = ImageDraw.Draw(base)
    hero_panel = _frame_hero_panel(crop, navy_rgb)
    base.paste(hero_panel, (0, 0))
    # Subtle crisp divider between artwork and editorial panel
    d.rectangle((PANEL - 2, 0, PANEL, FOOT - 1), fill=gold)

    left = PANEL + 34
    for i in range(3):
        a = left + i * 9
        d.polygon([(a, 46), (a + 6, 46), (a + 12, 28), (a + 6, 28)], fill=blue if i == 2 else gold)
    logo = _wordmark(art, y) if not brand else None
    if logo:
        base.paste(logo, (left + 46, 37 - logo.height // 2), logo)
    else:
        brand_color = gold if _contrast_ratio(gold_rgb, navy_rgb) >= 3.5 else panel_ink
        d.text((left + 46, 37), brand.upper(), font=_fit(brand.upper(), 436, 17, 13, 800), fill=brand_color, anchor='lm')

    # Persistent high-contrast action & contact strip (y=300..360 stays pixel-identical across all frames)
    d.rectangle((0, FOOT, 1079, 359), fill=gold)
    start = 30
    if cta:
        cta_font = _fit(cta, 178, 20, 14, 700)
        cta_w = max(142, min(226, int(cta_font.getlength(cta)) + 60))
        cta_right = 18 + cta_w
        d.rounded_rectangle((18, FOOT + 10, cta_right, 349), radius=23, fill=cta_bg)
        d.text((18 + (cta_w - 22) // 2, 326), cta, font=cta_font, anchor='mm', fill=cta_ink)
        ax = cta_right - 30
        d.line([(ax - 8, 332), (ax + 4, 320), (ax - 6, 320)], fill=cta_ink, width=3)
        d.line([(ax + 4, 320), (ax + 4, 330)], fill=cta_ink, width=3)
        start = cta_right + 22
    avail = 1054 - start
    if site and phone:
        site_w = min(390, int(avail * 0.46))
        phone_w = avail - site_w - 20
        d.text((start, 326), site, font=_fit(site, site_w, 22, 13, 700), anchor='lm', fill=strip_ink)
        d.text((1054, 326), phone, font=_fit(phone, phone_w, 21, 13, 700), anchor='rm', fill=strip_ink)
    elif site:
        d.text((start, 326), site, font=_fit(site, avail, 23, 14, 700), anchor='lm', fill=strip_ink)
    elif phone:
        d.text((1054, 326), phone, font=_fit(phone, avail, 22, 14, 700), anchor='rm', fill=strip_ink)

    cards, holds = [], []
    bullet_color = gold if _contrast_ratio(gold_rgb, navy_rgb) >= 3.2 else panel_ink
    for index, (title, items, cols) in enumerate(pages):
        card = base.copy()
        pen = ImageDraw.Draw(card)
        # Sleek scene progress indicators in top right
        total_w = 104
        gap_w = 5
        pill_w = (total_w - gap_w * max(0, len(pages) - 1)) / max(1, len(pages))
        for i in range(len(pages)):
            px = 946 + i * (pill_w + gap_w)
            active = i == index
            pen.rounded_rectangle(
                (px, 34 if active else 35, px + pill_w, 40 if active else 39),
                radius=3,
                fill=gold if active else blue,
            )

        heading_lines, heading_font = _fit_heading(title, 608)
        if len(heading_lines) == 1:
            pen.text((left, 88), heading_lines[0], font=heading_font, fill=panel_ink, anchor='lm')
            rule_y = 115
            copy_top = 132
        else:
            lh_head = heading_font.size + 4
            pen.text((left, 76), heading_lines[0], font=heading_font, fill=panel_ink, anchor='lm')
            pen.text((left, 76 + lh_head), heading_lines[1], font=heading_font, fill=panel_ink, anchor='lm')
            rule_y = 76 + lh_head + heading_font.size // 2 + 8
            copy_top = rule_y + 14
        pen.rounded_rectangle((left, rule_y, left + 46, rule_y + 3), radius=1, fill=bullet_color)

        avail_h = max(110, FOOT - copy_top - 10)
        rows = (len(items) + cols - 1) // cols
        if cols == 2:
            font = _fit(max(items, key=lambda s: _font(21, 600).getlength(s)), 278, 21, 16, 600)
            groups = [[s] for s in items]
        else:
            font = _font(17, 600)
            groups = [_wrap(s, font, 576) for s in items]
            for pt in range(25, 16, -1):
                cand_font = _font(pt, 600)
                try:
                    cand_groups = [_wrap(s, cand_font, 576) for s in items]
                except ValueError:
                    continue
                total_lines = sum(map(len, cand_groups))
                fits = total_lines <= min(6, avail_h // (pt + 5))
                orphan = any(len(g) > 1 and len(g[-1].split()) == 1 for g in cand_groups)
                font, groups = cand_font, cand_groups
                if fits and not orphan:
                    break
                if fits and pt <= 19:
                    break
        line_height = font.size + 4
        count = sum(map(len, groups)) if cols == 1 else rows
        gap = max(6, min(16, (avail_h - count * line_height) // max(1, rows - 1)))
        top = copy_top
        for i, group in enumerate(groups):
            px = left + (i // rows) * 314
            if i == rows:
                top = copy_top
            cy = top + line_height // 2
            pen.rounded_rectangle((px, cy - 4, px + 9, cy + 5), radius=2, fill=bullet_color)
            for line in group:
                pen.text((px + 22, top + line_height // 2), line, font=font, fill=panel_ink, anchor='lm')
                top += line_height
            top += gap
        cards.append(card)
        holds.append(max(4200, min(8300, 180 * len(' '.join(items).split()) + 1300)))

    # Start on a complete frame for paused clients. Stagger heading, copy and progress pills
    # while keeping the original artwork and bottom contact strip (y=300..360) pixel-identical.
    pal = cards[0].quantize(colors=248)
    encoded, durations = [], []

    def append(frame, delay):
        encoded.append(frame.quantize(palette=pal, dither=Image.Dither.NONE))
        durations.append(delay)

    for index, card in enumerate(cards):
        append(card, holds[index])
        if len(cards) == 1:
            # Subtle living accent sweep even on a single-scene flyer so GIF animates cleanly
            for step in range(1, 7):
                f = card.copy()
                cursor = int(1080 * step / 6)
                ImageDraw.Draw(f).rectangle((max(0, cursor - 220), FOOT, cursor, FOOT + 3), fill=blue)
                append(f, 80)
            continue
        next_card = cards[(index + 1) % len(cards)]
        for step in range(1, 13):
            f = card.copy()
            if step >= 6:
                f.paste(next_card.crop((940, 22, 1060, 55)), (940, 22))
            for delay, top_y, bottom_y in ((0, 58, 124), (2, 124, FOOT)):
                t = max(0.0, min(1.0, (step - delay) / 10.0))
                source = card if t < 0.5 else next_card
                amount = (2 * t if t < 0.5 else 2 - 2 * t) ** 2
                block = source.crop((PANEL + 2, top_y, 1080, bottom_y))
                plain = Image.new('RGB', block.size, navy)
                f.paste(plain, (PANEL + 2, top_y))
                offset = round(amount * 26)
                moved = Image.blend(block, plain, amount)
                if t < 0.5:
                    moved = moved.crop((0, offset, block.width, block.height))
                    f.paste(moved, (PANEL + 2, top_y))
                else:
                    moved = moved.crop((0, 0, block.width, block.height - offset))
                    f.paste(moved, (PANEL + 2, top_y + offset))
            # Sweep an accent strictly on y=294..297 (above y=300 so contact strip stays immutable)
            cursor = int(1080 * step / 12)
            ImageDraw.Draw(f).rectangle((max(0, cursor - 175), FOOT, cursor, FOOT + 3), fill=blue)
            append(f, 60)

    out = BytesIO()
    encoded[0].save(out, 'GIF', save_all=True, append_images=encoded[1:], loop=0, duration=durations, optimize=False)
    return out.getvalue()
