from datetime import datetime, timezone
from app.extensions import db


DEFAULT_SETTINGS = {
    # Brand & Domain (100% Admin-Amendable)
    'site_name': 'PSG Global Media',
    'site_tagline': 'Giving Voice to the People, Reporting the Truth.',
    'site_motto': 'Inform · Inspire · Connect',
    'site_description': 'PSG Global Media — Authoritative breaking news, politics, business, entertainment, sports, and global coverage from Nigeria and around the world.',
    'custom_domain': 'psgworldmedia.com.ng',
    'site_url': 'https://psgworldmedia.com.ng',

    # Newsroom & Commercial Contact Desk
    'phone_primary': '+234 814 826 1585',
    'phone_secondary': '07067141526',
    'email': 'psgglobalworldltd@gmail.com',
    'office_address': 'Lagos, Nigeria',
    'whatsapp_number': '+2348148261585',

    # Social Media Channels (100% Admin-Amendable — blank hides the icon)
    'social_x': 'https://x.com/psgworldmedia',
    'social_facebook': 'https://facebook.com/psgworldmedia',
    'social_instagram': 'https://instagram.com/psgworldmedia',
    'social_youtube': 'https://youtube.com/@psgworldmedia',
    'social_tiktok': '',
    'social_linkedin': '',
    'social_whatsapp_channel': '',
    'social_telegram': '',

    # Broadcast, Reader Features & Monetization Controls
    'breaking_alert_text': '',
    'breaking_alert_url': '',
    'enable_audio_briefing': '1',
    'enable_dark_mode': '1',
    'enable_comments': '1',
    'ads_enabled': '1',
    'ads_txt_content': '# PSG Global Media (psgworldmedia.com.ng) authorized digital sellers\n# Add your Google AdSense publisher line below once issued.',
    'google_analytics_id': '',
    'footer_note': 'Independent journalism covering Nigeria, Africa, and the world.',
}


class SiteSetting(db.Model):
    __tablename__ = 'site_settings'

    key = db.Column(db.String(100), primary_key=True)
    value = db.Column(db.Text, nullable=False, default='')
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    @classmethod
    def get_all(cls):
        """Return merged dict of DEFAULT_SETTINGS overlaid with saved DB settings."""
        merged = dict(DEFAULT_SETTINGS)
        try:
            rows = cls.query.all()
            for row in rows:
                merged[row.key] = row.value if row.value is not None else ''
        except Exception:
            pass
        return merged

    @classmethod
    def set_many(cls, updates: dict):
        """Upsert multiple allowed setting keys in a single transaction."""
        now = datetime.now(timezone.utc)
        for key, raw_val in updates.items():
            if key not in DEFAULT_SETTINGS:
                continue
            val = '' if raw_val is None else str(raw_val).strip()
            existing = db.session.get(cls, key)
            if existing:
                existing.value = val
                existing.updated_at = now
            else:
                db.session.add(cls(key=key, value=val, updated_at=now))
        db.session.commit()

    def __repr__(self):
        return f'<SiteSetting {self.key}>'
