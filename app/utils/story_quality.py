"""Keep AI Desk drafts grounded and prevent generated editorial notes from publishing."""

from difflib import SequenceMatcher
from html import escape, unescape
from html.parser import HTMLParser
import re


MAX_SOURCE_CHARS = 18_000
MAX_SOURCE_PARAGRAPHS = 42
MIN_SOURCE_WORDS = 140
MIN_SOURCE_PARAGRAPHS = 2

_WORD = re.compile(r"[\w]+(?:['’.-][\w]+)*", re.UNICODE)
_MISSING_QUOTE = re.compile(
    r"(?:no (?:direct )?(?:quotes?|quotations?) (?:(?:was|were|is|are) )?"
    r"(?:(?:available|provided|included|found|given|supplied|reported|present|mentioned|stated)"
    r"(?: (?:in|from|by) (?:the )?(?:(?:provided|original) )?(?:source(?: text| article| report| material)?|article|report|material))?"
    r"|(?:in|from) (?:the )?(?:source(?: text| article| report| material)?|article|report))"
    r"|(?:direct )?quotes? (?:not available|unavailable|not provided)"
    r"|not applicable|none|n/?a|—|–|-)",
    re.I,
)


def _plain(value):
    return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]+>', '', value))).strip() if isinstance(value, str) else ''


def _words(value):
    return _WORD.findall(value.casefold())


def is_quote_placeholder(value):
    """Only recognize standalone editorial placeholders, not arbitrary prose."""
    text = _plain(value).strip('“”"\'().!?:; ').strip()
    return bool(text and _MISSING_QUOTE.fullmatch(text))


_NEWSROOM_CREDIT_RE = re.compile(
    r'reporting\s+compiled\s+and\s+adapted\s+by\s+psg\s+global\s+media\s+newsroom',
    re.I,
)

# Inline advert / promo / rival-outlet spam glued onto the end of sentences
_INLINE_JUNK_SPLIT_RE = re.compile(
    r'(?:'
    r'(?:\s*Advertisement){1,3}\s*$'
    r'|\s*Make\s+PUNCH\s+part\s+of\b.*$'
    r'|\s*Follow\s+(?:The\s+)?(?:Punch|Vanguard|Premium\s+Times|Daily\s+Post|Channels|Guardian|BBC|CNN)\b.*$'
    r'|\s*Stay\s+(?:informed|in\s+the\s+know)[\s—–-]+(?:and\s+ahead|fast\.|get\s+instant).*$'
    r'|\s*(?:Read\s+Also|Also\s+Read|Related\s+News|Related\s+Stories|See\s+Also|More\s+on\s+this\s+story)\s*:.*$'
    r'|\s*Photo\s+credit\s*:.*$'
    r'|\s*Image\s+source\s*[,:].*$'
    r'|\s*Kindly\s+share\s+this\s+story\b.*$'
    r')',
    re.I | re.S,
)

# Whole paragraphs that are adverts, affiliate spam, newsletter plugs, or other sites' related-link teasers
_DROP_PARAGRAPH_RE = re.compile(
    r'(?:'
    r'^\s*(?:read\s+also|also\s+read|read\s+more|also\s+watch|see\s+also|related\s+(?:news|stories|articles|topics|posts)|'
    r'more\s+on\s+this\s+story|more\s+from\s+(?:bbc|cnn|punch|vanguard|guardian|channels|sky)|'
    r'share\s+this|subscribe\s+to|sign\s+(?:in|up)\s+(?:to|for)|continue\s+reading|'
    r'advertisement|sponsored\s+content|promoted\s+content|all\s+rights\s+reserved|'
    r'follow\s+us\s+on|read\s+the\s+full\s+story|click\s+here|photo\s+credit|image\s+source|file\s+photo|'
    r'watch\s+live|listen\s+live|watch\s*:|listen\s*:|live\s+text)\b'
    r'|news\s+flash\s*:\s*nigerians\s+can\s+now\s+earn'
    r'|profitable\s+forex\s*,\s*crypto\s+and\s+binary\s+trading'
    r'|premium\s+domains\s*,\s*monthly\s+salary\s+is\s+no\s+longer\s+enough'
    r'|manage\s+your\s+forex\s*,\s*cryptocurrency\s+and\s+binary\s+options'
    r'|follow\s+the\s+punch\s+newspaper\s+on\s+whatsapp'
    r'|join\s+our\s+(?:whatsapp|telegram)\s+channel'
    r'|punch\s+news\s+app\b|download\s+the\s+(?:bbc|punch|vanguard|channels|cnn)\s+(?:news\s+)?app'
    r'|download\s+now\s+and\s+never\s+miss\s+a\s+beat'
    r'|bbc\s+is\s+not\s+responsible\s+for\s+the\s+content\s+of\s+external\s+sites'
    r'|get\s+the\s+latest\s+(?:breaking\s+)?news\s+delivered\s+to\s+your\s+inbox'
    r'|sign\s+up\s+for\s+(?:our|the)\s+(?:free\s+)?(?:morning|daily|weekly)?\s*newsletter'
    r'|you\s+may\s+also\s+(?:like|be\s+interested\s+in)\b'
    r'|kindly\s+share\s+this\s+story'
    r'|copyright\s*©|©\s*\d{4}\s+(?:punch|vanguard|bbc|cnn|channels|premium\s+times|thisday|guardian)'
    r')',
    re.I,
)


_KICKER_ELLIPSIS_RE = re.compile(r'^(?:\.{2,}|…)\s*')


def scrub_editorial_paragraph(text: str) -> str:
    """Strip inline adverts, newsletter plugs, rival-site related links, and broken sub-kickers from prose."""
    cleaned = _plain(text)
    if not cleaned:
        return ''
    # Drop short Nigerian newspaper ellipsis sub-kickers (e.g. '...Presidential Air Fleet commander – Onanuga')
    if _KICKER_ELLIPSIS_RE.match(cleaned):
        stripped_k = _KICKER_ELLIPSIS_RE.sub('', cleaned).strip()
        if len(_words(stripped_k)) <= 18 or re.search(r'[—–-]\s*[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\s*$', stripped_k):
            return ''
        cleaned = stripped_k
    if _NEWSROOM_CREDIT_RE.search(cleaned) or _DROP_PARAGRAPH_RE.search(cleaned):
        return ''
    # Remove glued ad markers like '...Nigeria.”AdvertisementAdvertisement'
    cleaned = re.sub(r'(?<=[.!?…”"\'\)])\s*(?:Advertisement)+(?=\s|$)', '', cleaned, flags=re.I)
    cleaned = _INLINE_JUNK_SPLIT_RE.sub('', cleaned).strip()
    if not cleaned or _DROP_PARAGRAPH_RE.search(cleaned):
        return ''
    return cleaned


def clean_editor_block(block):
    """Keep inline editorial formatting and safe links in both preview and publication."""
    from bleach import clean

    def inline(value):
        if not isinstance(value, str) or '<' not in value:
            return value
        return clean(value, tags=['a', 'b', 'strong', 'i', 'em', 'u', 's', 'br', 'sub', 'sup'],
                     attributes={'a': ['href', 'title']}, protocols=['http', 'https', 'mailto'], strip=True)

    if block.get('type') in ('paragraph', 'text'):
        return dict(block, content=inline(block.get('content', '')))
    if block.get('type') == 'list' and isinstance(block.get('items'), list):
        return dict(block, items=[inline(item) for item in block['items']])
    return block


def is_unplayable_video_url(url: str) -> bool:
    """Reject empty URLs, Akamai multi-bitrate .csmil/HLS fragments, and broken non-playable streams."""
    u = (url or '').strip()
    if not u:
        return True
    low = u.lower()
    if any(bad in low for bad in ('.csmil', ',avc_', 'hlsvod.', '.m3u8')):
        return True
    return False


def public_story_blocks(blocks):
    for block in blocks or ():
        if not isinstance(block, dict):
            continue
        kind = block.get('type')
        if kind == 'video' and is_unplayable_video_url(block.get('url')):
            continue
        if kind == 'paragraph':
            raw_content = block.get('content')
            plain = _plain(raw_content)
            if _NEWSROOM_CREDIT_RE.search(plain) or _DROP_PARAGRAPH_RE.search(plain):
                continue
        if kind in ('quote', 'pullquote'):
            text = block.get('text' if kind == 'quote' else 'content')
            if not _plain(text) or is_quote_placeholder(text):
                continue
            if kind == 'quote' and is_quote_placeholder(block.get('attribution')):
                block = {k: v for k, v in block.items() if k != 'attribution'}
        yield clean_editor_block(block)


_SKIP_TAGS = frozenset({'aside', 'footer', 'header', 'nav', 'script', 'style', 'template',
                       'iframe', 'noscript', 'form', 'svg', 'button', 'dialog', 'figure', 'figcaption'})
_VOID_TAGS = frozenset({'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link',
                       'meta', 'param', 'source', 'track', 'wbr'})
_NON_EDITORIAL = re.compile(
    r'(?:^|[\s_-])(?:advert(?:isement)?|adslot|ad-?unit|ad-?box|ad-?wrap|ad-?container|adsbygoogle|dfp|taboola|outbrain|mgid|'
    r'sponsored|promoted|promo|recommendations|recommended|related|also-?read|read-?also|read-?more|more-?stories|more-?on|'
    r'see-?also|trending|most-?read|popular-?posts|cookie-?banner|comment-?section|comments|newsletter|subscribe|signup|sign-?up|'
    r'paywall-?content|paywalled-?content|registration-?wall|whatsapp|telegram|social-?share|share-?bar|share-?buttons|'
    r'author-?bio|author-?box|post-?tags|tag-?list|topic-?list|breadcrumb|widget|sidebar|inline-?link|links-?list|'
    r'media-?caption|image-?caption|caption)(?:$|[\s_-])', re.I
)
_BOILERPLATE = _DROP_PARAGRAPH_RE


class _StoryReader(HTMLParser):
    """Gather visible article paragraphs and explicitly attributed block quotes."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.sections = [('document', [])]

    def handle_starttag(self, tag, attrs):
        if tag in _VOID_TAGS:
            if tag == 'br':
                self.handle_data(' ')
            return
        if tag == 'p' and self.stack and self.stack[-1]['tag'] == 'p':
            self.handle_endtag('p')
        attrs = dict(attrs)
        attr_blob = f"{attrs.get('class') or ''} {attrs.get('id') or ''} {attrs.get('data-component') or ''} {attrs.get('data-testid') or ''}"
        hidden = (
            (bool(self.stack) and self.stack[-1]['hidden']) or tag in _SKIP_TAGS
            or 'hidden' in attrs or attrs.get('aria-hidden') == 'true'
            or bool(re.search(r'(?:display\s*:\s*none|visibility\s*:\s*hidden)', attrs.get('style') or '', re.I))
            or bool(_NON_EDITORIAL.search(attr_blob))
        )
        section = self.stack[-1]['section'] if self.stack else 0
        if not hidden and tag in ('article', 'main'):
            section = len(self.sections)
            self.sections.append((tag, []))
        self.stack.append({'tag': tag, 'hidden': hidden, 'section': section, 'text': [], 'citation': []})

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID_TAGS:
            self.handle_endtag(tag)

    def handle_data(self, data):
        if not (self.stack and not self.stack[-1]['hidden']):
            return
        in_cite = any(frame['tag'] == 'cite' for frame in self.stack)
        for frame in self.stack:
            if frame['tag'] == 'blockquote':
                frame['citation' if in_cite else 'text'].append(data)
            elif frame['tag'] == 'p' and not in_cite and not any(outer['tag'] == 'blockquote' for outer in self.stack):
                frame['text'].append(data)

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i]['tag'] == tag:
                for frame in self.stack[i:]:
                    if not frame['hidden'] and frame['tag'] in ('p', 'blockquote'):
                        text = scrub_editorial_paragraph(''.join(frame['text']))
                        cite = _plain(''.join(frame['citation']))
                        if len(_words(text)) >= 6:
                            self.sections[frame['section']][1].append((text, cite))
                del self.stack[i:]
                break


# Inline quotations only qualify with explicit nearby attribution to a named
# speaker. Avoid guessing an identity from a previous paragraph or from a label.
_ATTRIBUTED_NAME = r"[A-Z][\w.'’\-]+(?:\s+(?:[A-Z][\w.'’\-]+|of|the|and|de|van)){1,6}"
_REPORTED = r'(?:said|told|stated|added|wrote|explained|announced|warned|asked|recalled)'
_DIRECT_QUOTED = re.compile(r'“[^”\n]+”|"[^"\n]+"')
_INLINE_QUOTED = re.compile(r'“([^”]{12,450})”|"([^"]{12,450})"')
_ATTR_AFTER = re.compile(rf'^\s*[,;—–-]*\s*(?:({_ATTRIBUTED_NAME})\s+{_REPORTED}\b|{_REPORTED}\s+({_ATTRIBUTED_NAME})(?=\s*[,.;:]|\s+(?:in|on|at|during|after)\b|$))')
_ATTR_BEFORE = re.compile(rf'\b({_ATTRIBUTED_NAME})\s+{_REPORTED}\s*[,;:]?\s*$')


def _quote_evidence(paragraphs):
    quotes = []
    seen = set()
    total_quote_words = 0

    def add(text, attribution):
        nonlocal total_quote_words
        text = _plain(text).strip('“”"')
        attribution = _plain(attribution).strip('—–- ')
        key = ' '.join(_words(text))
        words = len(key.split())
        if not (5 <= words <= 22) or total_quote_words + words > 24 or len(attribution) not in range(3, 121):
            return
        if not key or key in seen or is_quote_placeholder(text) or is_quote_placeholder(attribution):
            return
        seen.add(key)
        quotes.append({'quote_id': len(quotes) + 1, 'text': text, 'attribution': attribution})
        total_quote_words += words

    for paragraph, cite in paragraphs:
        if cite:
            add(paragraph, cite)
        for found in _INLINE_QUOTED.finditer(paragraph):
            name = _ATTR_AFTER.match(paragraph[found.end():])
            attribution = next((item for item in name.groups() if item), '') if name else ''
            if not attribution:
                name = _ATTR_BEFORE.search(paragraph[:found.start()])
                attribution = name.group(1) if name else ''
            if attribution:
                add(found.group(1) or found.group(2), attribution)
    return quotes


def extract_readable_story(html):
    """Use visible publisher prose, not hidden paywall fields or navigation."""
    reader = _StoryReader()
    reader.feed(html)
    reader.close()
    if reader.stack:
        reader.handle_endtag(reader.stack[0]['tag'])
    ranked = []
    for kind, blocks in reader.sections:
        unique = {}
        size = 0
        for text, cite in blocks:
            key = tuple(_words(text))
            if key in unique:
                continue
            if size + len(text) + 2 > MAX_SOURCE_CHARS or len(unique) >= MAX_SOURCE_PARAGRAPHS:
                break
            unique[key] = (text, cite)
            size += len(text) + 2
        eligible = list(unique.values())
        word_count = sum(len(key) for key in unique)
        ranked.append((kind, word_count, eligible))
    # Prefer real article markup, including thin articles: never replace a
    # publisher's teaser with unrelated text from the surrounding document.
    article_candidates = [entry for entry in ranked if entry[0] == 'article' and entry[2]]
    substantial = [entry for entry in article_candidates if entry[1] >= MIN_SOURCE_WORDS]
    main_candidates = [entry for entry in ranked if entry[0] == 'main' and entry[2]]
    choices = substantial or (main_candidates if not article_candidates else article_candidates) or ranked
    _, _, paragraphs = max(choices, key=lambda entry: entry[1])
    return paragraphs, _quote_evidence(paragraphs)


def source_word_count(detail):
    return len(_words(detail.get('text') or ''))


def has_enough_source(detail):
    # A syndicated title/description can inform a scanner, not a publishable
    # rewrite. A fully provided feed body is distinct from its short excerpt.
    if detail.get('source_kind') in ('excerpt', 'unavailable', 'restricted'):
        return False
    distinct_paragraphs = set()
    for part in re.split(r'\n\s*\n', detail.get('text') or ''):
        tokens = _words(part)
        if len(tokens) >= 10:
            distinct_paragraphs.add(tuple(tokens))
    return len(distinct_paragraphs) >= MIN_SOURCE_PARAGRAPHS and sum(map(len, distinct_paragraphs)) >= MIN_SOURCE_WORDS


def editorial_depth(detail):
    words = source_word_count(detail)
    if words >= 650:
        return '500–750 words across 10–15 distinct paragraphs', 280, 6
    if words >= 400:
        return '350–550 words across 8–12 distinct paragraphs', 240, 5
    if words >= 220:
        return '240–350 words across 6–9 distinct paragraphs', 165, 4
    return 'a concise 140–220 word story with at least five distinct paragraphs', 110, 4


def depth_gap(detail, clean_blocks):
    _, word_floor, paragraph_floor = editorial_depth(detail)
    paragraphs = [_words(_plain(b.get('content'))) for b in clean_blocks if b['type'] == 'paragraph']
    words = sum(map(len, paragraphs))
    substantial = sum(len(p) >= 12 for p in paragraphs)
    if words >= word_floor and substantial >= paragraph_floor:
        return ''
    return (f'The body has {words} words and {substantial} substantial paragraphs; '
            f'this source requires at least {word_floor} body words and {paragraph_floor} distinct '
            'paragraphs of at least 12 words each, excluding headlines, quotes and credits.')


def _shingles(words, n):
    return {tuple(words[i:i+n]) for i in range(len(words) - n + 1)}


_NUMBER = re.compile(r"(?<!\w)\d{1,3}(?:,\d{3})+(?:\.\d+)?%?|(?<!\w)\d+(?:\.\d+)?%?(?!\w)")
_WORD_NUMBERS = {
    'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4', 'five': '5',
    'six': '6', 'seven': '7', 'eight': '8', 'nine': '9', 'ten': '10',
    'eleven': '11', 'twelve': '12', 'thirteen': '13', 'fourteen': '14', 'fifteen': '15',
    'sixteen': '16', 'seventeen': '17', 'eighteen': '18', 'nineteen': '19',
    'twenty': '20', 'thirty': '30', 'forty': '40', 'fifty': '50',
    'sixty': '60', 'seventy': '70', 'eighty': '80', 'ninety': '90',
    'first': '1', 'second': '2', 'third': '3', 'fourth': '4', 'fifth': '5',
}


def _numbers(value, include_words=False):
    found = set()
    for m in _NUMBER.finditer(value):
        raw = m.group().replace(',', '')
        found.add(raw)
        if raw.endswith('%'):
            found.add(raw[:-1])
        else:
            found.add(raw + '%')
    if include_words:
        for w in _words(value):
            if w in _WORD_NUMBERS:
                num = _WORD_NUMBERS[w]
                found.add(num)
                found.add(num + '%')
    return found


def _strip_short_scare_quotes(text: str) -> str:
    """Unwrap 1-3 word quoted terms (e.g. "Rust Belt") while leaving spoken direct quotes intact for verification."""
    def _repl(m: re.Match) -> str:
        inner = m.group(0)[1:-1].strip()
        if 1 <= len(_words(inner)) <= 3 and not re.search(r'[.!?]$', inner):
            return inner
        return m.group(0)
    return _DIRECT_QUOTED.sub(_repl, text)


class EditorialReviewRequired(ValueError):
    pass


def prepare_ai_blocks(detail, ai_doc):
    """Verify quotes server-side and evaluate substance before publication."""
    source_text = detail.get('text') or ''
    source_tokens = _words(source_text)
    source_shingles = _shingles(source_tokens, 20)
    source_numbers = _numbers(source_text + ' ' + (detail.get('title') or ''), include_words=True)
    authentic = {q['quote_id']: q for q in (detail.get('quote_evidence') or [])}
    raw_blocks = ai_doc.get('blocks')
    clean = []
    paragraphs = []
    quote_ids = set()
    warnings = []

    head_and_metadata = ' '.join(
        _strip_short_scare_quotes(_plain(ai_doc.get(field))) for field in ('title', 'subtitle', 'summary')
    )
    bullets = ai_doc.get('bullets')
    if isinstance(bullets, list):
        head_and_metadata += ' ' + ' '.join(_strip_short_scare_quotes(_plain(value)) for value in bullets)
    if _DIRECT_QUOTED.search(head_and_metadata):
        warnings.append('Verify phrasing in the headline or summary marked as a direct quote.')
    if source_shingles & _shingles(_words(head_and_metadata), 20):
        warnings.append('Rewrite wording that closely matches the source.')
    if _numbers(head_and_metadata) - source_numbers:
        warnings.append('Check figures not found in the source evidence.')

    for b in raw_blocks if isinstance(raw_blocks, list) else []:
        if not isinstance(b, dict):
            continue
        kind = b.get('type', 'paragraph')
        if kind == 'quote':
            ident = b.get('quote_id')
            if type(ident) is int and ident in authentic and ident not in quote_ids:
                evidence = authentic[ident]
                if any(_numbers(evidence['text']) - source_numbers):
                    continue
                clean.append({'type': 'quote', 'text': evidence['text'], 'attribution': evidence['attribution']})
                quote_ids.add(ident)
            continue

        # Do not let an unverified direct quote slip through a 'pullquote' block.
        if kind not in ('paragraph', 'heading'):
            continue
        text = _strip_short_scare_quotes(_plain(b.get('content')))
        if not text or is_quote_placeholder(text):
            continue
        tokens = _words(text)
        if kind == 'heading' and len(tokens) < 2:
            continue
        if _DIRECT_QUOTED.search(text):
            warnings.append('Unverified direct quotes were omitted from the draft.')
            continue
        if source_shingles & _shingles(tokens, 20):
            warnings.append('Rewrite wording that closely matches the source.')
            continue
        if _numbers(text) - source_numbers:
            warnings.append('Check figures not found in the source evidence.')
        if kind == 'paragraph':
            if any(tokens == old or (min(len(tokens), len(old)) >= 8 and
                    SequenceMatcher(None, old, tokens, autojunk=False).ratio() >= .84) for old in paragraphs):
                continue
            paragraphs.append(tokens)
            # Article paragraphs render editorial HTML for hand-written stories.
            # Model output is plain text, so escape it before adding new blocks.
            text = escape(text, quote=False)
        clean.append({'type': kind, 'content': text})

    if not paragraphs or sum(map(len, paragraphs)) < 12:
        raise EditorialReviewRequired('AI Desk did not produce enough usable original reporting. Open a fuller source or write the story in the editor.')
    if source_word_count(detail) < 150:
        warnings.append('Source is brief; verify details or add more source material.')
    if depth_gap(detail, clean):
        warnings.append('The draft is too short for the available source.')
    return clean, ' '.join(dict.fromkeys(warnings))


def extract_jsonld_article_body(html: str) -> list[tuple[str, str]]:
    """Extract clean paragraphs from structured JSON-LD articleBody when HTML markup is thin."""
    import json

    best_body = ''
    for m in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html or '', re.I | re.S):
        try:
            obj = json.loads(m.group(1))
        except Exception:
            continue
        stack = obj if isinstance(obj, list) else [obj]
        while stack:
            cur = stack.pop(0)
            if not isinstance(cur, dict):
                continue
            if isinstance(cur.get('@graph'), list):
                stack.extend(cur['@graph'])
            body = cur.get('articleBody')
            if isinstance(body, str) and len(body) > len(best_body):
                best_body = body

    if not best_body:
        return []

    raw_text = _plain(best_body)
    if len(_words(raw_text)) < 50:
        return []

    # Split into natural broadcast paragraphs (~2-3 sentences each if single blob)
    parts = [p.strip() for p in re.split(r'\n\s*\n+', best_body) if len(_words(_plain(p))) >= 6]
    if len(parts) < 3:
        sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+(?=[A-Z“"\'0-9])', raw_text) if len(_words(s)) >= 5]
        parts = []
        buf = []
        for s in sentences:
            buf.append(s)
            if len(buf) >= 2 and sum(len(_words(x)) for x in buf) >= 28:
                parts.append(' '.join(buf))
                buf = []
        if buf:
            parts.append(' '.join(buf))

    out = []
    seen = set()
    for p in parts[:MAX_SOURCE_PARAGRAPHS]:
        cleaned = scrub_editorial_paragraph(p)
        if not cleaned:
            continue
        key = tuple(_words(cleaned))
        if len(key) < 6 or key in seen:
            continue
        seen.add(key)
        out.append((cleaned, ''))
    return out


_PROMO_HEADING_RE = re.compile(
    r'^(?:related\s+(?:topics|stories|news|articles)|more\s+on\s+this\s+story|more\s+from\b|'
    r'read\s+(?:also|more)|also\s+read|see\s+also|watch\s*:|listen\s*:|advertisement|sponsored)\b',
    re.I,
)


def sanitize_polished_blocks(detail: dict, ai_doc: dict) -> list[dict]:
    """
    Sanitize AI-fine-tuned or verbatim source blocks without discarding valid reporting.
    Removes editorial quote placeholders, adverts, rival-outlet related links, boilerplate
    credits, dangling trailing headings, duplicates, and raw HTML tags, while preserving
    rich paragraphs, subheadings, and genuine source quotations.
    """
    authentic = {
        q['quote_id']: q
        for q in (detail.get('quote_evidence') or [])
        if isinstance(q, dict) and q.get('quote_id') is not None
    }
    raw_blocks = ai_doc.get('blocks') if isinstance(ai_doc, dict) else []
    clean: list[dict] = []
    seen_paras: list[list[str]] = []
    seen_quotes: set[str] = set()

    for b in raw_blocks if isinstance(raw_blocks, list) else []:
        if not isinstance(b, dict):
            continue
        kind = str(b.get('type') or 'paragraph').strip().lower()

        if kind == 'quote':
            ident = b.get('quote_id')
            if type(ident) is int and ident in authentic:
                ev = authentic[ident]
                qkey = ' '.join(_words(ev['text']))
                if qkey and qkey not in seen_quotes:
                    seen_quotes.add(qkey)
                    clean.append({'type': 'quote', 'text': ev['text'], 'attribution': ev['attribution']})
                continue
            qtext = scrub_editorial_paragraph(b.get('text') or b.get('content')).strip('“”" ')
            attr = _plain(b.get('attribution')).strip('—–- ')
            if not qtext or is_quote_placeholder(qtext) or len(_words(qtext)) < 4:
                continue
            if is_quote_placeholder(attr):
                attr = ''
            qkey = ' '.join(_words(qtext))
            if qkey in seen_quotes:
                continue
            seen_quotes.add(qkey)
            entry = {'type': 'quote', 'text': qtext}
            if attr:
                entry['attribution'] = attr
            clean.append(entry)
            continue

        if kind not in ('paragraph', 'heading'):
            continue

        text = scrub_editorial_paragraph(b.get('content'))
        if not text or is_quote_placeholder(text):
            continue
        tokens = _words(text)
        if kind == 'heading':
            if len(tokens) < 2 or len(text) > 120 or _PROMO_HEADING_RE.search(text):
                continue
            # Never start an article with a heading or place two headings back-to-back
            if not clean or clean[-1]['type'] == 'heading':
                continue
            clean.append({'type': 'heading', 'content': escape(text, quote=False)})
            continue

        if len(tokens) < 6:
            continue
        if any(tokens == old or (min(len(tokens), len(old)) >= 8 and
                SequenceMatcher(None, old, tokens, autojunk=False).ratio() >= 0.88) for old in seen_paras):
            continue
        seen_paras.append(tokens)
        clean.append({'type': 'paragraph', 'content': escape(text, quote=False)})

    # Never leave a dangling heading at the very bottom of an article (e.g. scraped related link!)
    while clean and clean[-1]['type'] == 'heading':
        clean.pop()

    return clean


def _clean_glance_line(text: str | None) -> str:
    """Clean one At-a-Glance summary or bullet line: no leading ellipses/bullets/kicker prefixes."""
    if not text or not isinstance(text, str):
        return ''
    line = scrub_editorial_paragraph(text)
    if not line:
        return ''
    line = re.sub(r'^(?:[•\-\*–—]+\s*|(?:BREAKING|JUST\s*IN|JUSTIN|UPDATE|WATCH|VIDEO)\s*:\s*)+', '', line, flags=re.I).strip()
    line = _KICKER_ELLIPSIS_RE.sub('', line).strip()
    if not line:
        return ''
    # Reject newspaper attribution fragments like 'Something happened – Onanuga'
    if re.search(r'\s+[—–-]\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\s*$', line) and len(_words(line)) < 16:
        return ''
    if line[-1] not in '.!?':
        line = line.rstrip(',;:') + '.'
    return line


def _text_similar(a: str, b: str, threshold: float = 0.64) -> bool:
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return False
    if wa == wb:
        return True
    sa, sb = set(wa), set(wb)
    overlap = len(sa & sb) / max(1, min(len(sa), len(sb)))
    if overlap >= 0.72:
        return True
    return SequenceMatcher(None, wa, wb, autojunk=False).ratio() >= threshold


def build_clean_at_a_glance(
    headline: str | None = '',
    subtitle: str | None = '',
    raw_summary: str | None = '',
    raw_bullets=None,
    blocks=None,
) -> dict:
    """
    Produce a publication-grade BBC 'At a glance' package:
    - `summary`: 1–2 crisp complete sentences capturing the whole story (never a broken fragment)
    - `bullets`: 2–3 distinct, factual takeaways that NEVER repeat `summary`, `headline`, or each other
    """
    head_clean = _plain(headline or '')
    sub_clean = _plain(subtitle or '')

    # Collect clean candidate sentences across the article body (lead, middle, conclusion)
    body_paras: list[str] = []
    for b in (blocks or ()):
        if isinstance(b, dict) and b.get('type') == 'paragraph':
            p = scrub_editorial_paragraph(b.get('content'))
            if p and len(_words(p)) >= 10:
                body_paras.append(p)

    body_sents: list[str] = []
    for p in body_paras:
        for s in re.split(r'(?<=[.!?])\s+', p):
            sc = _clean_glance_line(s)
            wc = len(_words(sc))
            if 9 <= wc <= 38:
                body_sents.append(sc)

    # 1. Build clean executive summary
    summary = _clean_glance_line(raw_summary)
    if (
        not summary
        or len(_words(summary)) < 11
        or (head_clean and _text_similar(summary, head_clean, threshold=0.82))
    ):
        # Synthesize clean executive lead from subtitle or first strong body sentence
        cand_sum = _clean_glance_line(sub_clean) if len(_words(sub_clean)) >= 11 else ''
        if not cand_sum and body_sents:
            cand_sum = body_sents[0]
            if len(body_sents) > 1 and len(_words(cand_sum)) < 18 and not _text_similar(cand_sum, body_sents[1]):
                cand_sum = f"{cand_sum} {body_sents[1]}"
        summary = cand_sum[:340]

    # 2. Build 3 genuinely distinct bullet takeaways
    bullets: list[str] = []
    anchors = [x for x in (head_clean, summary) if x]

    def _try_add_bullet(raw_item: str) -> bool:
        b = _clean_glance_line(raw_item)
        wc = len(_words(b))
        if not (8 <= wc <= 34) or len(b) > 210:
            return False
        if any(_text_similar(b, ref, threshold=0.62) for ref in anchors):
            return False
        if any(_text_similar(b, prev, threshold=0.60) for prev in bullets):
            return False
        bullets.append(b)
        return True

    if isinstance(raw_bullets, (list, tuple)):
        for item in raw_bullets:
            if len(bullets) >= 3:
                break
            _try_add_bullet(str(item))

    # Backfill distinct factual bullets spread across the article body (not just line 1!)
    if len(bullets) < 3 and body_sents:
        # Spread picks across start, middle, and later paragraphs for full-story coverage
        n = len(body_sents)
        ordered_idx = list(range(1, n)) + [0]
        if n >= 6:
            ordered_idx = [1, n // 3, (2 * n) // 3, 2, n - 2, n - 1] + [i for i in range(n) if i not in (1, n // 3, (2 * n) // 3, 2, n - 2, n - 1)]
        for idx in ordered_idx:
            if len(bullets) >= 3:
                break
            if 0 <= idx < n:
                _try_add_bullet(body_sents[idx])

    # Never display a box where summary is identical to subtitle and there are zero distinct bullets
    if summary and sub_clean and _text_similar(summary, sub_clean, threshold=0.86) and bullets:
        # If summary just echoes the standfirst directly above, let the 3 crisp bullets lead cleanly!
        summary = ''

    return {
        'summary': summary[:380] if summary else '',
        'bullets': bullets[:3],
    }


