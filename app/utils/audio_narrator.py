"""
PSG Global Media — Ultra-Fast Two-Host AI News Podcast Engine & R2 Audio Cache.

Turns every news story into a natural, lively two-host studio podcast discussion
(like BBC Global News Podcast — NOT robotic word-for-word reading) using:
- Fast NVIDIA NIM conversational script generation (with instant fallback)
- Parallel `asyncio.gather()` free Microsoft Edge Neural TTS synthesis (~1.2s!)
- Auto-selected British (Clara & David) or Nigerian (Amaka & Tunde) presenter duos
- Permanent Cloudflare R2 CDN MP3 caching for instant (<0.2s) repeat playback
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

from app.utils.story_quality import public_story_blocks


DEFAULT_VOICE_ID = 'en-GB-SoniaNeural'

PODCAST_DUOS = {
    'global': {
        'id': 'global',
        'hosts_label': 'Clara & David',
        'A': {'name': 'Clara', 'voice': 'en-GB-SoniaNeural', 'rate': '+4%'},
        'B': {'name': 'David', 'voice': 'en-GB-RyanNeural', 'rate': '+4%'},
    },
    'nigeria': {
        'id': 'nigeria',
        'hosts_label': 'Amaka & Tunde',
        'A': {'name': 'Amaka', 'voice': 'en-NG-EzinneNeural', 'rate': '+4%'},
        'B': {'name': 'Tunde', 'voice': 'en-NG-AbeoNeural', 'rate': '+4%'},
    },
}

# Retained for backwards API compatibility
VOICE_CATALOG: list[dict[str, str]] = [
    {'id': 'en-GB-SoniaNeural', 'short': 'clara', 'name': 'Clara', 'label': 'Clara · Studio Anchor', 'accent': 'British', 'gender': 'Female', 'role': 'Lead Host'},
    {'id': 'en-GB-RyanNeural', 'short': 'david', 'name': 'David', 'label': 'David · Senior Analyst', 'accent': 'British', 'gender': 'Male', 'role': 'Co-Host'},
    {'id': 'en-NG-EzinneNeural', 'short': 'amaka', 'name': 'Amaka', 'label': 'Amaka · Lagos Anchor', 'accent': 'Nigerian', 'gender': 'Female', 'role': 'Lead Host'},
    {'id': 'en-NG-AbeoNeural', 'short': 'tunde', 'name': 'Tunde', 'label': 'Tunde · Abuja Analyst', 'accent': 'Nigerian', 'gender': 'Male', 'role': 'Co-Host'},
]

VOICE_MAP = {v['id']: v for v in VOICE_CATALOG}

_NIGERIA_SIGNALS = (
    'nigeria', 'nigerian', 'lagos', 'abuja', 'tinubu', 'cbn', 'naira', 'efcc',
    'nnpc', 'pdp', 'apc', 'super eagles', 'nollywood', 'kano', 'port harcourt',
    'ibadan', 'enugu', 'anambra', 'rivers state', 'edo state', 'benue', 'kaduna',
    'dangote', 'afrobeats', 'inec', 'senate', 'nass', 'fct',
)

_CURRENCY_RE = re.compile(
    r'([₦$£€])\s*(\d+(?:[.,]\d+)?)\s*(tn|trillion|bn|billion|m|million|k|thousand)?\b',
    re.IGNORECASE,
)
_CURRENCY_NAMES = {'₦': 'naira', '$': 'dollars', '£': 'pounds', '€': 'euros'}
_SCALE_WORDS = {
    'tn': 'trillion', 'trillion': 'trillion',
    'bn': 'billion', 'billion': 'billion',
    'm': 'million', 'million': 'million',
    'k': 'thousand', 'thousand': 'thousand',
}
_ACRONYM_MAP = {
    'PSG': 'P. S. G.', 'CBN': 'C. B. N.', 'EFCC': 'E. F. C. C.', 'NNPC': 'N. N. P. C.',
    'NNPCL': 'N. N. P. C. Limited', 'NFF': 'N. F. F.', 'FCT': 'F. C. T.',
    'FG': 'Federal Government', 'UK': 'U. K.', 'US': 'U. S.', 'USA': 'U. S. A.',
    'UN': 'U. N.', 'EU': 'E. U.', 'AU': 'African Union', 'IMF': 'I. M. F.',
    'GDP': 'G. D. P.', 'CEO': 'C. E. O.', 'CFO': 'C. F. O.', 'AI': 'A. I.',
    'VAT': 'V. A. T.', 'FX': 'foreign exchange', 'NGN': 'naira',
    'USD': 'U. S. dollars', 'GBP': 'British pounds',
}
_ACRONYM_RE = re.compile(r'\b(' + '|'.join(re.escape(k) for k in _ACRONYM_MAP) + r')\b')
_CREDIT_LINE_RE = re.compile(
    r'^\s*(?:reporting compiled and adapted by psg global media|photo via\b|credit:|image source:)',
    re.IGNORECASE,
)
_STAGE_DIR_RE = re.compile(r'\[[^\]]{1,40}\]|\([^)]{1,30}\)')
_TAG_RE = re.compile(r'<[^>]+>')
_WS_RE = re.compile(r'\s+')


def resolve_voice(voice_id: str | None) -> dict[str, str]:
    vid = (voice_id or '').strip()
    return VOICE_MAP.get(vid, VOICE_MAP[DEFAULT_VOICE_ID])


def select_podcast_duo(article) -> dict[str, Any]:
    """Automatically choose Nigerian (Amaka & Tunde) or Global (Clara & David) hosts."""
    blob = ' '.join([
        str(getattr(article, 'title', '') or ''),
        str(getattr(article, 'subtitle', '') or ''),
        str(getattr(article, 'ai_summary', '') or ''),
        str(getattr(article.category, 'name', '') if getattr(article, 'category', None) else ''),
    ]).lower()
    if any(sig in blob for sig in _NIGERIA_SIGNALS):
        return PODCAST_DUOS['nigeria']
    return PODCAST_DUOS['global']


def format_duration(seconds: int | float) -> str:
    """Format seconds as broadcast M:SS (e.g. 1:42 or 0:55)."""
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
    """Normalize punctuation, currencies, and acronyms for natural spoken delivery."""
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

    out = _CURRENCY_RE.sub(_replace_currency, text)
    out = _STAGE_DIR_RE.sub(' ', out)
    out = out.replace('—', ', ').replace('–', ' to ').replace('&', ' and ').replace('*', '')
    out = _ACRONYM_RE.sub(lambda m: _ACRONYM_MAP[m.group(1)], out)
    out = re.sub(r'https?://\S+', '', out)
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
    """Extract clean article prose & quotes (used as source facts for podcast discussion)."""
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
            raw = _clean_plain(block.get('content'))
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
                raw = _clean_plain(item)
                if raw:
                    parts.append(_ensure_sentence_end(prepare_broadcast_text(raw)))

    if len(parts) <= 1:
        fallback = prepare_broadcast_text(_clean_plain(getattr(article, 'searchable_text', '') or ''))
        if fallback:
            parts.append(_ensure_sentence_end(fallback))

    return '\n\n'.join(parts)[:5500].strip()


def estimate_audio_duration(article, mode: str = 'full') -> int:
    """Estimate natural two-host AI podcast duration in seconds."""
    if mode == 'brief':
        return 52
    body_words = len(build_article_narration_script(article, mode='full').split())
    # Crisp 2-host podcast discussion scales smoothly between 1:10 and 2:05
    if body_words >= 450:
        return 112
    if body_words >= 250:
        return 94
    return 74


def _build_fallback_podcast_turns(article, duo: dict[str, Any], mode: str = 'full') -> list[dict[str, str]]:
    """Instant conversational 2-host fallback discussion if LLM is unavailable."""
    host_a = duo['A']['name']
    host_b = duo['B']['name']
    cat_name = article.category.name if getattr(article, 'category', None) else 'News'
    title = prepare_broadcast_text(_clean_plain(article.title))
    subtitle = prepare_broadcast_text(_clean_plain(getattr(article, 'subtitle', '') or ''))

    raw_paras = []
    for block in public_story_blocks(getattr(article, 'content_blocks', None) or []):
        if block.get('type') == 'paragraph':
            txt = prepare_broadcast_text(_clean_plain(block.get('content')))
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
            'text': f"Welcome to P. S. G. Global Media. I'm {host_a}, joined by {host_b} on the {cat_name} desk. Today we're unpacking a major development: {title}.",
        },
        {
            'speaker': 'B',
            'text': f"Thanks {host_a}. Here is the core of what is unfolding. {p1}",
        },
    ]
    if p2:
        turns.append({
            'speaker': 'A',
            'text': f"That raises an immediate question about the wider picture. What else is driving this story right now?",
        })
        turns.append({
            'speaker': 'B',
            'text': p2,
        })
    if mode != 'brief' and p3:
        turns.append({
            'speaker': 'A',
            'text': f"And looking closely at the details behind the headlines, {p3}",
        })
    if mode != 'brief' and p4 and p4 != p2 and p4 != p3:
        turns.append({
            'speaker': 'B',
            'text': f"Looking ahead, {p4} It is definitely a story we will keep tracking closely.",
        })
    else:
        turns.append({
            'speaker': 'B',
            'text': "We will keep following every development as more details emerge. Thanks for listening to P. S. G. Global Media.",
        })

    return [{'speaker': t['speaker'], 'text': _ensure_sentence_end(prepare_broadcast_text(t['text']))} for t in turns if t['text'].strip()]


def generate_podcast_dialogue(article, duo: dict[str, Any], mode: str = 'full') -> list[dict[str, str]]:
    """
    Use fast NVIDIA NIM (~1.8s) to craft an authentic, lively two-host BBC-style podcast
    conversation discussing the story (not reading it verbatim), with instant fallback.
    """
    from app.models.setting import SiteSetting
    from app.utils.ai_newsroom import NVIDIA_BASE_URL, NVIDIA_RECOMMENDED_MODELS, _model_extra_kwargs, get_nvidia_api_key

    source_prose = build_article_narration_script(article, mode='full')
    if not source_prose or len(source_prose.split()) < 12:
        return _build_fallback_podcast_turns(article, duo, mode=mode)

    try:
        settings = SiteSetting.get_all()
        api_key = get_nvidia_api_key(settings)
    except Exception:
        api_key = (os.getenv('NVIDIA_API_KEY') or '').strip()

    if not api_key:
        return _build_fallback_podcast_turns(article, duo, mode=mode)

    host_a = duo['A']['name']
    host_b = duo['B']['name']
    cat_name = article.category.name if getattr(article, 'category', None) else 'News'
    turn_target = (
        'exactly 4 alternating turns (A, B, A, B — around 115 words total)'
        if mode == 'brief'
        else 'exactly 6 alternating turns (A, B, A, B, A, B — around 175 to 210 words total)'
    )

    sys_prompt = (
        f"You are the executive producer of PSG Global Media's BBC-style daily news podcast.\n"
        f"Write a natural, intelligent, warm two-host studio conversation between {host_a} (speaker 'A', female Lead Anchor) "
        f"and {host_b} (speaker 'B', male Senior Analyst) discussing this {cat_name} story.\n"
        "STRICT RULES:\n"
        "1. DISCUSS the story like real BBC podcast hosts — DO NOT read the article word for word.\n"
        "2. Use natural conversational flow: open straight into the story, ask sharp follow-up questions, explain WHY it matters and what happens next.\n"
        f"3. Speaker 'A' is {host_a}; speaker 'B' is {host_b}. Never address yourself by your own name, and NEVER say 'Good morning' or 'Good evening'.\n"
        "4. Stay 100% factual to the article — never invent facts, quotes, or statistics.\n"
        f"5. Structure: {turn_target}. Keep each turn crisp (1 to 3 spoken sentences).\n"
        "6. Write clean spoken English: NO markdown, NO stage directions like [laughs] or (pauses), NO bullet symbols.\n"
        'Return ONLY valid JSON: {"turns":[{"speaker":"A","text":"..."},{"speaker":"B","text":"..."}]}'
    )
    usr_prompt = f"STORY TITLE: {article.title}\n\nREPORT FACTS:\n{source_prose[:3600]}"

    # Prefer ultra-fast Lightning 30B (~2.5s), then Super 120B / Qwen4 (~4.3s)
    fast_models = [
        'nvidia/nemotron-3.5-lightning-30b-a3b',
        'nvidia/nemotron-3.5-super-vl-120b-a12b',
        'qwen/qwen4-35b-a3b',
    ]
    host_a_low, host_b_low = host_a.lower(), host_b.lower()
    for cand in fast_models:
        if cand not in NVIDIA_RECOMMENDED_MODELS:
            continue
        try:
            payload = json.dumps({
                'model': cand,
                'messages': [
                    {'role': 'system', 'content': sys_prompt},
                    {'role': 'user', 'content': usr_prompt},
                ],
                'temperature': 0.55,
                'max_tokens': 650,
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
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            content = (((data.get('choices') or [{}])[0].get('message') or {}).get('content') or '').strip()
            s, e = content.find('{'), content.rfind('}')
            if s == -1 or e == -1:
                continue
            parsed = json.loads(content[s:e + 1])
            raw_turns = parsed.get('turns') or []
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
                # Guard against host addressing themselves by their own name
                own_name = host_a if spk == 'A' else host_b
                other_name = host_b if spk == 'A' else host_a
                txt = re.sub(rf',\s*{re.escape(own_name)}\b', f', {other_name}', txt)
                cleaned.append({'speaker': spk, 'text': txt})
            a_turns = sum(1 for t in cleaned if t['speaker'] == 'A')
            b_turns = sum(1 for t in cleaned if t['speaker'] == 'B')
            if len(cleaned) >= 4 and a_turns >= 2 and b_turns >= 2:
                return cleaned[:8]
        except Exception:
            continue

    return _build_fallback_podcast_turns(article, duo, mode=mode)


async def _synth_one_turn(text: str, voice_id: str, rate: str = '+4%') -> tuple[bytes, float]:
    import edge_tts

    comm = edge_tts.Communicate(text, voice=voice_id, rate=rate)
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
    dur = last_end if last_end > 0.3 else (len(raw) / 6000.0)
    return raw, dur


async def _synthesize_podcast_async(turns: list[dict[str, str]], duo: dict[str, Any]) -> tuple[bytes, float]:
    """Synthesize ALL two-host turns in parallel via asyncio.gather (~1.2s total!)."""
    tasks = []
    for t in turns:
        host = duo['B'] if t['speaker'] == 'B' else duo['A']
        tasks.append(_synth_one_turn(t['text'], host['voice'], host.get('rate', '+4%')))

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

    # Use accurate MP3 CBR byte length check as floor so scrubber matches real duration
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


def get_or_generate_article_audio(article, voice_id: str | None = None, mode: str = 'full') -> dict[str, Any]:
    """
    Return a permanently cached Cloudflare R2 (or local fallback) MP3 URL for an article's
    two-host AI Podcast discussion. First run takes ~2.5-3.8s via parallel synthesis;
    all subsequent plays stream instantly (<0.2s) from R2 CDN.
    """
    from app.utils.r2_helper import get_r2_client, is_r2_configured

    clean_mode = 'brief' if str(mode or '').strip().lower() == 'brief' else 'full'
    duo = select_podcast_duo(article)
    source_prose = build_article_narration_script(article, mode='full')
    if not source_prose or len(source_prose) < 12:
        return {'ok': False, 'error': 'Story does not contain enough text for podcast discussion.'}

    # Content-addressed deterministic key so repeat hits skip BOTH LLM and TTS completely!
    digest = hashlib.sha1(f"podcast-v3|{duo['id']}|{clean_mode}|{source_prose}".encode('utf-8')).hexdigest()[:12]
    safe_slug = re.sub(r'[^a-z0-9-]+', '-', (article.slug or f'story-{article.id}').lower()).strip('-')[:60] or 'story'
    object_key = f"audio/podcast/{safe_slug}-{duo['id']}-{clean_mode}-{digest}.mp3"
    est_seconds = estimate_audio_duration(article, mode=clean_mode)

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
                'mode': clean_mode,
                'cached': True,
                'storage': 'r2',
            }
        except Exception:
            pass

        turns = generate_podcast_dialogue(article, duo, mode=clean_mode)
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
            'mode': clean_mode,
            'cached': False,
            'storage': 'r2',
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
            'mode': clean_mode,
            'cached': True,
            'storage': 'local',
        }

    turns = generate_podcast_dialogue(article, duo, mode=clean_mode)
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
        'mode': clean_mode,
        'cached': False,
        'storage': 'local',
    }
