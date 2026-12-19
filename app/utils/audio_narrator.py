"""
PSG Global Media — Free Studio Neural Audio Narrator & Cloudflare R2 Audio Cache.

Generates broadcast-quality human neural narration (100% free via Microsoft Edge
Neural TTS voices: BBC-style British & authentic Nigerian anchors) and caches
MP3 files permanently in Cloudflare R2 (or local /uploads/audio fallback) so
every repeat listener streams instantly with exact duration & smooth scrubbing.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
from html import unescape
from typing import Any

from flask import current_app

from app.utils.story_quality import public_story_blocks


DEFAULT_VOICE_ID = 'en-GB-SoniaNeural'

VOICE_CATALOG: list[dict[str, str]] = [
    {
        'id': 'en-GB-SoniaNeural',
        'short': 'sonia',
        'name': 'Sonia',
        'label': 'Sonia · UK',
        'accent': 'British',
        'gender': 'Female',
        'role': 'BBC-Style Anchor',
    },
    {
        'id': 'en-GB-RyanNeural',
        'short': 'ryan',
        'name': 'Ryan',
        'label': 'Ryan · UK',
        'accent': 'British',
        'gender': 'Male',
        'role': 'World Desk Anchor',
    },
    {
        'id': 'en-NG-EzinneNeural',
        'short': 'ezinne',
        'name': 'Ezinne',
        'label': 'Ezinne · NG',
        'accent': 'Nigerian',
        'gender': 'Female',
        'role': 'Lagos Studio Presenter',
    },
    {
        'id': 'en-NG-AbeoNeural',
        'short': 'abeo',
        'name': 'Abeo',
        'label': 'Abeo · NG',
        'accent': 'Nigerian',
        'gender': 'Male',
        'role': 'Abuja Evening Anchor',
    },
]

VOICE_MAP = {v['id']: v for v in VOICE_CATALOG}

# Broadcast pronunciation helpers so acronyms & currencies sound natural
_CURRENCY_RE = re.compile(
    r'([₦$£€])\s*(\d+(?:[.,]\d+)?)\s*(tn|trillion|bn|billion|m|million|k|thousand)?\b',
    re.IGNORECASE,
)
_CURRENCY_NAMES = {
    '₦': 'naira',
    '$': 'dollars',
    '£': 'pounds',
    '€': 'euros',
}
_SCALE_WORDS = {
    'tn': 'trillion',
    'trillion': 'trillion',
    'bn': 'billion',
    'billion': 'billion',
    'm': 'million',
    'million': 'million',
    'k': 'thousand',
    'thousand': 'thousand',
}

_ACRONYM_MAP = {
    'PSG': 'P. S. G.',
    'CBN': 'C. B. N.',
    'EFCC': 'E. F. C. C.',
    'NNPC': 'N. N. P. C.',
    'NNPCL': 'N. N. P. C. Limited',
    'NFF': 'N. F. F.',
    'FCT': 'F. C. T.',
    'FG': 'Federal Government',
    'UK': 'U. K.',
    'US': 'U. S.',
    'USA': 'U. S. A.',
    'UN': 'U. N.',
    'EU': 'E. U.',
    'AU': 'African Union',
    'IMF': 'I. M. F.',
    'GDP': 'G. D. P.',
    'CEO': 'C. E. O.',
    'CFO': 'C. F. O.',
    'AI': 'A. I.',
    'VAT': 'V. A. T.',
    'FX': 'foreign exchange',
    'NGN': 'naira',
    'USD': 'U. S. dollars',
    'GBP': 'British pounds',
}
_ACRONYM_RE = re.compile(r'\b(' + '|'.join(re.escape(k) for k in _ACRONYM_MAP) + r')\b')
_CREDIT_LINE_RE = re.compile(
    r'^\s*(?:reporting compiled and adapted by psg global media|photo via\b|credit:|image source:)',
    re.IGNORECASE,
)
_TAG_RE = re.compile(r'<[^>]+>')
_WS_RE = re.compile(r'\s+')
_MAX_SCRIPT_CHARS = 10_500


def resolve_voice(voice_id: str | None) -> dict[str, str]:
    vid = (voice_id or '').strip()
    return VOICE_MAP.get(vid, VOICE_MAP[DEFAULT_VOICE_ID])


def format_duration(seconds: int | float) -> str:
    """Format seconds as broadcast MM:SS (e.g. 02:45 or 1:04:10)."""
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
    """Normalize punctuation, currencies, and acronyms for natural newsreader delivery."""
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
    out = out.replace('—', ', ').replace('–', ' to ').replace('&', ' and ')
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
    """Build a natural BBC-style spoken script from an Article model."""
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

    # Full story narration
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
        elif kind == 'pullquote':
            raw = _clean_plain(block.get('content'))
            if raw:
                parts.append(_ensure_sentence_end(prepare_broadcast_text(raw)))
        elif kind == 'list':
            for item in block.get('items') or []:
                raw = _clean_plain(item)
                if raw:
                    parts.append(_ensure_sentence_end(prepare_broadcast_text(raw)))

    if len(parts) <= 1:
        fallback = prepare_broadcast_text(_clean_plain(getattr(article, 'searchable_text', '') or ''))
        if fallback:
            parts.append(_ensure_sentence_end(fallback))

    # Respect serverless latency cap while always finishing on a sentence boundary
    assembled = ''
    for seg in parts:
        candidate = f'{assembled}\n\n{seg}' if assembled else seg
        if len(candidate) > _MAX_SCRIPT_CHARS:
            break
        assembled = candidate

    return assembled.strip()


def estimate_audio_duration(article, mode: str = 'full') -> int:
    """Estimate natural spoken duration in seconds (~155 words/minute)."""
    script = build_article_narration_script(article, mode=mode)
    words = len(script.split())
    if words <= 0:
        return 25 if mode == 'brief' else 60
    est = int(round((words / 155.0) * 60.0))
    return max(12 if mode == 'brief' else 30, est)


async def _synthesize_edge_tts_async(script: str, voice_id: str) -> tuple[bytes, float]:
    import edge_tts

    comm = edge_tts.Communicate(script, voice=voice_id, rate='+0%')
    audio_buf = bytearray()
    last_end_sec = 0.0

    async for msg in comm.stream():
        mtype = msg.get('type')
        if mtype == 'audio':
            audio_buf.extend(msg['data'])
        elif mtype in ('SentenceBoundary', 'WordBoundary'):
            offset = msg.get('offset') or 0
            dur = msg.get('duration') or 0
            end_sec = (offset + dur) / 10_000_000.0
            if end_sec > last_end_sec:
                last_end_sec = end_sec

    mp3_bytes = bytes(audio_buf)
    if not mp3_bytes:
        raise RuntimeError('Neural TTS returned empty audio payload.')

    # Edge TTS streams 24kHz 48kbps mono CBR MP3 (~6,000 bytes/sec)
    cbr_sec = len(mp3_bytes) / 6000.0
    duration_sec = last_end_sec if last_end_sec > 1.0 else cbr_sec
    return mp3_bytes, round(duration_sec, 2)


def synthesize_neural_mp3(script: str, voice_id: str = DEFAULT_VOICE_ID) -> tuple[bytes, float]:
    """Synchronously synthesize natural MP3 audio via free Edge Neural TTS."""
    voice = resolve_voice(voice_id)
    try:
        return asyncio.run(_synthesize_edge_tts_async(script, voice['id']))
    except RuntimeError:
        # Handle environments where an event loop is already running
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(_synthesize_edge_tts_async(script, voice['id']))
        finally:
            loop.close()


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
    Return a cached R2 (or local fallback) MP3 URL for an article + voice.
    Synthesizes on first play (~1.5-4s) and caches permanently for instant repeat playback.
    """
    from app.utils.r2_helper import get_r2_client, is_r2_configured

    clean_mode = 'brief' if str(mode or '').strip().lower() == 'brief' else 'full'
    voice = resolve_voice(voice_id)
    script = build_article_narration_script(article, mode=clean_mode)
    if not script or len(script) < 12:
        return {'ok': False, 'error': 'Story does not contain enough text for audio narration.'}

    digest = hashlib.sha1(f"v2|{voice['id']}|{clean_mode}|{script}".encode('utf-8')).hexdigest()[:12]
    safe_slug = re.sub(r'[^a-z0-9-]+', '-', (article.slug or f'story-{article.id}').lower()).strip('-')[:60] or 'story'
    object_key = f"audio/v2/{safe_slug}-{voice['short']}-{clean_mode}-{digest}.mp3"
    est_seconds = estimate_audio_duration(article, mode=clean_mode)

    # 1. Cloudflare R2 permanent CDN cache path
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
                'voice': voice,
                'mode': clean_mode,
                'cached': True,
                'storage': 'r2',
            }
        except Exception:
            pass

        mp3_bytes, duration_sec = synthesize_neural_mp3(script, voice['id'])
        s3.put_object(
            Bucket=bucket,
            Key=object_key,
            Body=mp3_bytes,
            ContentType='audio/mpeg',
            CacheControl='public, max-age=31536000, immutable',
            Metadata={'duration_seconds': f'{duration_sec:.2f}', 'voice': voice['id']},
        )
        return {
            'ok': True,
            'audio_url': _r2_audio_public_url(object_key),
            'duration_seconds': round(duration_sec, 1),
            'duration_label': format_duration(duration_sec),
            'voice': voice,
            'mode': clean_mode,
            'cached': False,
            'storage': 'r2',
        }

    # 2. Local filesystem cache fallback (development & tests)
    upload_root = current_app.config.get('UPLOAD_FOLDER') or os.path.join(current_app.static_folder, 'uploads')
    local_rel = object_key
    local_abs = os.path.join(upload_root, local_rel)
    os.makedirs(os.path.dirname(local_abs), exist_ok=True)

    if os.path.isfile(local_abs) and os.path.getsize(local_abs) > 1000:
        cached_dur = os.path.getsize(local_abs) / 6000.0
        return {
            'ok': True,
            'audio_url': f'/uploads/{local_rel}',
            'duration_seconds': round(cached_dur, 1),
            'duration_label': format_duration(cached_dur),
            'voice': voice,
            'mode': clean_mode,
            'cached': True,
            'storage': 'local',
        }

    mp3_bytes, duration_sec = synthesize_neural_mp3(script, voice['id'])
    with open(local_abs, 'wb') as fh:
        fh.write(mp3_bytes)

    return {
        'ok': True,
        'audio_url': f'/uploads/{local_rel}',
        'duration_seconds': round(duration_sec, 1),
        'duration_label': format_duration(duration_sec),
        'voice': voice,
        'mode': clean_mode,
        'cached': False,
        'storage': 'local',
    }
