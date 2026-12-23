import os
from datetime import timedelta

basedir = os.path.abspath(os.path.dirname(__file__))


def _normalize_database_url(raw_url):
    """Normalize PostgreSQL URLs for SQLAlchemy 2.x + Supabase/Neon serverless Postgres."""
    if not raw_url:
        return 'sqlite:///news.db'
    url = raw_url.strip()
    if url.startswith('postgres://'):
        url = 'postgresql://' + url[len('postgres://'):]
    # Managed cloud Postgres (Neon & Supabase) requires TLS; ensure sslmode=require.
    if any(host in url for host in ('neon.tech', 'supabase.com', 'supabase.co')) and 'sslmode=' not in url:
        sep = '&' if '?' in url else '?'
        url = f'{url}{sep}sslmode=require'
    return url


def _build_engine_options(db_url):
    """Tune SQLAlchemy connection pool for Supabase/Neon poolers vs SQLite."""
    if db_url.startswith('sqlite'):
        return {}
    # On Vercel serverless + PgBouncer/Supavisor transaction poolers, NullPool closes
    # sockets immediately after each request so serverless instances never exhaust
    # database connection limits and managed computes suspend cleanly when idle.
    is_pooled = ('-pooler' in db_url) or ('pooler.supabase.com' in db_url) or (':6543/' in db_url)
    if os.getenv('VERCEL') and is_pooled:
        from sqlalchemy.pool import NullPool
        return {
            'poolclass': NullPool,
            'connect_args': {'connect_timeout': 10},
        }
    return {
        'pool_pre_ping': True,
        'pool_recycle': 120,
        'pool_size': 2,
        'max_overflow': 2,
        'connect_args': {'connect_timeout': 10},
    }


class Config:
    """Base configuration for PSG Global Media."""
    SECRET_KEY = os.getenv('SECRET_KEY', 'default-secret-key')
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Database — Neon PostgreSQL for production, SQLite fallback for local dev/tests
    SQLALCHEMY_DATABASE_URI = _normalize_database_url(os.getenv('DATABASE_URL'))
    SQLALCHEMY_ENGINE_OPTIONS = _build_engine_options(SQLALCHEMY_DATABASE_URI)

    # Cloudflare R2 (S3-compatible object storage for images & media)
    R2_ACCOUNT_ID = os.getenv('R2_ACCOUNT_ID', '')
    R2_ACCESS_KEY_ID = os.getenv('R2_ACCESS_KEY_ID', '')
    R2_SECRET_ACCESS_KEY = os.getenv('R2_SECRET_ACCESS_KEY', '')
    R2_BUCKET_NAME = os.getenv('R2_BUCKET_NAME', '')
    R2_PUBLIC_URL = os.getenv('R2_PUBLIC_URL', '')
    R2_ENDPOINT_URL = os.getenv('R2_ENDPOINT_URL', '')

    # Redis
    REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')

    # Google OAuth
    GOOGLE_CLIENT_ID = os.getenv('GOOGLE_CLIENT_ID', '')
    GOOGLE_CLIENT_SECRET = os.getenv('GOOGLE_CLIENT_SECRET', '')

    # Cache
    CACHE_TYPE = 'SimpleCache'
    CACHE_DEFAULT_TIMEOUT = 300

    # Local Upload Fallback (uses /tmp on read-only serverless runtimes like Vercel)
    UPLOAD_FOLDER = (
        '/tmp/uploads'
        if os.getenv('VERCEL')
        else os.path.join(os.path.dirname(basedir), 'uploads')
    )
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50MB
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp', 'mp4', 'webm', 'pdf'}

    # Mail
    MAIL_SERVER = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
    MAIL_PORT = int(os.getenv('MAIL_PORT', 587))
    MAIL_USE_TLS = os.getenv('MAIL_USE_TLS', 'true').lower() == 'true'
    MAIL_USERNAME = os.getenv('MAIL_USERNAME', '')
    MAIL_PASSWORD = os.getenv('MAIL_PASSWORD', '')

    # Site Branding
    SITE_NAME = os.getenv('SITE_NAME', 'PSG Global Media')
    SITE_TAGLINE = os.getenv('SITE_TAGLINE', 'Giving Voice to the People, Reporting the Truth.')
    SITE_MOTTO = os.getenv('SITE_MOTTO', 'Inform • Inspire • Connect')
    SITE_DESCRIPTION = os.getenv(
        'SITE_DESCRIPTION',
        'PSG Global Media — Giving voice to the people, reporting the truth. Breaking news, politics, business, entertainment, sports, and video stories.'
    )
    SITE_URL = os.getenv('SITE_URL', 'https://psg-global-media.vercel.app')
    SITE_EMAIL = os.getenv('SITE_EMAIL', 'psgglobalworldltd@gmail.com')
    SITE_PHONE_PRIMARY = os.getenv('SITE_PHONE_PRIMARY', '+234 814 826 1585')
    SITE_PHONE_SECONDARY = os.getenv('SITE_PHONE_SECONDARY', '07067141526')
    ITEMS_PER_PAGE = int(os.getenv('ITEMS_PER_PAGE', 20))

    # Session
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)


class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_ECHO = False


class ProductionConfig(Config):
    DEBUG = False
    WTF_CSRF_ENABLED = False
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'


config_map = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
}


def get_config(config_name=None):
    if config_name is None:
        config_name = os.getenv('FLASK_ENV', 'development')
    return config_map.get(config_name, DevelopmentConfig)
