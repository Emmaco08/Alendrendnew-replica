"""
PSG Global Media — Ultra-Natural Human-Style Two-Host AI Podcast Studio & R2 Cache.

Delivers authentic, lively, unhurried studio podcast discussions using Microsoft's
flagship conversational Multilingual HD & British Neural voices (zero robotic TTS):
- Maya & Liam (en-US-AvaMultilingualNeural + en-US-AndrewMultilingualNeural)
- Emma & Brian (en-US-EmmaMultilingualNeural + en-US-BrianMultilingualNeural)
- Clara & Ryan (en-GB-SoniaNeural + en-GB-RyanNeural)

Capabilities:
1. Single-story deep-dive podcasts (~2.5–3.5 mins, 10–12 turns): real human host
   introductions, natural chemistry & wit, balanced opinions, and online/social-media
   public reactions.
2. Daily Top-Stories Roundup Show (/api/audio/roundup, ~3–4 mins, 12–14 turns):
   discusses the top 4–5 latest breaking & headline stories seamlessly in one show
   for the homepage & /audio studio hero (without showing a single news title).
3. Parallel asyncio.gather() synthesis + permanent Cloudflare R2 CDN MP3 caching.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import urllib.request
from html import unescape
from typing import Any

from flask import current_app

from app.utils.story_quality import public_story_blocks, scrub_editorial_paragraph


DEFAULT_VOICE_ID = 'en-US-AvaNeural'

# Flagship conversational US & British BBC-style neural duos (fast, natural, zero 1006 drops)
PODCAST_DUOS = {
    'studio_hd': {
        'id': 'studio_hd',
        'hosts_label': 'Maya & Liam',
        'A': {'name': 'Maya', 'voice': 'en-US-AvaNeural', 'rate': '+2%'},
        'B': {'name': 'Liam', 'voice': 'en-US-AndrewNeural', 'rate': '+2%'},
    },
    'conversational_hd': {
        'id': 'conversational_hd',
        'hosts_label': 'Emma & Brian',
        'A': {'name': 'Emma', 'voice': 'en-US-EmmaNeural', 'rate': '+2%'},
        'B': {'name': 'Brian', 'voice': 'en-US-BrianNeural', 'rate': '+2%'},
    },
    'british_desk': {
        'id': 'british_desk',
        'hosts_label': 'Clara & Ryan',
        'A': {'name': 'Clara', 'voice': 'en-GB-SoniaNeural', 'rate': '+2%'},
        'B': {'name': 'Ryan', 'voice': 'en-GB-RyanNeural', 'rate': '+2%'},
    },
}

# Retained for backwards API compatibility
VOICE_CATALOG: list[dict[str, str]] = [
    {'id': 'en-US-AvaNeural', 'short': 'maya', 'name': 'Maya', 'label': 'Maya · Studio Host', 'accent': 'International HD', 'gender': 'Female', 'role': 'Lead Host'},
    {'id': 'en-US-AndrewNeural', 'short': 'liam', 'name': 'Liam', 'label': 'Liam · Senior Analyst', 'accent': 'International HD', 'gender': 'Male', 'role': 'Co-Host'},
    {'id': 'en-US-EmmaNeural', 'short': 'emma', 'name': 'Emma', 'label': 'Emma · Newsroom Host', 'accent': 'International HD', 'gender': 'Female', 'role': 'Lead Host'},
    {'id': 'en-US-BrianNeural', 'short': 'brian', 'name': 'Brian', 'label': 'Brian · Culture & Policy', 'accent': 'International HD', 'gender': 'Male', 'role': 'Co-Host'},
    {'id': 'en-GB-SoniaNeural', 'short': 'clara', 'name': 'Clara', 'label': 'Clara · London Desk', 'accent': 'British', 'gender': 'Female', 'role': 'Lead Host'},
    {'id': 'en-GB-RyanNeural', 'short': 'ryan', 'name': 'Ryan', 'label': 'Ryan · London Analyst', 'accent': 'British', 'gender': 'Male', 'role': 'Co-Host'},
]

VOICE_MAP = {v['id']: v for v in VOICE_CATALOG}

_UK_EUROPE_SIGNALS = (
    'uk ', 'britain', 'british', 'london', 'premier league', 'arsenal', 'chelsea', 'liverpool',
    'manchester', 'england', 'scotland', 'wales', 'bbc', 'parliament', 'starmer', 'westminster',
    'europe', 'eu ', 'france', 'germany', 'spain', 'italy', 'ukraine', 'romania', 'nato',
    'champions league', 'la liga', 'barcelona', 'real madrid', 'alexandra palace',
)

_SERIOUS_TONE_SIGNALS = (
    'killed', 'kills', 'dead', 'death', 'explosion', 'fire', 'crash', 'bomb', 'attack', 'war',
    'murder', 'massacre', 'abduct', 'kidnap', 'earthquake', 'flood', 'tragedy', 'victims',
    'hospital', 'mourning', 'died', 'assault', 'abuse', 'jailed', 'rape', 'terror', 'casualties',
)

_CURRENCY_RE = re.compile(
    r'([₦$£€])\s*(\d+(?:[.,]\d+)?)\s*(tn|trillion|bn|billion|m|million|k|thousand)?\b',
    re.IGNORECASE,
)
_NAIRA_PREFIX_RE = re.compile(
    r'\bN(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(tn|trillion|bn|billion|m|million|k|thousand)?\b'
)
_CURRENCY_NAMES = {'₦': 'naira', '$': 'dollars', '£': 'pounds', '€': 'euros'}
_SCALE_WORDS = {
    'tn': 'trillion', 'trillion': 'trillion',
    'bn': 'billion', 'billion': 'billion',
    'm': 'million', 'million': 'million',
    'k': 'thousand', 'thousand': 'thousand',
}

# Expand abbreviations that neural voices stumble on into crisp spoken English (NEVER add slow dots between letters!)
_ACRONYM_MAP = {
    'NNPCL': 'NNPC Limited',
    'FG': 'Federal Government',
    'AU': 'African Union',
    'FX': 'foreign exchange',
    'NGN': 'naira',
    'USD': 'US dollars',
    'GBP': 'British pounds',
    'LP': 'Labour Party',
    'SSG': 'Secretary to the State Government',
    'NSCDC': 'Civil Defence Corps',
    'NCDMB': 'Nigerian Content Board',
    'LGA': 'local government area',
    'LGAs': 'local government areas',
}
_ACRONYM_RE = re.compile(r'\b(' + '|'.join(re.escape(k) for k in _ACRONYM_MAP) + r')\b')

# Pronounceable all-caps Nigerian & global names normalized so neural TTS reads them smoothly as words
_SPOKEN_WORD_ACRONYMS = {
    'FESTAC': 'Festac', 'LASEMA': 'Lasema', 'NIPCO': 'Nipco', 'INEC': 'Inek',
    'ASUU': 'Asuu', 'NANS': 'Nans', 'AFCON': 'Afcon',
    'ECOWAS': 'Ecowas', 'NASS': 'National Assembly', 'YABATECH': 'Yabatech',
    'OPEC': 'Opec', 'NATO': 'Nato', 'UNESCO': 'Unesco', 'UNICEF': 'Unicef',
    'NAFDAC': 'Nafdac', 'NIMASA': 'Nimasa',
    'WAEC': 'Waec', 'JAMB': 'Jamb', 'NECO': 'Neco',
}
_SPOKEN_WORD_RE = re.compile(r'\b(' + '|'.join(re.escape(k) for k in _SPOKEN_WORD_ACRONYMS) + r')\b')

# Collapse dotted letter-by-letter acronyms (e.g. 'P. S. G.' -> 'PSG', 'A. I.' -> 'AI', 'U.S.' -> 'US')
# so neural voices never insert 400ms full-stop pauses between letters!
_DOTTED_ACRONYM_RE = re.compile(r'\b(?:[A-Z]\.\s*){2,5}(?=[A-Z]\b|\s|$|[,;!?])')

_CREDIT_LINE_RE = re.compile(
    r'^\s*(?:reporting compiled and adapted by psg global media|photo via\b|credit:|image source:)',
    re.IGNORECASE,
)
_STAGE_DIR_RE = re.compile(r'\[[^\]]{1,50}\]|\([^)]{1,35}\)')
_TAG_RE = re.compile(r'<[^>]+>')
_WS_RE = re.compile(r'\s+')


def resolve_voice(voice_id: str | None) -> dict[str, str]:
    vid = (voice_id or '').strip()
    return VOICE_MAP.get(vid, VOICE_MAP[DEFAULT_VOICE_ID])


def select_podcast_duo(article=None) -> dict[str, Any]:
    """
    Choose the most natural UK or US conversational neural duo (zero robotic TTS).
    - UK / European / Premier League stories -> Clara & Ryan (British studio voices)
    - Nigerian / African / US / Global stories -> Maya & Liam or Emma & Brian
    """
    if article is None:
        return PODCAST_DUOS['studio_hd']

    blob = ' '.join([
        str(getattr(article, 'title', '') or ''),
        str(getattr(article, 'subtitle', '') or ''),
        str(getattr(article, 'ai_summary', '') or ''),
        str(getattr(article.category, 'name', '') if getattr(article, 'category', None) else ''),
    ]).lower()

    if any(sig in blob for sig in _UK_EUROPE_SIGNALS):
        return PODCAST_DUOS['british_desk']

    art_id = int(getattr(article, 'id', 0) or 0)
    if art_id % 3 == 2:
        return PODCAST_DUOS['conversational_hd']
    return PODCAST_DUOS['studio_hd']


def format_duration(seconds: int | float) -> str:
    """Format seconds as broadcast M:SS (e.g. 2:45 or 3:18)."""
    total = max(0, int(round(float(seconds or 0))))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs:
        return f'{hrs}:{mins:02d}:{secs:02d}'
    return f'{mins}:{secs:02d}'


def _clean_plain(text: str | None) -> str:
    if not text:
        return ''
    cleaned = unescape(_TAG_RE.sub(' ', str(text)))
    return _WS_RE.sub(' ', cleaned).strip()


def prepare_broadcast_text(text: str) -> str:
    """Normalize currencies, titles, and acronyms for crisp, brisk, natural spoken delivery."""
    if not text:
        return ''

    def _replace_currency(m: re.Match) -> str:
        symbol, num, scale = m.group(1), m.group(2), (m.group(3) or '').lower()
        currency = _CURRENCY_NAMES.get(symbol, '')
        scale_word = _SCALE_WORDS.get(scale, '')
        parts = [num]
        if scale_word:
            parts.append(scale_word)
        if currency:
            parts.append(currency)
        return ' '.join(parts)

    def _replace_naira_n(m: re.Match) -> str:
        num, scale = m.group(1), (m.group(2) or '').lower()
        scale_word = _SCALE_WORDS.get(scale, '')
        parts = [num]
        if scale_word:
            parts.append(scale_word)
        parts.append('naira')
        return ' '.join(parts)

    def _collapse_dotted(m: re.Match) -> str:
        letters = re.sub(r'[^A-Z]', '', m.group(0))
        return letters + (' ' if m.group(0).endswith(' ') else '')

    out = _CURRENCY_RE.sub(_replace_currency, text)
    out = _NAIRA_PREFIX_RE.sub(_replace_naira_n, out)
    out = _STAGE_DIR_RE.sub(' ', out)
    out = re.sub(r'\bProf\.\s+', 'Professor ', out)
    out = re.sub(r'\bRev\.\s+', 'Reverend ', out)
    out = re.sub(r'\bGov\.\s+', 'Governor ', out)
    out = re.sub(r'\bSen\.\s+', 'Senator ', out)
    out = re.sub(r'\bHon\.\s+', 'Honourable ', out)
    out = re.sub(r'\bDr\.\s+', 'Doctor ', out)
    out = _DOTTED_ACRONYM_RE.sub(_collapse_dotted, out)
    out = out.replace('—', ', ').replace('–', ' to ').replace('&', ' and ').replace('*', '')
    out = _SPOKEN_WORD_RE.sub(lambda m: _SPOKEN_WORD_ACRONYMS[m.group(1)], out)
    out = _ACRONYM_RE.sub(lambda m: _ACRONYM_MAP[m.group(1)], out)
    out = re.sub(r'https?://\S+', '', out)
    out = re.sub(r'\s+([,.;!?])', r'\1', out)
    out = _WS_RE.sub(' ', out).strip()
    return out


def _ensure_sentence_end(text: str) -> str:
    t = text.strip()
    if not t:
        return ''
    if t[-1] not in '.!?…':
        t += '.'
    return t


def build_article_narration_script(article, mode: str = 'full') -> str:
    """Extract clean article prose & quotes (used as factual grounding for podcast discussion)."""
    parts: list[str] = []

    title = prepare_broadcast_text(_clean_plain(article.title))
    if title:
        parts.append(_ensure_sentence_end(title))

    subtitle = prepare_broadcast_text(_clean_plain(getattr(article, 'subtitle', '') or ''))
    if subtitle and subtitle.lower() != title.lower():
        parts.append(_ensure_sentence_end(subtitle))

    if mode == 'brief':
        summary = prepare_broadcast_text(_clean_plain(getattr(article, 'ai_summary', '') or ''))
        if summary and summary.lower() != subtitle.lower():
            parts.append(_ensure_sentence_end(summary))
        else:
            excerpt = prepare_broadcast_text(_clean_plain(article.get_excerpt(260)))
            if excerpt and excerpt.lower() != subtitle.lower():
                parts.append(_ensure_sentence_end(excerpt))
        return '\n\n'.join(parts)[:1800]

    for block in public_story_blocks(getattr(article, 'content_blocks', None) or []):
        kind = block.get('type')
        if kind == 'paragraph':
            raw = scrub_editorial_paragraph(block.get('content'))
            if not raw or _CREDIT_LINE_RE.search(raw):
                continue
            parts.append(_ensure_sentence_end(prepare_broadcast_text(raw)))
        elif kind == 'heading':
            raw = _clean_plain(block.get('content'))
            if raw:
                parts.append(_ensure_sentence_end(prepare_broadcast_text(raw)))
        elif kind == 'quote':
            qtext = _clean_plain(block.get('text'))
            attr = _clean_plain(block.get('attribution'))
            if qtext:
                spoken_q = prepare_broadcast_text(qtext)
                if attr:
                    parts.append(_ensure_sentence_end(f'{prepare_broadcast_text(attr)} said: {spoken_q}'))
                else:
                    parts.append(_ensure_sentence_end(spoken_q))
        elif kind == 'list':
            for item in block.get('items') or []:
                raw = scrub_editorial_paragraph(item)
                if raw:
                    parts.append(_ensure_sentence_end(prepare_broadcast_text(raw)))

    if len(parts) <= 1:
        fallback = prepare_broadcast_text(_clean_plain(getattr(article, 'searchable_text', '') or ''))
        if fallback:
            parts.append(_ensure_sentence_end(fallback))

    return '\n\n'.join(parts)[:6000].strip()


def estimate_audio_duration(article, mode: str = 'full') -> int:
    """Estimate natural two-host studio podcast duration in seconds (~2:30–3:30 for full episodes)."""
    if mode == 'roundup':
        return 215
    if mode == 'brief':
        return 115
    body_words = len(build_article_narration_script(article, mode='full').split())
    if body_words >= 450:
        return 192
    if body_words >= 240:
        return 168
    return 145


def _parse_dialogue_turns(raw_content: str, duo: dict[str, Any], max_turns: int = 14) -> list[dict[str, str]]:
    host_a = duo['A']['name']
    host_b = duo['B']['name']
    host_a_low, host_b_low = host_a.lower(), host_b.lower()

    raw_turns: list[dict[str, Any]] = []
    s, e = raw_content.find('{'), raw_content.rfind('}')
    if s != -1 and e != -1:
        snippet = raw_content[s:e + 1]
        try:
            parsed = json.loads(snippet)
            raw_turns = parsed.get('turns') or []
        except json.JSONDecodeError:
            # Recover cleanly if an LLM leaves a trailing comma or smart quote inside one turn
            repaired = re.sub(r',\s*([}\]])', r'\1', snippet)
            try:
                raw_turns = (json.loads(repaired).get('turns') or [])
            except json.JSONDecodeError:
                for m in re.finditer(
                    r'"speaker"\s*:\s*"([^"]+)"\s*,\s*"text"\s*:\s*"((?:[^"\\]|\\.)*)"',
                    snippet,
                ):
                    raw_turns.append({'speaker': m.group(1), 'text': m.group(2).replace('\\"', '"')})

    if not raw_turns:
        return []

    cleaned = []
    for t in raw_turns:
        if not isinstance(t, dict):
            continue
        raw_spk = str(t.get('speaker') or '').strip().lower()
        if raw_spk in ('b', host_b_low) or host_b_low in raw_spk:
            spk = 'B'
        elif raw_spk in ('a', host_a_low) or host_a_low in raw_spk:
            spk = 'A'
        else:
            spk = 'B' if (cleaned and cleaned[-1]['speaker'] == 'A') else 'A'
        txt = _ensure_sentence_end(prepare_broadcast_text(_clean_plain(t.get('text'))))
        if not txt or len(txt.split()) < 4:
            continue
        own_name = host_a if spk == 'A' else host_b
        other_name = host_b if spk == 'A' else host_a
        txt = re.sub(rf',\s*{re.escape(own_name)}\b', f', {other_name}', txt)
        cleaned.append({'speaker': spk, 'text': txt})

    a_turns = sum(1 for t in cleaned if t['speaker'] == 'A')
    b_turns = sum(1 for t in cleaned if t['speaker'] == 'B')
    if len(cleaned) >= 6 and a_turns >= 3 and b_turns >= 3:
        return cleaned[:max_turns]
    return []


def _call_fast_podcast_llm(sys_prompt: str, usr_prompt: str, duo: dict[str, Any], max_tokens: int = 1400, max_turns: int = 14) -> list[dict[str, str]]:
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from app.models.setting import SiteSetting
    from app.utils.ai_newsroom import NVIDIA_BASE_URL, NVIDIA_RECOMMENDED_MODELS, _model_extra_kwargs, get_nvidia_api_key

    try:
        settings = SiteSetting.get_all()
        api_key = get_nvidia_api_key(settings)
    except Exception:
        api_key = (os.getenv('NVIDIA_API_KEY') or '').strip()

    if not api_key:
        return []

    race_models = [
        m for m in ('qwen/qwen4-35b-a3b', 'nvidia/nemotron-3.5-super-vl-120b-a12b')
        if m in NVIDIA_RECOMMENDED_MODELS
    ]
    if not race_models:
        race_models = list(NVIDIA_RECOMMENDED_MODELS[:2])

    def _invoke(cand: str) -> list[dict[str, str]]:
        payload = json.dumps({
            'model': cand,
            'messages': [
                {'role': 'system', 'content': sys_prompt},
                {'role': 'user', 'content': usr_prompt},
            ],
            'temperature': 0.72,
            'max_tokens': max_tokens,
            **_model_extra_kwargs(cand),
        }).encode('utf-8')
        req = urllib.request.Request(
            f'{NVIDIA_BASE_URL}/chat/completions',
            data=payload,
            method='POST',
            headers={
                'Authorization': f'Bearer {api_key}',
                'Content-Type': 'application/json',
            },
        )
        with urllib.request.urlopen(req, timeout=14) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        content = (((data.get('choices') or [{}])[0].get('message') or {}).get('content') or '').strip()
        return _parse_dialogue_turns(content, duo, max_turns=max_turns)

    # Race both flagship NVIDIA models in parallel: first clean podcast script wins in ~6–10s!
    ex = ThreadPoolExecutor(max_workers=len(race_models))
    futures = [ex.submit(_invoke, cand) for cand in race_models]
    winner: list[dict[str, str]] = []
    try:
        for fut in as_completed(futures, timeout=16):
            try:
                turns = fut.result()
                if turns:
                    winner = turns
                    break
            except Exception:
                continue
    except Exception:
        pass
    finally:
        ex.shutdown(wait=False, cancel_futures=True)

    return winner


_OUTRO_VARIATIONS = [
    "VARIED OUTRO STYLE: Wrap up warmly and naturally invite listeners who enjoyed this conversation to head over to the Audio section on PSG Global Media to keep listening to more two-host deep dives and our Daily Newsroom Show.",
    "VARIED OUTRO STYLE: Finish with a friendly co-host exchange and casually mention that if listeners want to keep catching up hands-free while commuting or working, the Audio hub right here on PSG Global Media has plenty more episodes waiting.",
    "VARIED OUTRO STYLE: Close like real friends wrapping up a lively studio session — invite listeners to drop their own take in the comments or share this episode with their group chat, then sign off warmly.",
    "VARIED OUTRO STYLE: Wrap up with a quick lighthearted studio remark between the two hosts, recommend checking out the Audio part of the PSG Global Media website for more conversations like this one, and say a crisp goodbye.",
    "VARIED OUTRO STYLE: End on a sharp, memorable closing reflection on what to watch next, thank listeners for hanging out with PSG Global Media, and point them to the Audio section if they want to keep listening.",
    "VARIED OUTRO STYLE: Keep the goodbye breezy and authentic — tease that the newsroom will stay on top of every new twist across Nigeria and the world, and remind listeners they can always jump into the PSG Global Media Audio page anytime.",
]


def _pick_outro_direction(seed_key: str) -> str:
    idx = int(hashlib.sha1((seed_key or 'psg').encode('utf-8')).hexdigest()[:8], 16) % len(_OUTRO_VARIATIONS)
    return _OUTRO_VARIATIONS[idx]


def _build_fallback_podcast_turns(article, duo: dict[str, Any], mode: str = 'full') -> list[dict[str, str]]:
    """Warm, human-style two-host fallback conversation if LLM is temporarily unavailable."""
    host_a = duo['A']['name']
    host_b = duo['B']['name']
    cat_name = article.category.name if getattr(article, 'category', None) else 'News'
    title = prepare_broadcast_text(_clean_plain(article.title))
    subtitle = prepare_broadcast_text(_clean_plain(getattr(article, 'subtitle', '') or ''))

    raw_paras = []
    for block in public_story_blocks(getattr(article, 'content_blocks', None) or []):
        if block.get('type') == 'paragraph':
            txt = prepare_broadcast_text(scrub_editorial_paragraph(block.get('content')))
            if len(txt.split()) >= 10 and not _CREDIT_LINE_RE.search(txt):
                raw_paras.append(txt)

    def _first_two(text: str) -> str:
        sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', text) if s.strip()]
        return ' '.join(sents[:2])

    p1 = _first_two(raw_paras[0]) if len(raw_paras) > 0 else subtitle or title
    p2 = _first_two(raw_paras[1]) if len(raw_paras) > 1 else ''
    p3 = _first_two(raw_paras[2]) if len(raw_paras) > 2 else ''
    p4 = _first_two(raw_paras[-1]) if len(raw_paras) > 3 else ''

    turns = [
        {
            'speaker': 'A',
            'text': f"Hey everyone, welcome back to the PSG Global Media Podcast. I'm {host_a}, sitting in the studio with {host_b}, and we've got a big {cat_name} story everyone's talking about today.",
        },
        {
            'speaker': 'B',
            'text': f"Great to be here, {host_a}. Yeah, this one caught my eye right away — {title}. Here's what actually happened. {p1}",
        },
        {
            'speaker': 'A',
            'text': "And honestly, if you've opened social media or checked your group chats today, people are already debating this from every angle. What stood out to you most when you dug into the details?",
        },
        {
            'speaker': 'B',
            'text': p2 or "What stands out is how quickly the conversation shifted from the headline itself to the bigger consequences for ordinary people.",
        },
    ]
    if p3:
        turns.append({
            'speaker': 'A',
            'text': f"Right, and there's another layer here that a lot of folks online are pointing to. {p3}",
        })
        turns.append({
            'speaker': 'B',
            'text': "That's the exact point people on X and across news feeds are debating. Some see it as a turning point, while sceptics are waiting to see whether promises actually translate into real action.",
        })
    if p4 and p4 != p2 and p4 != p3:
        turns.append({
            'speaker': 'A',
            'text': f"So where does this go next? {p4}",
        })
    outros = [
        f"We're definitely keeping a close eye on it, {host_a}. If you enjoyed this conversation, head over to the Audio section on PSG Global Media for more two-host deep dives and our Daily Newsroom Show — catch you there.",
        f"Always a pleasure breaking it down with you, {host_a}. Drop your take in the comments or pass this episode along to your group chat, and we'll talk soon on PSG Global Media.",
        f"Plenty more to watch here, {host_a}. If you want to keep listening hands-free, jump into the Audio hub on PSG Global Media anytime — thanks for hanging out with us.",
    ]
    outro_idx = int(getattr(article, 'id', 0) or 0) % len(outros)
    turns.append({'speaker': 'B', 'text': outros[outro_idx]})

    return [{'speaker': t['speaker'], 'text': _ensure_sentence_end(prepare_broadcast_text(t['text']))} for t in turns if t['text'].strip()]


def generate_podcast_dialogue(article, duo: dict[str, Any], mode: str = 'full') -> list[dict[str, str]]:
    """
    Generate a rich, genuinely human 2.5–3.5 minute two-host studio podcast conversation
    (10–12 alternating turns, ~430–520 words) with warm introductions, authentic banter/wit,
    personal perspectives, social-media debate, and varied natural studio endings.
    """
    source_prose = build_article_narration_script(article, mode='full')
    if not source_prose or len(source_prose.split()) < 12:
        return _build_fallback_podcast_turns(article, duo, mode=mode)

    host_a = duo['A']['name']
    host_b = duo['B']['name']
    cat_name = article.category.name if getattr(article, 'category', None) else 'News'
    serious_story = any(sig in f"{article.title} {source_prose[:500]}".lower() for sig in _SERIOUS_TONE_SIGNALS)

    tone_guidance = (
        "TONE NOTE: This story involves tragedy, harm, or danger — keep the hosts warm, human, empathetic, and respectful (NO jokes about victims or loss, just sincere human chemistry)."
        if serious_story
        else "TONE NOTE: Keep the hosts relaxed, sharp, and genuinely fun to listen to — include 1 or 2 natural, dry, human moments of light banter or wit like real studio co-hosts who enjoy talking to each other!"
    )

    if mode == 'brief':
        length_spec = '8 alternating turns (A, B, A, B, A, B, A, B) totaling around 260 to 310 words (~1.8 minutes).'
    else:
        length_spec = '10 to 12 alternating turns (A, B, A, B...) totaling around 430 to 520 words (~2.5 to 3.5 minutes — rich and engaging, NOT rushed and NOT dragging).'

    outro_note = _pick_outro_direction(f"{getattr(article, 'id', 0)}:{article.title}")

    sys_prompt = (
        "You are the showrunner for the flagship PSG Global Media Podcast — think BBC Newscast meets The Daily meets two sharp, charismatic human co-hosts.\n"
        f"HOSTS: {host_a} (speaker 'A', warm, witty lead host) and {host_b} (speaker 'B', sharp, grounded co-host and analyst).\n"
        f"{tone_guidance}\n\n"
        "HOW TO MAKE THIS SOUND 100% HUMAN (ZERO ROBOTIC AI PODCAST VIBES):\n"
        f"1. REAL HUMAN INTRO: Open naturally by introducing yourselves — e.g. {host_a} welcoming listeners to PSG Global Media and introducing {host_b}, with a quick natural studio exchange before diving straight into the story. NEVER say 'Good morning' or 'Good evening' (listeners play at any hour) and NEVER use clichés like 'Let's unpack this', 'dive deep', 'it's a stark reminder', 'in today's fast-paced world', or 'time will tell'.\n"
        "2. DISCUSS, DON'T RECITE: Talk like two intelligent friends who just read the report and are breaking it down over coffee in the studio. Use natural contractions (that's, didn't, honestly, wait a second, right?), push back gently on each other, ask real questions.\n"
        "3. ONLINE & SOCIAL MEDIA PULSE + OPINIONS: Both hosts should give their own thoughtful, balanced takes AND talk naturally about how everyday people and social media timelines (X, WhatsApp groups, online commenters) are reacting and arguing on BOTH sides of the issue — without inventing fake tweets or fake numbers.\n"
        "4. CRISP ACRONYMS & FACTS: Stay 100% factual to the article for all news facts, names, dates, and quotes. Write acronyms cleanly WITHOUT periods (write PSG, AI, CBN, UK, US — NEVER P. S. G. or A. I.) so they are spoken briskly and naturally.\n"
        f"5. LENGTH & RHYTHM: {length_spec} Vary turn lengths naturally — mix punchy 1-sentence reactions with richer 3-sentence reflections.\n"
        f"6. {outro_note}\n"
        "7. SPOKEN ENGLISH ONLY: NO markdown, NO asterisks, NO stage directions like [laughs] or (chuckles), NO bullet lists.\n"
        'Return ONLY valid JSON: {"turns":[{"speaker":"A","text":"..."},{"speaker":"B","text":"..."}]}'
    )
    usr_prompt = f"DESK: {cat_name}\nHEADLINE: {article.title}\n\nSOURCE FACTS:\n{source_prose[:4600]}"

    turns = _call_fast_podcast_llm(sys_prompt, usr_prompt, duo, max_tokens=1450, max_turns=12)
    if turns:
        return turns
    return _build_fallback_podcast_turns(article, duo, mode=mode)


def _build_fallback_roundup_turns(articles: list, duo: dict[str, Any], desk_label: str = '') -> list[dict[str, str]]:
    """Fallback multi-story newsroom show if LLM is temporarily unavailable."""
    host_a = duo['A']['name']
    host_b = duo['B']['name']
    show_scope = f"on the {desk_label} desk" if desk_label else "across Nigeria and around the world"

    turns = [
        {
            'speaker': 'A',
            'text': f"Hey everyone, welcome back to the PSG Global Media Podcast. I'm {host_a}, joined in the studio by {host_b}, and we've got a packed lineup of top stories {show_scope}.",
        },
        {
            'speaker': 'B',
            'text': f"Good to be back on the mic, {host_a}. Honestly, the newsroom barely had time to finish its coffee before headlines started flying in today. Where are we starting?",
        },
    ]
    for idx, art in enumerate(articles[:4]):
        cat = art.category.name if getattr(art, 'category', None) else 'News'
        title = prepare_broadcast_text(_clean_plain(art.title))
        excerpt = prepare_broadcast_text(_clean_plain(art.get_excerpt(180)))
        if idx % 2 == 0:
            turns.append({
                'speaker': 'A',
                'text': f"Let's start with {cat}. {title}. {excerpt}",
            })
            turns.append({
                'speaker': 'B',
                'text': "And you can already see why timelines online are buzzing about this. People are split between those welcoming the development and sceptics asking what actually changes on the ground.",
            })
        else:
            turns.append({
                'speaker': 'B',
                'text': f"Shifting over to {cat}, another huge talking point right now: {title}. {excerpt}",
            })
            turns.append({
                'speaker': 'A',
                'text': "Yeah, that's definitely one folks are going to keep debating in group chats all week. It touches way more people than the headline alone suggests.",
            })
    turns.append({
        'speaker': 'A',
        'text': f"That's our round-up of the biggest stories right now. {host_b}, always fun breaking it down with you.",
    })
    turns.append({
        'speaker': 'B',
        'text': "Always a pleasure. If you enjoyed hanging out with us, jump into the Audio section right here on PSG Global Media for full deep-dive episodes on every big story — talk soon!",
    })
    return [{'speaker': t['speaker'], 'text': _ensure_sentence_end(prepare_broadcast_text(t['text']))} for t in turns]


def generate_daily_roundup_dialogue(articles: list, duo: dict[str, Any], desk_label: str = '') -> list[dict[str, str]]:
    """
    Generate a flagship 3–4 minute multi-story studio podcast show where two charismatic
    human hosts introduce themselves, joke naturally, discuss the top 4–5 latest news stories
    together with social-media debate, and close with varied natural studio outros.
    """
    if not articles:
        return []

    host_a = duo['A']['name']
    host_b = duo['B']['name']
    show_title = f"PSG Global Media {desk_label} Podcast" if desk_label else "PSG Global Media Daily Newsroom Podcast"

    briefs = []
    for idx, art in enumerate(articles[:5], 1):
        cat = art.category.name if getattr(art, 'category', None) else 'News'
        title = prepare_broadcast_text(_clean_plain(art.title))
        sub = prepare_broadcast_text(_clean_plain(getattr(art, 'subtitle', '') or art.get_excerpt(220)))
        body_snip = build_article_narration_script(art, mode='full')[:750]
        briefs.append(f"STORY {idx} [{cat}]: {title}\nSummary: {sub}\nKey Facts: {body_snip}")

    outro_note = _pick_outro_direction(f"roundup:{desk_label}:{articles[0].id}")

    sys_prompt = (
        f"You are the executive producer of the '{show_title}', a lively, smart, human two-host daily news round-up show.\n"
        f"HOSTS: {host_a} (speaker 'A', warm, witty lead host) and {host_b} (speaker 'B', sharp, funny, grounded co-host).\n\n"
        "SHOW FORMAT & HUMAN CHEMISTRY RULES:\n"
        f"1. WARM STUDIO INTRO: Open like real human podcasters — {host_a} and {host_b} introduce themselves naturally, share one quick lighthearted studio moment or relatable remark, and set up today's biggest stories. NEVER say 'Good morning' or 'Good evening'.\n"
        "2. SEAMLESS MULTI-STORY FLOW: Cover ALL the top stories provided below in one smooth, engaging conversation — transitioning naturally between topics (e.g. 'Alright, speaking of pressure on the ground, let's jump to...', 'Before we wrap, I have to get your take on...').\n"
        "3. BANTER, OPINIONS & SOCIAL MEDIA PULSE: Do NOT read headlines like a news bulletin! Have real back-and-forth opinions, light wit where appropriate (stay respectful on tragedies/explosions/deaths!), and weave in what everyday people and online social media timelines (X, WhatsApp groups, public reactions) are debating on each story.\n"
        "4. ZERO AI CLICHÉS & CRISP ACRONYMS: Never say 'let's unpack', 'dive deep', 'stark reminder', 'it remains to be seen', or 'only time will tell'. Write acronyms cleanly WITHOUT periods (write PSG, AI, CBN, UK, US — NEVER P. S. G. or A. I.) so they sound brisk and natural.\n"
        f"5. LENGTH & CLOSING: Write 14 to 16 alternating turns (A, B, A, B...), with most turns containing 2–3 lively conversational sentences (~35–45 words per turn, totaling ~520 to 620 words, about 3 to 3.5 minutes). You MUST touch on ALL stories listed below AND finish the final 2 turns cleanly — never cut off mid-topic.\n"
        f"6. {outro_note}\n"
        "7. SPOKEN ENGLISH ONLY: No markdown, no stage directions like [laughs], no bullets.\n"
        'Return ONLY valid JSON: {"turns":[{"speaker":"A","text":"..."},{"speaker":"B","text":"..."}]}'
    )
    usr_prompt = "TODAY'S TOP STORIES TO DISCUSS ON THE SHOW:\n\n" + "\n\n---\n\n".join(briefs)

    turns = _call_fast_podcast_llm(sys_prompt, usr_prompt, duo, max_tokens=2100, max_turns=16)
    if turns:
        return turns
    return _build_fallback_roundup_turns(articles, duo, desk_label=desk_label)


_VOICE_FALLBACKS = {
    'en-US-AvaNeural': 'en-US-JennyNeural',
    'en-US-AndrewNeural': 'en-US-GuyNeural',
    'en-US-EmmaNeural': 'en-US-AriaNeural',
    'en-US-BrianNeural': 'en-US-ChristopherNeural',
    'en-GB-SoniaNeural': 'en-GB-LibbyNeural',
    'en-GB-RyanNeural': 'en-GB-ThomasNeural',
}


async def _synth_one_turn(
    text: str,
    voice_id: str,
    rate: str = '+2%',
    sem: asyncio.Semaphore | None = None,
) -> tuple[bytes, float]:
    import edge_tts

    async def _run_once(vid: str) -> tuple[bytes, float]:
        comm = edge_tts.Communicate(text, voice=vid, rate=rate)
        buf = bytearray()
        last_end = 0.0
        async for msg in comm.stream():
            mtype = msg.get('type')
            if mtype == 'audio':
                buf.extend(msg['data'])
            elif mtype in ('SentenceBoundary', 'WordBoundary'):
                end_s = ((msg.get('offset') or 0) + (msg.get('duration') or 0)) / 10_000_000.0
                if end_s > last_end:
                    last_end = end_s
        raw = bytes(buf)
        if not raw:
            raise RuntimeError('Empty audio chunk returned by TTS stream.')
        dur = last_end if last_end > 0.3 else (len(raw) / 6000.0)
        return raw, dur

    last_err: Exception | None = None
    attempts = [
        (voice_id, 0.0),
        (voice_id, 0.3),
        (_VOICE_FALLBACKS.get(voice_id, voice_id), 0.6),
    ]
    for vid, delay_s in attempts:
        if delay_s:
            await asyncio.sleep(delay_s)
        try:
            if sem is not None:
                async with sem:
                    return await asyncio.wait_for(_run_once(vid), timeout=12.0)
            return await asyncio.wait_for(_run_once(vid), timeout=12.0)
        except Exception as exc:
            last_err = exc
    raise last_err or RuntimeError('TTS synthesis failed after retries.')


async def _synthesize_podcast_async(turns: list[dict[str, str]], duo: dict[str, Any]) -> tuple[bytes, float]:
    """Synthesize two-host turns with bounded concurrency (max 6 sockets), 12s per-turn timeout, and automatic retry."""
    sem = asyncio.Semaphore(6)
    tasks = []
    for t in turns:
        host = duo['B'] if t['speaker'] == 'B' else duo['A']
        tasks.append(_synth_one_turn(t['text'], host['voice'], host.get('rate', '+2%'), sem=sem))

    results = await asyncio.gather(*tasks)
    combined = bytearray()
    total_dur = 0.0
    for chunk_bytes, chunk_dur in results:
        if chunk_bytes:
            combined.extend(chunk_bytes)
            total_dur += chunk_dur

    mp3_bytes = bytes(combined)
    if not mp3_bytes:
        raise RuntimeError('Podcast synthesis produced empty audio.')

    cbr_dur = len(mp3_bytes) / 6000.0
    final_dur = round(max(total_dur, cbr_dur * 0.92), 2)
    return mp3_bytes, final_dur


def synthesize_podcast_mp3(turns: list[dict[str, str]], duo: dict[str, Any]) -> tuple[bytes, float]:
    """Synchronously synthesize a full multi-host podcast MP3 in parallel."""
    try:
        return asyncio.run(_synthesize_podcast_async(turns, duo))
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(_synthesize_podcast_async(turns, duo))
        finally:
            loop.close()


# Backwards-compatible helper used by unit tests
def synthesize_neural_mp3(script: str, voice_id: str = DEFAULT_VOICE_ID) -> tuple[bytes, float]:
    voice = resolve_voice(voice_id)
    duo = {'A': {'voice': voice['id'], 'rate': '+0%'}, 'B': {'voice': voice['id'], 'rate': '+0%'}}
    return synthesize_podcast_mp3([{'speaker': 'A', 'text': script}], duo)


def _r2_audio_public_url(object_key: str) -> str:
    from app.utils.r2_helper import get_r2_endpoint_url

    cfg = current_app.config
    public_base = (cfg.get('R2_PUBLIC_URL') or '').strip().rstrip('/')
    if public_base:
        return f'{public_base}/{object_key}'
    bucket = cfg.get('R2_BUCKET_NAME') or ''
    return f'{get_r2_endpoint_url()}/{bucket}/{object_key}'


def _serve_or_store_podcast(
    object_key: str,
    duo: dict[str, Any],
    mode_label: str,
    est_seconds: int,
    turns_builder,
    extra_fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Shared permanent Cloudflare R2 + local fallback cache for both single-story & daily roundup podcasts."""
    from app.utils.r2_helper import get_r2_client, is_r2_configured

    extras = extra_fields or {}

    # 1. Cloudflare R2 permanent CDN cache
    if is_r2_configured():
        bucket = current_app.config['R2_BUCKET_NAME']
        s3 = get_r2_client()
        try:
            head = s3.head_object(Bucket=bucket, Key=object_key)
            meta = head.get('Metadata') or {}
            try:
                cached_dur = float(meta.get('duration_seconds') or 0)
            except (TypeError, ValueError):
                cached_dur = 0.0
            if cached_dur <= 1.0:
                clen = int(head.get('ContentLength') or 0)
                cached_dur = (clen / 6000.0) if clen > 0 else float(est_seconds)
            return {
                'ok': True,
                'audio_url': _r2_audio_public_url(object_key),
                'duration_seconds': round(cached_dur, 1),
                'duration_label': format_duration(cached_dur),
                'hosts': duo['hosts_label'],
                'format': 'podcast',
                'mode': mode_label,
                'cached': True,
                'storage': 'r2',
                **extras,
            }
        except Exception:
            pass

        turns = turns_builder()
        mp3_bytes, duration_sec = synthesize_podcast_mp3(turns, duo)
        s3.put_object(
            Bucket=bucket,
            Key=object_key,
            Body=mp3_bytes,
            ContentType='audio/mpeg',
            CacheControl='public, max-age=31536000, immutable',
            Metadata={'duration_seconds': f'{duration_sec:.2f}', 'hosts': duo['hosts_label']},
        )
        return {
            'ok': True,
            'audio_url': _r2_audio_public_url(object_key),
            'duration_seconds': round(duration_sec, 1),
            'duration_label': format_duration(duration_sec),
            'hosts': duo['hosts_label'],
            'format': 'podcast',
            'mode': mode_label,
            'cached': False,
            'storage': 'r2',
            **extras,
        }

    # 2. Local filesystem cache fallback (development & tests)
    upload_root = current_app.config.get('UPLOAD_FOLDER') or os.path.join(current_app.static_folder, 'uploads')
    local_abs = os.path.join(upload_root, object_key)
    os.makedirs(os.path.dirname(local_abs), exist_ok=True)

    if os.path.isfile(local_abs) and os.path.getsize(local_abs) > 1000:
        cached_dur = os.path.getsize(local_abs) / 6000.0
        return {
            'ok': True,
            'audio_url': f'/uploads/{object_key}',
            'duration_seconds': round(cached_dur, 1),
            'duration_label': format_duration(cached_dur),
            'hosts': duo['hosts_label'],
            'format': 'podcast',
            'mode': mode_label,
            'cached': True,
            'storage': 'local',
            **extras,
        }

    turns = turns_builder()
    mp3_bytes, duration_sec = synthesize_podcast_mp3(turns, duo)
    with open(local_abs, 'wb') as fh:
        fh.write(mp3_bytes)

    return {
        'ok': True,
        'audio_url': f'/uploads/{object_key}',
        'duration_seconds': round(duration_sec, 1),
        'duration_label': format_duration(duration_sec),
        'hosts': duo['hosts_label'],
        'format': 'podcast',
        'mode': mode_label,
        'cached': False,
        'storage': 'local',
        **extras,
    }


def get_or_generate_article_audio(article, voice_id: str | None = None, mode: str = 'full') -> dict[str, Any]:
    """Return permanently cached R2 MP3 for an article's 2.5–3.5 minute two-host studio podcast."""
    clean_mode = 'brief' if str(mode or '').strip().lower() == 'brief' else 'full'
    duo = select_podcast_duo(article)
    source_prose = build_article_narration_script(article, mode='full')
    if not source_prose or len(source_prose) < 12:
        return {'ok': False, 'error': 'Story does not contain enough text for podcast discussion.'}

    digest = hashlib.sha1(f"podcast-v5|{duo['id']}|{clean_mode}|{source_prose}".encode('utf-8')).hexdigest()[:12]
    safe_slug = re.sub(r'[^a-z0-9-]+', '-', (article.slug or f'story-{article.id}').lower()).strip('-')[:60] or 'story'
    object_key = f"audio/podcast/{safe_slug}-{duo['id']}-{clean_mode}-{digest}.mp3"

    return _serve_or_store_podcast(
        object_key=object_key,
        duo=duo,
        mode_label=clean_mode,
        est_seconds=estimate_audio_duration(article, mode=clean_mode),
        turns_builder=lambda: generate_podcast_dialogue(article, duo, mode=clean_mode),
    )


def get_or_generate_daily_roundup_audio(articles: list, desk_slug: str = '', desk_name: str = '') -> dict[str, Any]:
    """
    Return permanently cached R2 MP3 for the flagship multi-story PSG Daily Newsroom Podcast
    discussing today's top 4–5 latest stories (used on the homepage & /audio studio hero).
    """
    top_stories = list(articles or [])[:5]
    if not top_stories:
        return {'ok': False, 'error': 'No published stories available for the daily podcast show.'}

    duo = PODCAST_DUOS['studio_hd']
    sig_parts = [f"{a.id}:{(a.title or '')[:60]}" for a in top_stories]
    safe_desk = re.sub(r'[^a-z0-9-]+', '-', (desk_slug or 'all').lower()).strip('-') or 'all'
    digest = hashlib.sha1(f"roundup-v5|{duo['id']}|{safe_desk}|{'|'.join(sig_parts)}".encode('utf-8')).hexdigest()[:12]
    object_key = f"audio/podcast/roundup-{safe_desk}-{digest}.mp3"

    show_title = f"PSG {desk_name} Podcast Round-Up" if desk_name else "PSG Daily Newsroom Podcast"
    return _serve_or_store_podcast(
        object_key=object_key,
        duo=duo,
        mode_label='roundup',
        est_seconds=215,
        turns_builder=lambda: generate_daily_roundup_dialogue(top_stories, duo, desk_label=desk_name),
        extra_fields={
            'title': show_title,
            'stories_covered': len(top_stories),
            'desk': safe_desk,
        },
    )
