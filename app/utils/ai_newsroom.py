"""
PSG Global Media — Automated AI Newsroom Engine (NVIDIA NIM + Permitted Sources).
Fetches breaking & latest reports from permitted sources (BBC News by default +
any admin-added websites/RSS feeds), extracts text, hero images, and embedded
videos, mirrors images cleanly to Cloudflare R2, rewrites into original BBC-style
journalism via NVIDIA NIM, and publishes or saves to draft automatically.
"""
from __future__ import annotations

import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html import unescape

from slugify import slugify

NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"

# Live-benchmarked, fast, always-available NVIDIA NIM models (ordered by speed & reliability)
NVIDIA_RECOMMENDED_MODELS = [
    "nvidia/nemotron-3.5-lightning-30b-a3b",
    "nvidia/nemotron-3.5-bolt-e4b",
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "poolside/laguna-xs-2.1",
    "qwen/qwen4-35b-a3b",
]

THINKING_TOGGLE_MODELS = (
    "nvidia/nemotron-3.5-lightning-30b-a3b",
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "qwen/qwen4-35b-a3b",
)

USER_AGENT = (
    "Mozilla/5.0 (compatible; PSGGlobalMediaBot/2.0; +https://psgworldmedia.com.ng)"
)


def _model_extra_kwargs(model_id: str) -> dict:
    if any(model_id.startswith(prefix) for prefix in THINKING_TOGGLE_MODELS):
        return {"chat_template_kwargs": {"enable_thinking": False}}
    return {}


def _http_get(url: str, timeout: int = 15, max_bytes: int = 2_500_000) -> tuple[bytes, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/xml, text/xml, text/html;q=0.9, */*;q=0.8",
            "Accept-Language": "en-GB,en;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        ctype = resp.headers.get("Content-Type", "")
        data = resp.read(max_bytes)
        return data, ctype


def get_nvidia_api_key(settings: dict | None = None) -> str:
    """Resolve NVIDIA API key from Admin settings override or Vercel env var."""
    if settings and settings.get("ai_nvidia_api_key", "").strip():
        return settings["ai_nvidia_api_key"].strip()
    return (os.getenv("NVIDIA_API_KEY") or "").strip()


def test_nvidia_models(api_key: str, candidate_models: list[str] | None = None) -> dict:
    """
    Benchmark candidate NVIDIA NIM models with the given API key and pick
    the fastest, working, always-available model.
    """
    if not api_key:
        return {"ok": False, "error": "No NVIDIA API key configured.", "results": []}

    candidates = candidate_models or NVIDIA_RECOMMENDED_MODELS[:4]
    results = []
    best = None

    for model_id in candidates:
        t0 = time.monotonic()
        try:
            body_dict = {
                "model": model_id,
                "messages": [
                    {"role": "system", "content": "Reply with exactly OK."},
                    {"role": "user", "content": "Ping"},
                ],
                "max_tokens": 16,
                "temperature": 0.0,
                **_model_extra_kwargs(model_id),
            }
            payload = json.dumps(body_dict).encode("utf-8")
            req = urllib.request.Request(
                f"{NVIDIA_BASE_URL}/chat/completions",
                data=payload,
                method="POST",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=16) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            reply = ((body.get("choices") or [{}])[0].get("message") or {}).get("content", "").strip()
            entry = {"model": model_id, "ok": bool(reply), "latency_ms": elapsed_ms, "reply": reply[:40]}
            results.append(entry)
            if reply and (best is None or elapsed_ms < best["latency_ms"]):
                best = entry
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="ignore")[:140]
            except Exception:
                pass
            results.append({"model": model_id, "ok": False, "status": e.code, "error": err_body or str(e)})
        except Exception as e:
            results.append({"model": model_id, "ok": False, "error": str(e)[:140]})

    return {
        "ok": best is not None,
        "best_model": best["model"] if best else None,
        "best_latency_ms": best["latency_ms"] if best else None,
        "results": results,
    }


def _strip_tags(html_text: str) -> str:
    text = re.sub(r"<script\b[^>]*>.*?</script>", " ", html_text, flags=re.I | re.S)
    text = re.sub(r"<style\b[^>]*>.*?</style>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _parse_rss_or_atom(xml_bytes: bytes, source_url: str, limit: int = 12) -> list[dict]:
    items: list[dict] = []
    root = ET.fromstring(xml_bytes)

    def _local(tag: str) -> str:
        return tag.split("}", 1)[-1].lower()

    # RSS 2.0 <channel><item>
    for el in root.iter():
        if _local(el.tag) == "item":
            title = ""
            link = ""
            desc = ""
            img = ""
            video = ""
            pub = ""
            for child in el:
                cname = _local(child.tag)
                if cname == "title" and child.text:
                    title = unescape(child.text).strip()
                elif cname == "link" and child.text:
                    link = child.text.strip()
                elif cname in ("description", "summary") and child.text:
                    desc = _strip_tags(child.text)
                elif cname == "pubdate" and child.text:
                    pub = child.text.strip()
                elif cname in ("thumbnail", "content", "enclosure"):
                    url_attr = child.attrib.get("url", "").strip()
                    mtype = (child.attrib.get("type") or "").lower()
                    medium = (child.attrib.get("medium") or "").lower()
                    if url_attr:
                        if "video" in mtype or medium == "video" or url_attr.endswith((".mp4", ".m3u8")):
                            video = video or url_attr
                        elif not img:
                            img = url_attr
            if title and link:
                items.append({
                    "title": title,
                    "url": urllib.parse.urljoin(source_url, link),
                    "description": desc,
                    "image": img,
                    "video": video,
                    "published": pub,
                })
            if len(items) >= limit:
                break

    if items:
        return items

    # Atom <entry>
    for el in root.iter():
        if _local(el.tag) == "entry":
            title = ""
            link = ""
            desc = ""
            img = ""
            for child in el:
                cname = _local(child.tag)
                if cname == "title" and child.text:
                    title = unescape(child.text).strip()
                elif cname == "link":
                    href = child.attrib.get("href", "").strip()
                    rel = child.attrib.get("rel", "alternate")
                    if href and rel in ("alternate", ""):
                        link = href
                elif cname in ("summary", "content") and child.text:
                    desc = _strip_tags(child.text)
                elif cname == "thumbnail":
                    img = img or child.attrib.get("url", "").strip()
            if title and link:
                items.append({
                    "title": title,
                    "url": urllib.parse.urljoin(source_url, link),
                    "description": desc,
                    "image": img,
                    "video": "",
                    "published": "",
                })
            if len(items) >= limit:
                break

    return items


def discover_source_items(source_url: str, limit: int = 10) -> list[dict]:
    """
    Accepts either an RSS/Atom feed URL OR a standard news website homepage/section URL.
    Automatically discovers RSS feeds or extracts recent article links from permitted websites.
    """
    raw, ctype = _http_get(source_url)
    head_snip = raw[:400].lstrip()

    # Direct XML/RSS/Atom feed
    if "xml" in ctype.lower() or head_snip.startswith((b"<?xml", b"<rss", b"<feed")):
        try:
            items = _parse_rss_or_atom(raw, source_url, limit=limit)
            if items:
                return items
        except Exception:
            pass

    html = raw.decode("utf-8", errors="ignore")

    # Try auto-discovering an RSS/Atom feed advertised in HTML <head>
    rss_match = re.search(
        r'<link[^>]+type=["\']application/(?:rss|atom)\+xml["\'][^>]+href=["\']([^"\']+)["\']',
        html,
        flags=re.I,
    ) or re.search(
        r'<link[^>]+href=["\']([^"\']+)["\'][^>]+type=["\']application/(?:rss|atom)\+xml["\']',
        html,
        flags=re.I,
    )
    if rss_match:
        feed_url = urllib.parse.urljoin(source_url, unescape(rss_match.group(1)))
        try:
            fraw, _ = _http_get(feed_url)
            items = _parse_rss_or_atom(fraw, feed_url, limit=limit)
            if items:
                return items
        except Exception:
            pass

    # Fallback: extract article-like links directly from the permitted webpage
    base_host = urllib.parse.urlparse(source_url).netloc.lower()
    seen = set()
    items = []
    for m in re.finditer(r'<a[^>]+href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', html, flags=re.I | re.S):
        href = urllib.parse.urljoin(source_url, unescape(m.group(1).strip()))
        text = _strip_tags(m.group(2))
        parsed = urllib.parse.urlparse(href)
        if parsed.netloc.lower() != base_host:
            continue
        if len(text) < 28 or len(text) > 200 or href in seen:
            continue
        if any(skip in parsed.path.lower() for skip in ("/login", "/signup", "/register", "/privacy", "/terms", "/contact", "/about", "/tag/", "/author/")):
            continue
        if parsed.path.count("/") < 2 and len(parsed.path) < 16:
            continue
        seen.add(href)
        items.append({"title": text, "url": href, "description": "", "image": "", "video": "", "published": ""})
        if len(items) >= limit:
            break

    return items


def extract_story_details(article_url: str, fallback_title: str = "", fallback_desc: str = "", fallback_img: str = "", fallback_video: str = "") -> dict:
    """
    Fetch a permitted source article page and extract:
    - clean full text paragraphs
    - highest-resolution hero image (og:image / twitter:image / img)
    - video URL if embedded (YouTube / Vimeo / og:video / <video><source>)
    """
    image_url = fallback_img or ""
    video_url = fallback_video or ""
    title = fallback_title
    paragraphs: list[str] = []

    try:
        raw, _ = _http_get(article_url, timeout=14)
        html = raw.decode("utf-8", errors="ignore")

        def _meta(prop: str) -> str:
            pat1 = rf'<meta[^>]+(?:property|name)=["\']{re.escape(prop)}["\'][^>]+content=["\']([^"\']+)["\']'
            pat2 = rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']{re.escape(prop)}["\']'
            m = re.search(pat1, html, flags=re.I) or re.search(pat2, html, flags=re.I)
            return unescape(m.group(1)).strip() if m else ""

        og_title = _meta("og:title")
        if og_title and not title:
            title = og_title

        og_img = _meta("og:image") or _meta("twitter:image")
        if og_img:
            image_url = urllib.parse.urljoin(article_url, og_img)

        # Extract embedded video (YouTube, Vimeo, og:video, or HTML5 <video>)
        if not video_url:
            og_vid = _meta("og:video:secure_url") or _meta("og:video")
            if og_vid and any(k in og_vid.lower() for k in ("youtube", "youtu.be", "vimeo", ".mp4")):
                video_url = og_vid
        if not video_url:
            yt = re.search(r'https?://(?:www\.)?(?:youtube\.com/(?:embed|watch\?v=)|youtu\.be/)[A-Za-z0-9_\-?=]+', html)
            if yt:
                video_url = yt.group(0)
        if not video_url:
            mp4 = re.search(r'<video[^>]*>.*?<source[^>]+src=["\'](https?://[^"\']+\.mp4[^"\']*)["\']', html, flags=re.I | re.S)
            if mp4:
                video_url = unescape(mp4.group(1))

        # Prefer <article> or <main> body for clean prose extraction
        scope = html
        art_m = re.search(r"<article\b[^>]*>(.*?)</article>", html, flags=re.I | re.S)
        if art_m:
            scope = art_m.group(1)
        else:
            main_m = re.search(r"<main\b[^>]*>(.*?)</main>", html, flags=re.I | re.S)
            if main_m:
                scope = main_m.group(1)

        # Fallback image from inside article body
        if not image_url:
            img_m = re.search(r'<img[^>]+src=["\'](https?://[^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', scope, flags=re.I)
            if img_m:
                image_url = unescape(img_m.group(1))

        for pm in re.finditer(r"<p\b[^>]*>(.*?)</p>", scope, flags=re.I | re.S):
            txt = _strip_tags(pm.group(1))
            if len(txt) < 40:
                continue
            low = txt.lower()
            if any(noise in low for noise in ("cookie", "subscribe", "sign in to", "all rights reserved", "follow us on", "read more:")):
                continue
            paragraphs.append(txt)
            if len(paragraphs) >= 14:
                break
    except Exception:
        pass

    if not paragraphs and fallback_desc:
        paragraphs = [fallback_desc]

    # Upgrade BBC thumbnail URLs to crisp 976px width when applicable
    if image_url and "ichef.bbci.co.uk" in image_url:
        image_url = re.sub(r"/news/\d+/", "/news/976/", image_url)

    return {
        "title": title,
        "url": article_url,
        "text": "\n\n".join(paragraphs)[:6500],
        "image_url": image_url,
        "video_url": video_url,
    }


def _mirror_image_to_r2(image_url: str, title_hint: str = "ai-news") -> str:
    """Download a permitted source image and optimize/upload to Cloudflare R2."""
    if not image_url:
        return ""
    try:
        from app.utils.r2_helper import is_r2_configured, upload_to_r2
        from werkzeug.datastructures import FileStorage

        if not is_r2_configured():
            return image_url

        raw, ctype = _http_get(image_url, timeout=12, max_bytes=6_000_000)
        if not raw or len(raw) < 1000:
            return image_url

        ext = "jpg"
        if "png" in ctype.lower():
            ext = "png"
        elif "webp" in ctype.lower():
            ext = "webp"

        fname = f"{slugify(title_hint, max_length=48) or 'news'}.{ext}"
        fs = FileStorage(stream=io.BytesIO(raw), filename=fname, content_type=ctype or "image/jpeg")
        res = upload_to_r2(fs, folder="ai-news", max_width=1400)
        return res.get("url") or image_url
    except Exception:
        return image_url


def _call_nvidia_rewrite(story: dict, source_name: str, categories_list: list[str], api_key: str, model_id: str, tone: str) -> tuple[dict, str]:
    """
    Call NVIDIA NIM Chat Completions to write an original, BBC-style structured article.
    Falls back automatically across NVIDIA_RECOMMENDED_MODELS if primary model errors.
    """
    models_to_try = [model_id] + [m for m in NVIDIA_RECOMMENDED_MODELS if m != model_id][:2]

    system_prompt = (
        "You are a senior broadcast news editor at PSG Global Media. "
        f"Editorial style: {tone} "
        "Rewrite the provided permitted partner report into a fresh, accurate, crisp, original news article "
        "with zero plagiarism, strong journalistic lead, clear subheadings, and factual attribution. "
        "Return ONLY valid JSON (no markdown fences) with exact keys:\n"
        "{\n"
        '  "title": "Sharp BBC-style headline (60-95 chars, sentence case, NO ALL CAPS)",\n'
        '  "subtitle": "1-2 sentence standfirst summarizing the core development",\n'
        f'  "category_slug": "One of: {", ".join(categories_list)}",\n'
        '  "summary": "Crisp 1-2 sentence At-a-Glance summary",\n'
        '  "bullets": ["Key takeaway 1", "Key takeaway 2", "Key takeaway 3"],\n'
        '  "tags": ["Tag1", "Tag2", "Tag3", "Tag4"],\n'
        '  "blocks": [\n'
        '    {"type": "paragraph", "content": "Strong opening lead paragraph..."},\n'
        '    {"type": "paragraph", "content": "Second paragraph with key context..."},\n'
        '    {"type": "heading", "content": "Clear Subheading"},\n'
        '    {"type": "paragraph", "content": "Detailed reporting paragraphs..."},\n'
        '    {"type": "quote", "text": "Notable direct quote if present in source", "attribution": "Speaker / Source"}\n'
        "  ]\n"
        "}\n"
        "Include 5 to 8 rich paragraphs, at least 1 subheading, and attribute the partner source naturally. "
        "Do NOT invent facts not supported by the source text."
    )

    user_prompt = (
        f"Permitted Partner Source: {source_name}\n"
        f"Original URL: {story['url']}\n"
        f"Original Headline: {story['title']}\n\n"
        f"Source Report Text:\n{story['text']}"
    )

    last_err = None
    for cand in models_to_try:
        try:
            payload = json.dumps({
                "model": cand,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.35,
                "max_tokens": 1600,
                **_model_extra_kwargs(cand),
            }).encode("utf-8")

            req = urllib.request.Request(
                f"{NVIDIA_BASE_URL}/chat/completions",
                data=payload,
                method="POST",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            content = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
            # Strip accidental markdown code fences
            content = re.sub(r"^```(?:json)?\s*", "", content)
            content = re.sub(r"\s*```$", "", content)
            start = content.find("{")
            end = content.rfind("}")
            if start != -1 and end != -1:
                content = content[start:end + 1]
            parsed = json.loads(content)
            if parsed.get("title") and parsed.get("blocks"):
                return parsed, cand
        except Exception as e:
            last_err = e
            continue

    raise RuntimeError(f"NVIDIA NIM generation failed: {last_err}")


def run_ai_news_cycle(source_id: int | None = None, max_articles: int | None = None, author_user=None, force: bool = True) -> dict:
    """
    Execute one AI Newsroom fetch-and-write cycle.
    - If force=False (cron trigger), obeys ai_enabled and ai_interval_minutes.
    - Fetches from permitted sources (BBC by default + custom admin sources).
    - Generates structured articles with text, mirrored R2 image, and embedded video.
    """
    from app.extensions import db
    from app.models.article import Article
    from app.models.category import Category
    from app.models.user import User
    from app.models.setting import SiteSetting
    from app.models.ai_news import AISource, AIRunLog

    AISource.ensure_defaults()
    settings = SiteSetting.get_all()
    now = datetime.now(timezone.utc)

    if not force:
        if settings.get("ai_enabled", "0") != "1":
            return {"ok": True, "skipped": True, "reason": "Automated AI News Desk is currently paused."}
        interval_min = max(5, int(settings.get("ai_interval_minutes") or 60))
        last_str = (settings.get("ai_last_auto_run_at") or "").strip()
        if last_str:
            try:
                last_dt = datetime.fromisoformat(last_str)
                if last_dt.tzinfo is None:
                    last_dt = last_dt.replace(tzinfo=timezone.utc)
                elapsed_min = (now - last_dt).total_seconds() / 60.0
                if elapsed_min < interval_min:
                    return {
                        "ok": True,
                        "skipped": True,
                        "reason": f"Next scheduled run in {int(interval_min - elapsed_min)} min.",
                    }
            except Exception:
                pass

    api_key = get_nvidia_api_key(settings)
    if not api_key:
        return {"ok": False, "error": "NVIDIA API key is not configured yet. Add it in Vercel or AI News Desk Settings."}

    model_id = (settings.get("ai_nvidia_model") or NVIDIA_RECOMMENDED_MODELS[0]).strip()
    tone = settings.get("ai_tone") or "Authoritative BBC broadcast journalism."
    auto_publish = settings.get("ai_auto_publish", "1") == "1"
    mirror_r2 = settings.get("ai_mirror_images_r2", "1") == "1"
    include_video = settings.get("ai_include_video", "1") == "1"
    target_count = max(1, min(int(max_articles or settings.get("ai_articles_per_run") or 2), 5))

    if author_user is None:
        author_user = User.query.filter_by(role="admin", is_active=True).order_by(User.id.asc()).first()
    if author_user is None:
        return {"ok": False, "error": "No active admin author found to assign generated stories."}

    if source_id:
        sources = AISource.query.filter_by(id=source_id).all()
    else:
        sources = AISource.query.filter_by(is_active=True).order_by(AISource.last_fetched_at.asc().nullsfirst(), AISource.id.asc()).all()

    if not sources:
        return {"ok": False, "error": "No active permitted news sources enabled."}

    cats = Category.query.filter_by(is_active=True).all()
    cat_map = {c.slug.lower(): c for c in cats}
    cat_slugs = list(cat_map.keys()) or ["news"]

    # Collect existing processed URLs to guarantee zero duplicate rewrites
    seen_urls = {r[0] for r in db.session.query(AIRunLog.source_url).all() if r[0]}
    recent_titles = {
        (r[0] or "").lower().strip()
        for r in db.session.query(Article.title).order_by(Article.id.desc()).limit(200).all()
    }

    created_articles = []
    errors = []

    for src in sources:
        if len(created_articles) >= target_count:
            break
        try:
            feed_items = discover_source_items(src.url, limit=10)
            src.last_fetched_at = datetime.now(timezone.utc)
            db.session.commit()
        except Exception as e:
            err_msg = f"Failed to fetch {src.name}: {str(e)[:180]}"
            errors.append(err_msg)
            db.session.add(AIRunLog(source_name=src.name, source_url=src.url, status="error", message=err_msg))
            db.session.commit()
            continue

        for item in feed_items:
            if len(created_articles) >= target_count:
                break
            item_url = item["url"]
            if item_url in seen_urls:
                continue
            if item["title"].lower().strip() in recent_titles:
                continue

            try:
                details = extract_story_details(
                    item_url,
                    fallback_title=item["title"],
                    fallback_desc=item.get("description", ""),
                    fallback_img=item.get("image", ""),
                    fallback_video=item.get("video", ""),
                )
                if len(details["text"]) < 80:
                    continue

                ai_doc, used_model = _call_nvidia_rewrite(
                    details, src.name, cat_slugs, api_key, model_id, tone
                )

                # Build clean content blocks + optional extracted video block
                raw_blocks = ai_doc.get("blocks") or []
                clean_blocks = []
                for b in raw_blocks:
                    if not isinstance(b, dict):
                        continue
                    btype = b.get("type", "paragraph")
                    if btype in ("paragraph", "heading", "pullquote") and b.get("content"):
                        clean_blocks.append({"type": btype, "content": str(b["content"]).strip()})
                    elif btype == "quote" and b.get("text"):
                        clean_blocks.append({
                            "type": "quote",
                            "text": str(b["text"]).strip(),
                            "attribution": str(b.get("attribution", "")).strip(),
                        })

                media_tags = []
                hero_img = details.get("image_url") or ""
                if hero_img and mirror_r2:
                    hero_img = _mirror_image_to_r2(hero_img, ai_doc["title"])
                if hero_img:
                    media_tags.append("image")

                video_url = details.get("video_url") or ""
                if include_video and video_url:
                    clean_blocks.insert(
                        min(2, len(clean_blocks)),
                        {
                            "type": "video",
                            "url": video_url,
                            "caption": f"Video report via {src.name}",
                        },
                    )
                    media_tags.append("video")

                # Attribution line at end of story
                clean_blocks.append({
                    "type": "paragraph",
                    "content": f"<em>Source reporting licensed and adapted from {src.name}.</em>",
                })

                # Category resolution
                chosen_slug = (ai_doc.get("category_slug") or src.category_slug or "news").lower().strip()
                cat_obj = cat_map.get(chosen_slug) or cat_map.get((src.category_slug or "").lower()) or (cats[0] if cats else None)

                base_slug = slugify(ai_doc["title"], max_length=120) or f"news-{int(time.time())}"
                final_slug = base_slug
                suffix = 2
                while Article.query.filter_by(slug=final_slug).first():
                    final_slug = f"{base_slug}-{suffix}"
                    suffix += 1

                now_pub = datetime.now(timezone.utc)
                article = Article(
                    title=str(ai_doc["title"]).strip()[:250],
                    slug=final_slug,
                    subtitle=str(ai_doc.get("subtitle") or "").strip()[:300],
                    content_blocks=clean_blocks,
                    content_type="news",
                    featured_image=hero_img or None,
                    featured_image_alt=str(ai_doc["title"]).strip()[:220],
                    featured_image_caption=f"Photo via {src.name}" if hero_img else None,
                    featured_image_credit=src.name if hero_img else None,
                    ai_summary=str(ai_doc.get("summary") or "").strip()[:450],
                    ai_bullets=[str(x).strip() for x in (ai_doc.get("bullets") or []) if str(x).strip()][:4],
                    ai_tags=[str(x).strip() for x in (ai_doc.get("tags") or []) if str(x).strip()][:6],
                    status="published" if auto_publish else "draft",
                    is_featured=False,
                    is_editors_pick=False,
                    is_breaking=False,
                    published_at=now_pub if auto_publish else None,
                    author_id=author_user.id,
                    category_id=cat_obj.id if cat_obj else None,
                )
                db.session.add(article)
                db.session.flush()

                src.articles_generated = (src.articles_generated or 0) + 1
                media_label = " + ".join(media_tags) if media_tags else "text"

                db.session.add(AIRunLog(
                    source_name=src.name,
                    source_url=item_url,
                    article_id=article.id,
                    article_title=article.title,
                    status="published" if auto_publish else "draft",
                    model_used=used_model,
                    media_found=media_label,
                    message=f"Generated {len(clean_blocks)} blocks ({media_label})",
                ))
                db.session.commit()

                seen_urls.add(item_url)
                recent_titles.add(article.title.lower())
                created_articles.append({
                    "id": article.id,
                    "title": article.title,
                    "slug": article.slug,
                    "status": article.status,
                    "media": media_label,
                    "model": used_model,
                    "source": src.name,
                })
            except Exception as e:
                db.session.rollback()
                err_msg = f"{src.name} ({item_url[:60]}): {str(e)[:200]}"
                errors.append(err_msg)
                db.session.add(AIRunLog(
                    source_name=src.name,
                    source_url=item_url,
                    status="error",
                    model_used=model_id,
                    message=err_msg,
                ))
                db.session.commit()

    SiteSetting.set_many({"ai_last_auto_run_at": datetime.now(timezone.utc).isoformat()})

    return {
        "ok": len(created_articles) > 0 or not errors,
        "created_count": len(created_articles),
        "articles": created_articles,
        "errors": errors,
    }
