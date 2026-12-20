"""
PSG Global Media — Image Logo Removal, Redaction & Cover Engine (Pure Pillow)
=============================================================================
Fast (<50ms), zero-extra-dependency editorial image redaction for Vercel serverless:
  1. `redact_image_regions(image_bytes, regions)` — supports 4 editorial modes:
       - `inpaint`   : Smart Remove (directional boundary-interpolated edge blend)
       - `blur`      : Broadcast Gaussian blur redaction
       - `cover`     : Crisp matte cover (`#0D0E10` or `auto` background-matched tone)
       - `psg_badge` : Official `[P][S][G] NEWS` monochrome broadcast plate cover
  2. `detect_corner_logos(img)` & `auto_clean_corner_logos(image_bytes)` —
       conservative corner broadcast-bug/watermark detector & cleaner for AI photos.
  3. `fetch_safe_image_bytes(image_url)` — SSRF-hardened loader for local/R2/HTTP images.
"""
from __future__ import annotations

import io
import ipaddress
import math
import os
import re
import socket
import urllib.parse
import urllib.request
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageStat

MAX_REDACT_REGIONS = 12
MAX_FETCH_BYTES = 10 * 1024 * 1024  # 10 MB
_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_ALLOWED_MODES = frozenset({"inpaint", "blur", "cover", "psg_badge"})


# ---------------------------------------------------------------------------
# SSRF-SAFE IMAGE LOADER
# ---------------------------------------------------------------------------

def _is_public_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _validate_public_http_url(url: str) -> tuple[str, str]:
    """Validate an HTTP(S) URL against SSRF (blocks localhost, metadata, private IPs)."""
    parsed = urllib.parse.urlsplit((url or "").strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http:// and https:// image URLs are allowed.")
    if parsed.username or parsed.password:
        raise ValueError("Image URLs with embedded credentials are not allowed.")
    hostname = (parsed.hostname or "").strip().lower()
    if not hostname or hostname in ("localhost", "localhost.localdomain") or hostname.endswith(".local"):
        raise ValueError("Private or local hostnames are blocked.")

    # Direct IP literal check
    try:
        if not _is_public_ip(hostname):
            raise ValueError("Private, loopback, or metadata IP addresses are blocked.")
        return url, hostname
    except ValueError as exc:
        if "blocked" in str(exc):
            raise

    # DNS resolution check (all A/AAAA records must be public)
    try:
        infos = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"Could not resolve image host: {hostname}") from exc

    if not infos:
        raise ValueError(f"Image host returned no addresses: {hostname}")
    for info in infos:
        sockaddr = info[4]
        ip_addr = sockaddr[0]
        if not _is_public_ip(ip_addr):
            raise ValueError("Image host resolved to a restricted network address.")
    return url, hostname


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_safe_image_bytes(
    image_url: str,
    upload_folder: str | None = None,
    static_folder: str | None = None,
    timeout: int = 12,
) -> tuple[bytes, str]:
    """
    Safely load image bytes from local `/uploads/...`, `/static/...`, or a public HTTP(S) URL.
    Blocks path traversal and SSRF into private/loopback/cloud-metadata networks.
    Returns `(image_bytes, mime_type)`.
    """
    raw_url = (image_url or "").strip()
    if not raw_url:
        raise ValueError("Image URL is required.")

    # 1. Local /uploads/ asset (fallback storage & unit tests)
    if raw_url.startswith("/uploads/"):
        if not upload_folder:
            raise ValueError("Local upload folder is not configured.")
        rel = urllib.parse.unquote(raw_url[len("/uploads/"):]).lstrip("/")
        base_dir = os.path.realpath(upload_folder)
        target = os.path.realpath(os.path.join(base_dir, rel))
        if not (target == base_dir or target.startswith(base_dir + os.sep)) or not os.path.isfile(target):
            raise ValueError("Requested local upload file was not found.")
        with open(target, "rb") as fh:
            data = fh.read(MAX_FETCH_BYTES + 1)
        if len(data) > MAX_FETCH_BYTES:
            raise ValueError("Image exceeds 10 MB limit.")
        return data, _detect_mime_from_bytes(data)

    # 2. Local /static/ asset
    if raw_url.startswith("/static/"):
        if not static_folder:
            raise ValueError("Static folder is not configured.")
        rel = urllib.parse.unquote(raw_url[len("/static/"):]).lstrip("/")
        base_dir = os.path.realpath(static_folder)
        target = os.path.realpath(os.path.join(base_dir, rel))
        if not (target == base_dir or target.startswith(base_dir + os.sep)) or not os.path.isfile(target):
            raise ValueError("Requested static image was not found.")
        with open(target, "rb") as fh:
            data = fh.read(MAX_FETCH_BYTES + 1)
        if len(data) > MAX_FETCH_BYTES:
            raise ValueError("Image exceeds 10 MB limit.")
        return data, _detect_mime_from_bytes(data)

    # 3. Public HTTP(S) asset (Cloudflare R2 or partner news image) with manual redirect SSRF checks
    current_url = raw_url
    opener = urllib.request.build_opener(_NoRedirectHandler())
    for _ in range(4):
        _validate_public_http_url(current_url)
        sp = urllib.parse.urlsplit(current_url)
        referer = f"{sp.scheme}://{sp.netloc}/"
        req = urllib.request.Request(
            current_url,
            headers={
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
                "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                "Referer": referer,
            },
        )
        try:
            with opener.open(req, timeout=timeout) as resp:
                data = resp.read(MAX_FETCH_BYTES + 1)
                if len(data) > MAX_FETCH_BYTES:
                    raise ValueError("Remote image exceeds 10 MB limit.")
                return data, _detect_mime_from_bytes(data, resp.headers.get("Content-Type"))
        except urllib.error.HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308):
                loc = exc.headers.get("Location")
                if not loc:
                    raise ValueError("Redirect missing Location header.") from exc
                current_url = urllib.parse.urljoin(current_url, loc)
                continue
            raise ValueError(f"Could not download image (HTTP {exc.code}).") from exc
        except Exception as exc:
            raise ValueError(f"Could not download image: {exc}") from exc

    raise ValueError("Too many redirects while downloading image.")


def _detect_mime_from_bytes(data: bytes, fallback_header: str | None = None) -> str:
    try:
        with Image.open(io.BytesIO(data)) as im:
            fmt = (im.format or "").upper()
            if fmt == "JPEG":
                return "image/jpeg"
            if fmt == "PNG":
                return "image/png"
            if fmt == "WEBP":
                return "image/webp"
            if fmt == "GIF":
                return "image/gif"
    except Exception:
        pass
    if fallback_header and fallback_header.lower().startswith("image/"):
        return fallback_header.split(";")[0].strip().lower()
    raise ValueError("Downloaded data is not a valid image.")


# ---------------------------------------------------------------------------
# CORE REDACTION / REMOVAL / COVER OPERATIONS (PURE PILLOW)
# ---------------------------------------------------------------------------

def _parse_hex_rgb(color: str | None) -> tuple[int, int, int] | None:
    c = (color or "").strip()
    if not c or c.lower() == "auto" or not _HEX_COLOR_RE.match(c):
        return None
    h = c[1:]
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _make_gradient_l(w: int, h: int, vertical: bool) -> Image.Image:
    """Fast 1D->2D linear gradient mask (0..255) using Pillow resize."""
    if vertical:
        col = Image.new("L", (1, max(1, h)))
        if h <= 1:
            col.putpixel((0, 0), 128)
        else:
            col.putdata([int(round(255 * i / (h - 1))) for i in range(h)])
        return col.resize((max(1, w), max(1, h)), Image.Resampling.NEAREST)
    row = Image.new("L", (max(1, w), 1))
    if w <= 1:
        row.putpixel((0, 0), 128)
    else:
        row.putdata([int(round(255 * i / (w - 1))) for i in range(w)])
    return row.resize((max(1, w), max(1, h)), Image.Resampling.NEAREST)


def _make_vh_blend_mask(w: int, h: int, has_top: bool, has_bot: bool, has_left: bool, has_right: bool) -> Image.Image:
    """
    Build a smooth proximity weight map (0..255):
      0   -> favor vertical boundary fill (top/bottom)
      255 -> favor horizontal boundary fill (left/right)
    Computed on a fast 32x32 grid and upscaled bicubically for seamless corner/interior transitions.
    """
    gw, gh = 32, 32
    vals: list[int] = []
    for gy in range(gh):
        ny = (gy + 0.5) / gh
        dv_candidates = []
        if has_top:
            dv_candidates.append(ny)
        if has_bot:
            dv_candidates.append(1.0 - ny)
        dv = min(dv_candidates) if dv_candidates else 1.0

        for gx in range(gw):
            nx = (gx + 0.5) / gw
            dh_candidates = []
            if has_left:
                dh_candidates.append(nx)
            if has_right:
                dh_candidates.append(1.0 - nx)
            dh = min(dh_candidates) if dh_candidates else 1.0

            # Closer to left/right edge => larger horizontal weight
            inv_v = 1.0 / (dv + 0.04)
            inv_h = 1.0 / (dh + 0.04)
            weight_h = inv_h / (inv_v + inv_h)
            vals.append(max(0, min(255, int(round(weight_h * 255)))))

    grid = Image.new("L", (gw, gh))
    grid.putdata(vals)
    return grid.resize((max(1, w), max(1, h)), Image.Resampling.BICUBIC)


def _make_feathered_mask(
    full_w: int,
    full_h: int,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    feather: int,
) -> tuple[Image.Image, tuple[int, int, int, int]]:
    """
    Build a feathered local alpha mask around `(x0, y0, x1, y1)`.
    The core box `(x0..x1, y0..y1)` stays 100% opaque (255) so zero logo pixels bleed through,
    while edges that sit inside the photograph softly feather outward by `feather` pixels.
    Edges touching the photograph border stay sharp & solid right to the edge.
    Returns `(mask_L, expanded_bbox)`.
    """
    f = max(0, feather)
    pad_l = f if x0 > 1 else 0
    pad_r = f if x1 < full_w - 1 else 0
    pad_t = f if y0 > 1 else 0
    pad_b = f if y1 < full_h - 1 else 0

    ex0 = max(0, x0 - pad_l)
    ey0 = max(0, y0 - pad_t)
    ex1 = min(full_w, x1 + pad_r)
    ey1 = min(full_h, y1 + pad_b)
    ew = max(1, ex1 - ex0)
    eh = max(1, ey1 - ey0)

    if f <= 1 or (pad_l == 0 and pad_r == 0 and pad_t == 0 and pad_b == 0):
        return Image.new("L", (ew, eh), 255), (ex0, ey0, ex1, ey1)

    # Start with a slightly padded white rectangle inside a larger scratch canvas so edges touching
    # image borders stay full 255 after Gaussian blur.
    margin = f * 2 + 2
    scratch = Image.new("L", (ew + margin * 2, eh + margin * 2), 0)
    draw = ImageDraw.Draw(scratch)
    rx0 = margin + (0 if pad_l == 0 else max(1, pad_l // 2))
    ry0 = margin + (0 if pad_t == 0 else max(1, pad_t // 2))
    rx1 = margin + ew - (0 if pad_r == 0 else max(1, pad_r // 2))
    ry1 = margin + eh - (0 if pad_b == 0 else max(1, pad_b // 2))

    # Extend past scratch edge for borders touching photo edge so blur stays 255 there
    if pad_l == 0:
        rx0 = 0
    if pad_t == 0:
        ry0 = 0
    if pad_r == 0:
        rx1 = scratch.width
    if pad_b == 0:
        ry1 = scratch.height

    draw.rectangle([rx0, ry0, rx1, ry1], fill=255)
    blurred = scratch.filter(ImageFilter.GaussianBlur(radius=max(1.0, f * 0.52)))
    mask = blurred.crop((margin, margin, margin + ew, margin + eh))

    # Guarantee the exact inner logo box is 100% opaque so zero watermark ghosts remain
    inner_draw = ImageDraw.Draw(mask)
    inner_draw.rectangle([x0 - ex0, y0 - ey0, x1 - ex0 - 1, y1 - ey0 - 1], fill=255)
    return mask, (ex0, ey0, ex1, ey1)


def _sample_surrounding_mean_rgb(img_rgb: Image.Image, x0: int, y0: int, x1: int, y1: int) -> tuple[int, int, int]:
    """Compute dominant average RGB color from immediate surrounding strips."""
    W, H = img_rgb.size
    rw, rh = max(1, x1 - x0), max(1, y1 - y0)
    strip = max(4, min(16, int(min(rw, rh) * 0.25)))
    samples: list[tuple[float, float, float, int]] = []

    boxes = []
    if y0 > 2:
        boxes.append((x0, max(0, y0 - strip), x1, y0))
    if y1 < H - 2:
        boxes.append((x0, y1, x1, min(H, y1 + strip)))
    if x0 > 2:
        boxes.append((max(0, x0 - strip), y0, x0, y1))
    if x1 < W - 2:
        boxes.append((x1, y0, min(W, x1 + strip), y1))

    for bx0, by0, bx1, by1 in boxes:
        if bx1 > bx0 and by1 > by0:
            crop = img_rgb.crop((bx0, by0, bx1, by1))
            st = ImageStat.Stat(crop)
            count = crop.width * crop.height
            samples.append((st.mean[0], st.mean[1], st.mean[2], count))

    if not samples:
        st = ImageStat.Stat(img_rgb)
        return (int(st.mean[0]), int(st.mean[1]), int(st.mean[2]))

    total = sum(s[3] for s in samples)
    r = sum(s[0] * s[3] for s in samples) / total
    g = sum(s[1] * s[3] for s in samples) / total
    b = sum(s[2] * s[3] for s in samples) / total
    return (int(round(r)), int(round(g)), int(round(b)))


def _apply_inpaint_region(img_rgba: Image.Image, x0: int, y0: int, x1: int, y1: int) -> Image.Image:
    """
    Smart Remove (Directional Boundary-Interpolated Edge Blend):
    Samples surrounding top/bottom/left/right strips, builds a Coons-weighted seamless
    background fill matching lighting gradients on all adjacent edges, and feathers smoothly.
    """
    W, H = img_rgba.size
    rgb = img_rgba.convert("RGB")
    rw = max(1, x1 - x0)
    rh = max(1, y1 - y0)
    feather = max(3, min(10, min(rw, rh) // 8))
    mask, (ex0, ey0, ex1, ey1) = _make_feathered_mask(W, H, x0, y0, x1, y1, feather=feather)
    ew = max(1, ex1 - ex0)
    eh = max(1, ey1 - ey0)

    # Sample strips just OUTSIDE the expanded box (or fallback to original box boundary)
    strip = max(4, min(14, int(min(rw, rh) * 0.25)))
    sx0, sy0, sx1, sy1 = ex0, ey0, ex1, ey1

    top_strip = rgb.crop((sx0, max(0, sy0 - strip), sx1, sy0)) if sy0 > 2 else None
    bot_strip = rgb.crop((sx0, sy1, sx1, min(H, sy1 + strip))) if sy1 < H - 2 else None
    left_strip = rgb.crop((max(0, sx0 - strip), sy0, sx0, sy1)) if sx0 > 2 else None
    right_strip = rgb.crop((sx1, sy0, min(W, sx1 + strip), sy1)) if sx1 < W - 2 else None

    # Gently smooth boundary strips before stretching so dust/text edges never streak
    def _prep_strip(st_img: Image.Image | None, horizontal_axis: bool) -> Image.Image | None:
        if st_img is None or st_img.width <= 0 or st_img.height <= 0:
            return None
        # Collapse along the thin axis to 1px average, smooth along the long axis, then stretch!
        if horizontal_axis:
            # Top or bottom strip: collapse height -> 1px, then stretch to (ew, eh)
            line = st_img.resize((ew, 1), Image.Resampling.BILINEAR)
            stretched = line.resize((ew, eh), Image.Resampling.BILINEAR)
        else:
            # Left or right strip: collapse width -> 1px, then stretch to (ew, eh)
            line = st_img.resize((1, eh), Image.Resampling.BILINEAR)
            stretched = line.resize((ew, eh), Image.Resampling.BILINEAR)
        return stretched

    fill_top = _prep_strip(top_strip, horizontal_axis=True)
    fill_bot = _prep_strip(bot_strip, horizontal_axis=True)
    fill_left = _prep_strip(left_strip, horizontal_axis=False)
    fill_right = _prep_strip(right_strip, horizontal_axis=False)

    v_fill = None
    if fill_top is not None and fill_bot is not None:
        v_fill = Image.composite(fill_bot, fill_top, _make_gradient_l(ew, eh, vertical=True))
    elif fill_top is not None:
        v_fill = fill_top
    elif fill_bot is not None:
        v_fill = fill_bot

    h_fill = None
    if fill_left is not None and fill_right is not None:
        h_fill = Image.composite(fill_right, fill_left, _make_gradient_l(ew, eh, vertical=False))
    elif fill_left is not None:
        h_fill = fill_left
    elif fill_right is not None:
        h_fill = fill_right

    if v_fill is not None and h_fill is not None:
        blend_mask = _make_vh_blend_mask(
            ew, eh,
            has_top=fill_top is not None,
            has_bot=fill_bot is not None,
            has_left=fill_left is not None,
            has_right=fill_right is not None,
        )
        patch = Image.composite(h_fill, v_fill, blend_mask)
    elif v_fill is not None:
        patch = v_fill
    elif h_fill is not None:
        patch = h_fill
    else:
        mean_rgb = _sample_surrounding_mean_rgb(rgb, x0, y0, x1, y1)
        patch = Image.new("RGB", (ew, eh), mean_rgb)

    # Smooth any faint gradient inflection lines
    soft_r = max(1.5, min(8.0, min(rw, rh) * 0.08))
    patch = patch.filter(ImageFilter.GaussianBlur(radius=soft_r)).convert("RGBA")

    out = img_rgba.copy()
    base_crop = out.crop((ex0, ey0, ex1, ey1))
    composited = Image.composite(patch, base_crop, mask)
    out.paste(composited, (ex0, ey0))
    return out


def _apply_blur_region(img_rgba: Image.Image, x0: int, y0: int, x1: int, y1: int) -> Image.Image:
    """Broadcast Gaussian blur redaction with feathered edges."""
    W, H = img_rgba.size
    rw = max(1, x1 - x0)
    rh = max(1, y1 - y0)
    feather = max(3, min(10, min(rw, rh) // 10))
    mask, (ex0, ey0, ex1, ey1) = _make_feathered_mask(W, H, x0, y0, x1, y1, feather=feather)

    radius = max(12, min(42, int(min(rw, rh) * 0.32)))
    pad = min(radius * 2, 64)
    cx0 = max(0, ex0 - pad)
    cy0 = max(0, ey0 - pad)
    cx1 = min(W, ex1 + pad)
    cy1 = min(H, ey1 + pad)

    blurred_big = img_rgba.crop((cx0, cy0, cx1, cy1)).filter(ImageFilter.GaussianBlur(radius=radius))
    patch = blurred_big.crop((ex0 - cx0, ey0 - cy0, ex1 - cx0, ey1 - cy0))

    out = img_rgba.copy()
    base_crop = out.crop((ex0, ey0, ex1, ey1))
    composited = Image.composite(patch, base_crop, mask)
    out.paste(composited, (ex0, ey0))
    return out


def _apply_cover_region(
    img_rgba: Image.Image,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    color: str | None = None,
) -> Image.Image:
    """Clean matte cover (explicit hex such as #0D0E10, or 'auto' background-matched tone)."""
    W, H = img_rgba.size
    rw = max(1, x1 - x0)
    rh = max(1, y1 - y0)
    parsed_rgb = _parse_hex_rgb(color)
    if parsed_rgb is None:
        if (color or "").strip().lower() == "auto":
            parsed_rgb = _sample_surrounding_mean_rgb(img_rgba.convert("RGB"), x0, y0, x1, y1)
            feather = max(3, min(8, min(rw, rh) // 10))
        else:
            parsed_rgb = (13, 14, 16)  # Crisp BBC obsidian matte black
            feather = 1
    else:
        feather = 1

    mask, (ex0, ey0, ex1, ey1) = _make_feathered_mask(W, H, x0, y0, x1, y1, feather=feather)
    patch = Image.new("RGBA", (max(1, ex1 - ex0), max(1, ey1 - ey0)), (*parsed_rgb, 255))

    out = img_rgba.copy()
    base_crop = out.crop((ex0, ey0, ex1, ey1))
    composited = Image.composite(patch, base_crop, mask)
    out.paste(composited, (ex0, ey0))
    return out


def _apply_psg_badge_region(
    img_rgba: Image.Image,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    label: str = "NEWS",
) -> Image.Image:
    """
    Cover the exact selected region with an official BBC-monochrome `[P][S][G] NEWS` broadcast plate.
    Automatically scales tiles to fit crisply centered inside any box geometry.
    """
    from app.utils.og_image import _draw_psg_tiles

    rw = max(16, x1 - x0)
    rh = max(12, y1 - y0)
    clean_label = (label or "NEWS").strip().upper()[:10] or "NEWS"

    # Decide whether to include suffix text based on box aspect ratio
    use_suffix = clean_label if (rw / float(max(1, rh))) >= 2.0 and rw >= 90 else None

    plate = Image.new("RGBA", (rw, rh), (0, 0, 0, 255))
    draw = ImageDraw.Draw(plate)

    # Pick largest tile size that fits inside (rw, rh) with crisp padding
    best_tile = 10
    best_w = 0
    for candidate in range(min(rh - 4, 88), 9, -2):
        gap = max(2, candidate // 7)
        pad_x = max(4, candidate // 3)
        pad_y = max(3, candidate // 4)
        if candidate + pad_y * 2 > rh:
            continue
        # Measure width on tiny scratch draw
        probe = Image.new("RGBA", (max(rw * 2, 600), candidate + 16), (0, 0, 0, 0))
        used_w = _draw_psg_tiles(
            ImageDraw.Draw(probe), 0, 0, tile_size=candidate, gap=gap, suffix=use_suffix
        )
        if used_w + pad_x * 2 <= rw:
            best_tile = candidate
            best_w = used_w
            break

    gap = max(2, best_tile // 7)
    if best_w == 0:
        # Very small box: render compact [P][S][G] tiles without suffix
        use_suffix = None
        best_tile = max(8, min(rh - 4, (rw - 8) // 4))
        gap = max(1, best_tile // 8)
        best_w = best_tile * 3 + gap * 2

    start_x = max(2, int((rw - best_w) // 2))
    start_y = max(2, int((rh - best_tile) // 2))
    _draw_psg_tiles(draw, start_x, start_y, tile_size=best_tile, gap=gap, suffix=use_suffix)

    # Subtle 1px crisp architectural border so the plate looks broadcast-grade on dark backgrounds too
    draw.rectangle([0, 0, rw - 1, rh - 1], outline=(255, 255, 255, 42), width=1)

    out = img_rgba.copy()
    out.alpha_composite(plate, (x0, y0))
    return out


def redact_image_regions(
    image_bytes: bytes,
    regions: list[dict[str, Any]],
    output_format: str = "WEBP",
) -> bytes:
    """
    Apply one or more redaction/removal/cover regions to `image_bytes`.

    Each item in `regions` expects normalized coordinates (`0.0..1.0`):
      `{"x": 0.82, "y": 0.02, "w": 0.16, "h": 0.10, "mode": "inpaint"|"blur"|"cover"|"psg_badge"}`
    Optional keys:
      - `color`: hex color (e.g. `"#0D0E10"`) or `"auto"` for `cover` mode
      - `label`: suffix label (default `"NEWS"`) for `psg_badge` mode
    """
    if not image_bytes:
        raise ValueError("Empty image bytes.")
    if not isinstance(regions, list) or not regions:
        raise ValueError("At least one redaction region is required.")

    img = Image.open(io.BytesIO(image_bytes))
    img = ImageOps.exif_transpose(img).convert("RGBA")
    W, H = img.size
    if W < 16 or H < 16:
        raise ValueError("Image is too small to redact.")

    applied = 0
    for reg in regions[:MAX_REDACT_REGIONS]:
        if not isinstance(reg, dict):
            continue
        try:
            nx = float(reg.get("x", 0.0))
            ny = float(reg.get("y", 0.0))
            nw = float(reg.get("w", 0.0))
            nh = float(reg.get("h", 0.0))
        except (TypeError, ValueError):
            continue

        if nw < 0.005 or nh < 0.005:
            continue

        nx = max(0.0, min(0.995, nx))
        ny = max(0.0, min(0.995, ny))
        nw = max(0.005, min(1.0 - nx, nw))
        nh = max(0.005, min(1.0 - ny, nh))

        x0 = max(0, min(W - 2, int(round(nx * W))))
        y0 = max(0, min(H - 2, int(round(ny * H))))
        x1 = max(x0 + 2, min(W, int(round((nx + nw) * W))))
        y1 = max(y0 + 2, min(H, int(round((ny + nh) * H))))

        mode = str(reg.get("mode") or "inpaint").strip().lower()
        if mode not in _ALLOWED_MODES:
            mode = "inpaint"

        if mode == "inpaint":
            img = _apply_inpaint_region(img, x0, y0, x1, y1)
        elif mode == "blur":
            img = _apply_blur_region(img, x0, y0, x1, y1)
        elif mode == "cover":
            img = _apply_cover_region(img, x0, y0, x1, y1, color=reg.get("color"))
        elif mode == "psg_badge":
            img = _apply_psg_badge_region(img, x0, y0, x1, y1, label=str(reg.get("label") or "NEWS"))
        applied += 1

    if applied == 0:
        raise ValueError("No valid redaction regions were supplied.")

    buf = io.BytesIO()
    fmt = (output_format or "WEBP").upper()
    if fmt == "PNG":
        img.save(buf, format="PNG", optimize=True)
    elif fmt in ("JPG", "JPEG"):
        img.convert("RGB").save(buf, format="JPEG", quality=90, optimize=True)
    else:
        img.convert("RGB").save(buf, format="WEBP", quality=86, method=4)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# CONSERVATIVE AUTO-DETECTOR FOR RIVAL NEWS CORNER LOGOS / TV BUGS
# ---------------------------------------------------------------------------

def _skin_fraction(rgb_patch: Image.Image) -> float:
    """Fast heuristic check to avoid ever touching faces/hands near photo corners."""
    small = rgb_patch.resize((24, 16), Image.Resampling.BILINEAR)
    px = list(small.getdata())
    if not px:
        return 0.0
    skin = 0
    for r, g, b in px:
        if r > 95 and g > 40 and b > 20 and r > g and r > b and (r - g) > 15 and (max(r, g, b) - min(r, g, b)) > 15:
            skin += 1
    return skin / len(px)


def _extreme_bw_fraction(gray_patch: Image.Image) -> float:
    small = gray_patch.resize((32, 20), Image.Resampling.BILINEAR)
    px = list(small.getdata())
    if not px:
        return 0.0
    ext = sum(1 for v in px if v <= 22 or v >= 234)
    return ext / len(px)


def _high_sat_fraction(hsv_patch: Image.Image) -> float:
    small = hsv_patch.resize((32, 20), Image.Resampling.BILINEAR)
    px = list(small.getdata())
    if not px:
        return 0.0
    hi = sum(1 for _, s, v in px if s >= 155 and v >= 65)
    return hi / len(px)


def _tighten_corner_bbox(
    patch_rgb: Image.Image,
    surround_mean: tuple[float, float, float],
    corner_box: tuple[int, int, int, int],
    full_w: int,
    full_h: int,
) -> tuple[int, int, int, int]:
    """
    Tightly locate the actual logo/watermark pixels inside the corner patch so we only
    blend the compact bug footprint instead of over-erasing surrounding scene pixels.
    """
    pw, ph = patch_rgb.size
    gw, gh = 32, 20
    small = patch_rgb.resize((gw, gh), Image.Resampling.BILINEAR)
    edges = patch_rgb.convert("L").filter(ImageFilter.FIND_EDGES).resize((gw, gh), Image.Resampling.BILINEAR)
    sp = list(small.getdata())
    ep = list(edges.getdata())

    sr, sg, sb = surround_mean
    xs: list[int] = []
    ys: list[int] = []
    for gy in range(gh):
        for gx in range(gw):
            idx = gy * gw + gx
            r, g, b = sp[idx]
            dist = math.sqrt((r - sr) ** 2 + (g - sg) ** 2 + (b - sb) ** 2)
            if dist >= 48.0 or ep[idx] >= 34:
                xs.append(gx)
                ys.append(gy)

    bx0, by0, bx1, by1 = corner_box
    if len(xs) < 4:
        return corner_box

    min_gx, max_gx = min(xs), max(xs) + 1
    min_gy, max_gy = min(ys), max(ys) + 1
    pad = max(6, int(min(full_w, full_h) * 0.012))

    tx0 = max(bx0, bx0 + int(min_gx * pw / gw) - pad)
    ty0 = max(by0, by0 + int(min_gy * ph / gh) - pad)
    tx1 = min(bx1, bx0 + int(max_gx * pw / gw) + pad)
    ty1 = min(by1, by0 + int(max_gy * ph / gh) + pad)

    # Keep a reasonable minimum footprint so logo edges are fully covered
    if (tx1 - tx0) < int(pw * 0.28) or (ty1 - ty0) < int(ph * 0.28):
        return corner_box
    return (tx0, ty0, tx1, ty1)


def detect_corner_logos(img: Image.Image) -> list[dict[str, Any]]:
    """
    Conservative, pure-Pillow detector for rival news outlet corner logos/watermarks.
    Designed for high precision (avoids false positives on faces, crowds, or busy scenes).
    Returns normalized region dicts ready for `redact_image_regions`.
    """
    rgb = img.convert("RGB")
    W, H = rgb.size
    if W < 400 or H < 250:
        return []

    gray = rgb.convert("L")
    edge_map = gray.filter(ImageFilter.FIND_EDGES)
    hsv = rgb.convert("HSV")

    cw = max(64, int(W * 0.16))
    ch = max(36, int(H * 0.12))
    band_x = max(24, int(W * 0.07))
    band_y = max(18, int(H * 0.06))

    corners = [
        (
            "top_left",
            (0, 0, cw, ch),
            [(cw, 0, min(W, cw + band_x), ch), (0, ch, cw, min(H, ch + band_y))],
        ),
        (
            "top_right",
            (W - cw, 0, W, ch),
            [(max(0, W - cw - band_x), 0, W - cw, ch), (W - cw, ch, W, min(H, ch + band_y))],
        ),
        (
            "bottom_left",
            (0, H - ch, cw, H),
            [(cw, H - ch, min(W, cw + band_x), H), (0, max(0, H - ch - band_y), cw, H - ch)],
        ),
        (
            "bottom_right",
            (W - cw, H - ch, W, H),
            [(max(0, W - cw - band_x), H - ch, W - cw, H), (W - cw, max(0, H - ch - band_y), W, H - ch)],
        ),
    ]

    found: list[dict[str, Any]] = []
    for name, cbox, sboxes in corners:
        c_rgb = rgb.crop(cbox)
        if _skin_fraction(c_rgb) > 0.22:
            continue

        c_gray = gray.crop(cbox)
        c_edge = edge_map.crop(cbox)
        c_hsv = hsv.crop(cbox)

        e_corner = ImageStat.Stat(c_edge).mean[0]
        luma_std_corner = ImageStat.Stat(c_gray).stddev[0]
        sat_corner = ImageStat.Stat(c_hsv).mean[1]
        hi_sat_corner = _high_sat_fraction(c_hsv)
        bw_corner = _extreme_bw_fraction(c_gray)

        # Measure immediate surrounding background bands
        e_s_list = []
        luma_std_s_list = []
        sat_s_list = []
        hi_sat_s_list = []
        bw_s_list = []
        rgb_s_means = []
        for sb in sboxes:
            if sb[2] <= sb[0] or sb[3] <= sb[1]:
                continue
            e_s_list.append(ImageStat.Stat(edge_map.crop(sb)).mean[0])
            luma_std_s_list.append(ImageStat.Stat(gray.crop(sb)).stddev[0])
            sb_hsv = hsv.crop(sb)
            sat_s_list.append(ImageStat.Stat(sb_hsv).mean[1])
            hi_sat_s_list.append(_high_sat_fraction(sb_hsv))
            bw_s_list.append(_extreme_bw_fraction(gray.crop(sb)))
            rgb_s_means.append(ImageStat.Stat(rgb.crop(sb)).mean)

        if not e_s_list:
            continue

        e_surround = sum(e_s_list) / len(e_s_list)
        luma_std_surround = sum(luma_std_s_list) / len(luma_std_s_list)
        sat_surround = sum(sat_s_list) / len(sat_s_list)
        hi_sat_surround = sum(hi_sat_s_list) / len(hi_sat_s_list)
        bw_surround = sum(bw_s_list) / len(bw_s_list)
        mean_rgb_surround = (
            sum(m[0] for m in rgb_s_means) / len(rgb_s_means),
            sum(m[1] for m in rgb_s_means) / len(rgb_s_means),
            sum(m[2] for m in rgb_s_means) / len(rgb_s_means),
        )

        # Signal A: Crisp localized text/graphic bug over calm corner background
        sig_edge_spike = (
            e_surround < 14.0
            and e_corner >= max(9.5, e_surround * 2.5)
            and luma_std_corner >= max(22.0, luma_std_surround * 2.1)
        )
        # Signal B: Bright brand-colored broadcast box (CNN red, Channels yellow/blue, Vanguard red, etc.)
        sig_brand_box = (
            e_surround < 20.0
            and sat_corner >= sat_surround + 35.0
            and (hi_sat_corner - hi_sat_surround) >= 0.20
            and hi_sat_corner <= 0.90
            and e_corner >= max(8.0, e_surround * 2.2)
        )
        # Signal C: High-contrast monochrome corner badge (black/white tile box with lettering)
        sig_mono_badge = (
            e_surround < 16.0
            and bw_surround < 0.08
            and bw_corner >= 0.16
            and e_corner >= max(10.0, e_surround * 2.4)
            and luma_std_corner >= max(28.0, luma_std_surround * 1.9)
        )

        if sig_edge_spike or sig_brand_box or sig_mono_badge:
            tx0, ty0, tx1, ty1 = _tighten_corner_bbox(c_rgb, mean_rgb_surround, cbox, W, H)
            found.append({
                "corner": name,
                "x": round(tx0 / W, 4),
                "y": round(ty0 / H, 4),
                "w": round((tx1 - tx0) / W, 4),
                "h": round((ty1 - ty0) / H, 4),
                "mode": "inpaint",
            })

    # Safety guard: if 3+ corners triggered, it's likely a decorative border or collage — leave untouched
    if len(found) > 2:
        return []
    return found


def auto_clean_corner_logos(image_bytes: bytes) -> tuple[bytes, list[dict[str, Any]]]:
    """
    Inspect `image_bytes` for rival outlet corner watermarks/bugs and seamlessly
    remove them when confidently detected. Returns `(output_bytes, cleaned_regions)`.
    When no corner bug is detected, returns the original `image_bytes` untouched.
    """
    if not image_bytes:
        return image_bytes, []
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img = ImageOps.exif_transpose(img)
        if getattr(img, "is_animated", False):
            return image_bytes, []
        regions = detect_corner_logos(img)
        if not regions:
            return image_bytes, []
        cleaned = redact_image_regions(image_bytes, regions, output_format="WEBP")
        return cleaned, regions
    except Exception:
        return image_bytes, []
