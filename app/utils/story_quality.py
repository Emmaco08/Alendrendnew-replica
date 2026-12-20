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


def public_story_blocks(blocks):
    for block in blocks or ():
        if not isinstance(block, dict):
            continue
        kind = block.get('type')
        if kind == 'paragraph' and _NEWSROOM_CREDIT_RE.search(_plain(block.get('content'))):
            continue
        if kind in ('quote', 'pullquote'):
            text = block.get('text' if kind == 'quote' else 'content')
            if not _plain(text) or is_quote_placeholder(text):
                continue
            if kind == 'quote' and is_quote_placeholder(block.get('attribution')):
                block = {k: v for k, v in block.items() if k != 'attribution'}
        yield block


_SKIP_TAGS = frozenset({'aside', 'footer', 'header', 'nav', 'script', 'style', 'template',
                       'iframe', 'noscript', 'form', 'svg', 'button', 'dialog'})
_VOID_TAGS = frozenset({'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link',
                       'meta', 'param', 'source', 'track', 'wbr'})
_NON_EDITORIAL = re.compile(
    r'(?:^|[\s_-])(?:advertisement|adslot|adsbygoogle|sponsored|recommendations|related-stories|related-articles|cookie-banner|'
    r'comment-section|newsletter-signup|signup-wall|paywall-content|paywalled-content|registration-wall)(?:$|[\s_-])', re.I
)
_BOILERPLATE = re.compile(
    r'^(?:read more\b|also read\b|related articles\b|also watch\b|share this\b|subscribe to\b|sign (?:in|up) to\b|'
    r'continue reading\b|advertisement\b|all rights reserved\b|follow us\b|read the full story\b|click here\b)', re.I
)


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
        hidden = (
            (bool(self.stack) and self.stack[-1]['hidden']) or tag in _SKIP_TAGS
            or 'hidden' in attrs or attrs.get('aria-hidden') == 'true'
            or bool(re.search(r'(?:display\s*:\s*none|visibility\s*:\s*hidden)', attrs.get('style') or '', re.I))
            or bool(_NON_EDITORIAL.search(f"{attrs.get('class') or ''} {attrs.get('id') or ''}"))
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
                        text = _plain(''.join(frame['text']))
                        cite = _plain(''.join(frame['citation']))
                        if len(_words(text)) >= 6 and not _BOILERPLATE.search(text):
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
        cleaned = _plain(p)
        if not cleaned or _BOILERPLATE.search(cleaned):
            continue
        key = tuple(_words(cleaned))
        if len(key) < 6 or key in seen:
            continue
        seen.add(key)
        out.append((cleaned, ''))
    return out


def sanitize_polished_blocks(detail: dict, ai_doc: dict) -> list[dict]:
    """
    Sanitize AI-fine-tuned or verbatim source blocks without discarding valid reporting.
    Removes editorial quote placeholders, boilerplate credits, duplicates, and raw HTML tags,
    while preserving rich paragraphs, subheadings, and genuine source quotations.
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
            qtext = _plain(b.get('text') or b.get('content')).strip('“”" ')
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

        text = _plain(b.get('content'))
        if not text or is_quote_placeholder(text) or _NEWSROOM_CREDIT_RE.search(text) or _BOILERPLATE.search(text):
            continue
        tokens = _words(text)
        if kind == 'heading':
            if len(tokens) < 2 or len(text) > 130:
                continue
            clean.append({'type': 'heading', 'content': text})
            continue

        if len(tokens) < 6:
            continue
        if any(tokens == old or (min(len(tokens), len(old)) >= 8 and
                SequenceMatcher(None, old, tokens, autojunk=False).ratio() >= 0.88) for old in seen_paras):
            continue
        seen_paras.append(tokens)
        clean.append({'type': 'paragraph', 'content': escape(text, quote=False)})

    return clean

