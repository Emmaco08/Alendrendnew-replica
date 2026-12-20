from datetime import datetime, timezone
import os
from flask import Flask, request, session
from dotenv import load_dotenv

load_dotenv()
from app.config import get_config
from app.extensions import db, migrate, login_manager, mail, cache, csrf


def create_app(config_name=None):
    app = Flask(__name__)

    from flask import send_from_directory

    # Load config
    config = get_config(config_name)
    app.config.from_object(config)

    # Refresh dynamic environment overrides (e.g. tests or runtime env changes)
    from app.config import _normalize_database_url, _build_engine_options
    dynamic_db_url = _normalize_database_url(os.getenv('DATABASE_URL'))
    app.config['SQLALCHEMY_DATABASE_URI'] = dynamic_db_url
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = _build_engine_options(dynamic_db_url)
    for _env_key in ('R2_ACCOUNT_ID', 'R2_ACCESS_KEY_ID', 'R2_SECRET_ACCESS_KEY', 'R2_BUCKET_NAME', 'R2_PUBLIC_URL', 'R2_ENDPOINT_URL'):
        app.config[_env_key] = os.getenv(_env_key, '')

    # Trust the first proxy hop (Vercel/Render/Cloudflare)
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    @app.route('/uploads/<path:filename>')
    def uploaded_file(filename):
        return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

    # Ensure upload folder exists (safe on read-only serverless filesystems)
    try:
        os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    except OSError:
        pass

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)
    mail.init_app(app)
    cache.init_app(app)
    csrf.init_app(app)

    from app.extensions import oauth
    oauth.init_app(app)
    oauth.register(
        name='google',
        client_id=app.config['GOOGLE_CLIENT_ID'],
        client_secret=app.config['GOOGLE_CLIENT_SECRET'],
        server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
        client_kwargs={'scope': 'openid email profile'},
    )
    csrf.exempt('app.blueprints.admin.routes.upload_media')
    csrf.exempt('app.blueprints.api.routes.ad_impression')
    csrf.exempt('app.blueprints.api.routes.cron_ai_news')
    csrf.exempt('app.blueprints.api.routes.cron_ai_worker')

    # Configure login manager
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.login_message_category = 'info'

    # Import models so they're registered with SQLAlchemy
    with app.app_context():
        from app.models import user, article, category, media, revision, ad, comment, like, bookmark, view, activity, setting, ai_news, auth_otp
        try:
            db.create_all()
            # Safely add upgraded columns on existing databases
            from sqlalchemy import text, inspect
            insp = inspect(db.engine)
            tables = set(insp.get_table_names())
            schema_upgrades = {
                'advertisements': {
                    'ad_type': "VARCHAR(20) NOT NULL DEFAULT 'image'",
                    'mobile_image_url': "VARCHAR(500)",
                    'html_code': "TEXT",
                    'starts_at': "TIMESTAMP",
                    'ends_at': "TIMESTAMP",
                },
                'ai_sources': {
                    'region': "VARCHAR(30) NOT NULL DEFAULT 'international'",
                },
                'ai_run_logs': {
                    'placement': "VARCHAR(30)",
                    'importance_score': "INTEGER",
                },
            }
            for tbl, col_map in schema_upgrades.items():
                if tbl in tables:
                    existing_cols = {c['name'] for c in insp.get_columns(tbl)}
                    for col_name, col_def in col_map.items():
                        if col_name not in existing_cols:
                            db.session.execute(text(f"ALTER TABLE {tbl} ADD COLUMN {col_name} {col_def}"))
            db.session.commit()
        except Exception:
            db.session.rollback()

    @login_manager.user_loader
    def load_user(user_id):
        from app.models.user import User
        user = db.session.get(User, int(user_id))
        return user if user and user.is_active else None

    @app.before_request
    def check_publication_queue():
        # Serverless deployments have no resident worker. Promote due stories
        # atomically before the first request that could display them.
        if request.method in ('GET', 'HEAD') and (
            request.blueprint in ('main', 'api') or request.endpoint in ('admin.articles', 'admin.dashboard')
        ):
            from app.services.article_service import release_due_articles
            release_due_articles()

    @app.after_request
    def protect_private_pages(response):
        if request.blueprint in ('admin', 'account', 'auth') or (
            request.blueprint in ('main', 'api') and '_user_id' in session
        ):
            response.headers['Cache-Control'] = 'no-store, private'
        if request.blueprint == 'auth':
            response.headers['Referrer-Policy'] = 'no-referrer'
        return response

    from app.utils.r2_helper import cover_image_badge
    app.add_template_filter(cover_image_badge)

    # Register blueprints
    from app.blueprints.main.routes import main_bp
    from app.blueprints.auth.routes import auth_bp
    from app.blueprints.admin.routes import admin_bp
    from app.blueprints.api.routes import api_bp
    from app.blueprints.live.routes import live_bp
    from app.blueprints.account.routes import account_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(api_bp, url_prefix='/api')
    app.register_blueprint(live_bp, url_prefix='/live')
    app.register_blueprint(account_bp, url_prefix='/account')

    @app.context_processor
    def inject_ads():
        from app.models.ad import Advertisement
        from app.models.setting import SiteSetting
        active = None

        def get_active_ads(position):
            # Resolve all slots together, once per rendered page.
            nonlocal active
            if active is None:
                active = {}
                if SiteSetting.get_all().get('ads_enabled', '1') == '1':
                    now = datetime.now(timezone.utc)
                    rows = Advertisement.query.filter(
                        Advertisement.is_active.is_(True),
                        db.or_(Advertisement.starts_at.is_(None), Advertisement.starts_at <= now),
                        db.or_(Advertisement.ends_at.is_(None), Advertisement.ends_at >= now)
                    ).order_by(Advertisement.priority.desc(), Advertisement.id).all()
                    for ad in rows:
                        active.setdefault(ad.position, []).append(ad)
            return active.get(position, [])[:3]
        return {'get_active_ads': get_active_ads}

    @app.context_processor
    def inject_globals():
        from app.models.category import Category
        from app.models.article import Article
        from app.models.setting import SiteSetting
        from app.utils.r2_helper import is_r2_configured

        now = datetime.now(timezone.utc)
        breaking = []
        cats = []
        settings = SiteSetting.get_all()
        try:
            from datetime import timedelta
            fresh_cutoff = now - timedelta(hours=18)
            breaking_raw = (
                Article.query
                .filter(Article.status == 'published')
                .filter(Article.is_breaking == True)
                .filter(Article.published_at >= fresh_cutoff)
                .filter(Article.breaking_until.isnot(None))
                .filter(Article.breaking_until > now)
                .order_by(Article.published_at.desc())
                .limit(5)
                .all()
            )
            for art in breaking_raw:
                try:
                    bu = art.breaking_until
                    if bu:
                        bu_utc = bu if bu.tzinfo else bu.replace(tzinfo=timezone.utc)
                        if bu_utc > now:
                            breaking.append(art)
                except Exception:
                    pass
            cats = Category.query.filter_by(is_active=True).order_by(Category.sort_order, Category.name).all()
        except Exception:
            pass

        social_links = [
            {'key': 'x', 'label': 'X (Twitter)', 'url': settings.get('social_x', '').strip()},
            {'key': 'facebook', 'label': 'Facebook', 'url': settings.get('social_facebook', '').strip()},
            {'key': 'instagram', 'label': 'Instagram', 'url': settings.get('social_instagram', '').strip()},
            {'key': 'youtube', 'label': 'YouTube', 'url': settings.get('social_youtube', '').strip()},
            {'key': 'tiktok', 'label': 'TikTok', 'url': settings.get('social_tiktok', '').strip()},
            {'key': 'linkedin', 'label': 'LinkedIn', 'url': settings.get('social_linkedin', '').strip()},
            {'key': 'whatsapp', 'label': 'WhatsApp Channel', 'url': settings.get('social_whatsapp_channel', '').strip()},
            {'key': 'telegram', 'label': 'Telegram', 'url': settings.get('social_telegram', '').strip()},
        ]
        active_socials = [s for s in social_links if s['url']]

        site_url = (settings.get('site_url') or app.config.get('SITE_URL', 'https://www.psgglobalmedia.com.ng')).rstrip('/')

        return {
            'site_settings': settings,
            'site_name': settings.get('site_name') or app.config['SITE_NAME'],
            'site_tagline': settings.get('site_tagline') or app.config.get('SITE_TAGLINE', 'Giving Voice to the People, Reporting the Truth.'),
            'site_motto': settings.get('site_motto') or app.config.get('SITE_MOTTO', 'Inform · Inspire · Connect'),
            'site_domain': settings.get('custom_domain') or 'psgglobalmedia.com.ng',
            'site_url': site_url,
            'site_email': settings.get('email') or app.config.get('SITE_EMAIL', 'psgglobalworldltd@gmail.com'),
            'site_phone_primary': settings.get('phone_primary') or app.config.get('SITE_PHONE_PRIMARY', '+234 814 826 1585'),
            'site_phone_secondary': settings.get('phone_secondary') or app.config.get('SITE_PHONE_SECONDARY', '07067141526'),
            'site_office': settings.get('office_address') or 'Lagos, Nigeria',
            'site_description': settings.get('site_description') or app.config['SITE_DESCRIPTION'],
            'social_links': active_socials,
            'enable_audio_briefing': settings.get('enable_audio_briefing', '1') == '1',
            'enable_dark_mode': settings.get('enable_dark_mode', '1') == '1',
            'enable_comments': settings.get('enable_comments', '1') == '1',
            'breaking_alert_text': settings.get('breaking_alert_text', '').strip(),
            'breaking_alert_url': settings.get('breaking_alert_url', '').strip(),
            'google_analytics_id': settings.get('google_analytics_id', '').strip(),
            'footer_note': settings.get('footer_note', '').strip(),
            'categories': cats,
            'current_year': now.year,
            'current_datetime': now,
            'breaking': breaking,
            'r2_configured': is_r2_configured(app),
            'google_oauth_enabled': bool(
                (settings.get('google_client_id') or app.config.get('GOOGLE_CLIENT_ID') or os.getenv('GOOGLE_CLIENT_ID'))
                and (settings.get('google_client_secret') or app.config.get('GOOGLE_CLIENT_SECRET') or os.getenv('GOOGLE_CLIENT_SECRET'))
            ),
            'brevo_configured': bool((settings.get('brevo_api_key') or '').strip() or (os.getenv('BREVO_API_KEY') or '').strip()),
            'subscribe_popup_enabled': settings.get('subscribe_popup_enabled', '1') == '1',
            'audio_voices': VOICE_CATALOG,
            'audio_default_voice': DEFAULT_VOICE_ID,
        }

    # Template filters
    from app.utils.helpers import format_datetime, time_ago, make_excerpt, strip_html, reading_time
    from app.utils.audio_narrator import (
        VOICE_CATALOG,
        DEFAULT_VOICE_ID,
        estimate_audio_duration,
        format_duration,
    )
    app.template_filter('datetime')(format_datetime)
    app.template_filter('timeago')(time_ago)
    app.template_filter('excerpt')(make_excerpt)
    app.template_filter('striptags')(strip_html)
    app.template_filter('reading_time')(reading_time)
    app.template_filter('audio_seconds')(lambda art: estimate_audio_duration(art, mode='full'))
    app.template_filter('audio_duration')(lambda art: format_duration(estimate_audio_duration(art, mode='full')))
    app.template_filter('fmt_duration')(format_duration)

    # Error handlers
    register_error_handlers(app)

    # CLI commands
    register_commands(app)

    return app


def register_error_handlers(app):
    from flask import render_template

    @app.errorhandler(404)
    def not_found(e):
        return render_template('errors/404.html'), 404

    @app.errorhandler(500)
    def server_error(e):
        return render_template('errors/500.html'), 500

    @app.errorhandler(403)
    def forbidden(e):
        return render_template('errors/403.html'), 403


def register_commands(app):
    """Custom Flask CLI commands."""
    import click
    from app.extensions import db
    from app.models.user import User
    from app.models.category import Category

    @app.cli.command('create-admin')
    @click.option('--email', prompt=True)
    @click.option('--password', prompt=True, hide_input=True, confirmation_prompt=True)
    @click.option('--name', prompt='Full name')
    def create_admin(email, password, name):
        """Create an admin user."""
        user = User(
            email=email,
            name=name,
            role='admin',
            is_active=True,
            email_verified=True
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f'✓ Admin user {email} created successfully!')

    @app.cli.command('seed-categories')
    def seed_categories():
        """Add default PSG Global Media categories."""
        defaults = [
            ('News', 'news', 'Breaking headlines, national coverage, and developing reports', '#0B4FD9', 1),
            ('Politics', 'politics', 'Politics, governance, policy, and public affairs', '#1D4ED8', 2),
            ('Business', 'business', 'Business, markets, finance, and economy', '#0F766E', 3),
            ('Entertainment', 'entertainment', 'Film, music, culture, and lifestyle', '#C026D3', 4),
            ('Sports', 'sports', 'Scores, match reports, highlights, and analysis', '#EA580C', 5),
            ('Blog', 'blog', 'Opinion, commentary, features, and editorial voices', '#4338CA', 6),
            ('Videos', 'videos', 'Broadcast reports, interviews, and video explainers', '#DC2626', 7),
            ('World', 'world', 'International affairs and global developments', '#0369A1', 8),
            ('Technology', 'technology', 'Tech news, innovation, and digital economy', '#7C3AED', 9),
        ]

        for name, slug, description, color, sort_order in defaults:
            if not Category.query.filter_by(slug=slug).first():
                cat = Category(
                    name=name,
                    slug=slug,
                    description=description,
                    color=color,
                    sort_order=sort_order,
                )
                db.session.add(cat)

        db.session.commit()
        click.echo('✓ Default PSG Global Media categories created!')
