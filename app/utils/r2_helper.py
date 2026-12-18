import io
import mimetypes
import os
import uuid
from datetime import datetime, timezone

import boto3
from botocore.config import Config as BotoConfig
from flask import current_app
from PIL import Image
from werkzeug.utils import secure_filename


def is_r2_configured(app=None):
    """Return True when Cloudflare R2 credentials and bucket are configured."""
    cfg = (app or current_app).config
    return bool(
        cfg.get('R2_ACCESS_KEY_ID')
        and cfg.get('R2_SECRET_ACCESS_KEY')
        and cfg.get('R2_BUCKET_NAME')
        and (cfg.get('R2_ENDPOINT_URL') or cfg.get('R2_ACCOUNT_ID'))
    )


def get_r2_endpoint_url(app=None):
    """Build the Cloudflare R2 S3-compatible endpoint URL."""
    cfg = (app or current_app).config
    explicit = (cfg.get('R2_ENDPOINT_URL') or '').strip()
    if explicit:
        return explicit.rstrip('/')
    account_id = (cfg.get('R2_ACCOUNT_ID') or '').strip()
    return f'https://{account_id}.r2.cloudflarestorage.com'


def get_r2_client(app=None):
    """Create a boto3 S3 client configured for Cloudflare R2."""
    cfg = (app or current_app).config
    return boto3.client(
        service_name='s3',
        endpoint_url=get_r2_endpoint_url(app),
        aws_access_key_id=cfg.get('R2_ACCESS_KEY_ID'),
        aws_secret_access_key=cfg.get('R2_SECRET_ACCESS_KEY'),
        region_name='auto',
        config=BotoConfig(signature_version='s3v4'),
    )


def _optimize_image(file_bytes, original_ext, max_width=1600):
    """Resize large images and optimize to WebP (or keep animated GIF)."""
    ext_lower = (original_ext or '').lower().lstrip('.')
    if ext_lower == 'gif':
        with Image.open(io.BytesIO(file_bytes)) as img:
            return file_bytes, 'image/gif', 'gif', img.width, img.height

    with Image.open(io.BytesIO(file_bytes)) as img:
        # Respect EXIF orientation when available
        try:
            from PIL import ImageOps
            img = ImageOps.exif_transpose(img)
        except Exception:
            pass

        if img.width > max_width:
            ratio = max_width / float(img.width)
            new_height = max(1, int(img.height * ratio))
            img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)

        width, height = img.size
        buf = io.BytesIO()

        # Convert to WebP for crisp quality and small bandwidth on R2
        save_img = img
        if save_img.mode not in ('RGB', 'RGBA'):
            save_img = save_img.convert('RGBA' if 'A' in save_img.mode else 'RGB')
        save_img.save(buf, format='WEBP', quality=84, method=4)
        return buf.getvalue(), 'image/webp', 'webp', width, height


def upload_to_r2(file_storage, folder='news', max_width=1600, watermark=None):
    """Upload a Werkzeug FileStorage object to Cloudflare R2.

    Automatically stamps the `[P][S][G] NEWS` broadcast cover onto news/article/media
    images (leaving avatars and ad banners untouched unless explicitly requested).
    Falls back cleanly to local /uploads/ storage when R2 is not configured.
    """
    raw_name = secure_filename(file_storage.filename or 'upload')
    _, raw_ext = os.path.splitext(raw_name)
    ext = raw_ext.lower().lstrip('.') or 'bin'

    file_storage.stream.seek(0)
    data = file_storage.read()

    width = None
    height = None
    content_type = file_storage.mimetype or mimetypes.guess_type(raw_name)[0] or 'application/octet-stream'

    if folder == 'avatars':
        if ext not in ('png', 'jpg', 'jpeg', 'webp') or len(data) > 5 * 1024 * 1024:
            raise ValueError('Invalid avatar file')
        with Image.open(io.BytesIO(data)) as img:
            if img.format not in ('JPEG', 'PNG', 'WEBP') or img.width * img.height > 24000000:
                raise ValueError('Invalid avatar image')
            img.verify()
    is_image = ext in {'png', 'jpg', 'jpeg', 'gif', 'webp'}
    if is_image:
        folder_root = (folder or '').strip('/').split('/')[0].lower()
        should_watermark = watermark if watermark is not None else (folder_root in {'news', 'articles', 'ai-news', 'media'})
        if should_watermark and ext != 'gif':
            try:
                from app.utils.og_image import apply_psg_cover_watermark
                data = apply_psg_cover_watermark(data, label='NEWS')
                ext = 'jpg'
                content_type = 'image/jpeg'
            except Exception:
                pass
        try:
            data, content_type, ext, width, height = _optimize_image(data, ext, max_width=max_width)
        except Exception:
            # Keep original payload if Pillow cannot decode the file
            pass

    now = datetime.now(timezone.utc)
    unique_name = f'{uuid.uuid4().hex}.{ext}'
    object_key = f"{folder.strip('/')}/{now.strftime('%Y/%m')}/{unique_name}"

    if is_r2_configured():
        cfg = current_app.config
        client = get_r2_client()
        client.put_object(
            Bucket=cfg['R2_BUCKET_NAME'],
            Key=object_key,
            Body=data,
            ContentType=content_type,
            CacheControl='public, max-age=31536000, immutable',
        )

        public_base = (cfg.get('R2_PUBLIC_URL') or '').strip().rstrip('/')
        if not public_base:
            public_base = f"{get_r2_endpoint_url()}/{cfg['R2_BUCKET_NAME']}"
        url = f'{public_base}/{object_key}'

        return {
            'url': url,
            'key': object_key,
            'width': width,
            'height': height,
            'format': ext,
            'mime_type': content_type,
            'size': len(data),
            'storage': 'r2',
        }

    # Local fallback for offline development / CI tests
    upload_root = current_app.config['UPLOAD_FOLDER']
    local_dir = os.path.join(upload_root, folder.strip('/'))
    os.makedirs(local_dir, exist_ok=True)
    local_path = os.path.join(local_dir, unique_name)
    with open(local_path, 'wb') as f:
        f.write(data)

    rel_path = f"{folder.strip('/')}/{unique_name}"
    return {
        'url': f'/uploads/{rel_path}',
        'key': rel_path,
        'width': width,
        'height': height,
        'format': ext,
        'mime_type': content_type,
        'size': len(data),
        'storage': 'local',
    }


def delete_from_r2(object_key_or_url):
    """Delete an object from Cloudflare R2 by object key or full public URL."""
    if not object_key_or_url or not is_r2_configured():
        return False

    cfg = current_app.config
    key = object_key_or_url
    public_base = (cfg.get('R2_PUBLIC_URL') or '').strip().rstrip('/')
    if public_base and key.startswith(public_base + '/'):
        key = key[len(public_base) + 1:]
    elif key.startswith('http://') or key.startswith('https://'):
        # Extract path after host (and optional bucket prefix)
        from urllib.parse import urlparse
        path = urlparse(key).path.lstrip('/')
        bucket = cfg.get('R2_BUCKET_NAME', '')
        if bucket and path.startswith(bucket + '/'):
            path = path[len(bucket) + 1:]
        key = path

    try:
        client = get_r2_client()
        client.delete_object(Bucket=cfg['R2_BUCKET_NAME'], Key=key)
        return True
    except Exception:
        return False
