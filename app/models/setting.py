from datetime import datetime, timezone
from app.extensions import db


DEFAULT_SETTINGS = {
    'evening_enabled': '0',
    'evening_hour': '18',
    # Brand & Domain (100% Admin-Amendable)
    'site_name': 'PSG Global Media',
    'site_tagline': 'Giving Voice to the People, Reporting the Truth.',
    'site_motto': 'Inform · Inspire · Connect',
    'site_description': 'PSG Global Media — Authoritative breaking news, politics, business, entertainment, sports, and global coverage from Nigeria and around the world.',
    'custom_domain': 'psgglobalmedia.com.ng',
    'site_url': 'https://www.psgglobalmedia.com.ng',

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
    'enable_audio_jingles': '1',
    'podcast_male_voice': 'en-US-AndrewMultilingualNeural',
    'enable_dark_mode': '1',
    'enable_comments': '1',
    'ads_enabled': '1',
    'show_article_advertise_card': '1',
    'show_article_follow_card': '1',
    'ads_txt_content': '# PSG Global Media (psgglobalmedia.com.ng) authorized digital sellers\n# Add your Google AdSense publisher line below once issued.',
    'google_analytics_id': '',
    'google_site_verification': '',
    'bing_site_verification': '',
    'yandex_site_verification': '',
    'indexnow_key': '9f4c2a8e1d7b6035a9e2c4f8b1d0e7c3',
    'og_card_style': 'auto',
    'footer_note': 'Independent journalism covering Nigeria, Africa, and the world.',

    # Brevo Transactional Email & OTP Delivery (Authenticated on psgglobalmedia.com.ng)
    'brevo_api_key': '',
    'brevo_sender_email': 'newsroom@psgglobalmedia.com.ng',
    'brevo_sender_name': 'PSG Global Media',
    'brevo_reply_to': 'psgglobalworldltd@gmail.com',
    'brevo_list_id': '6',

    # Google Sign-In (OAuth 2.0 — uses Vercel env vars or Admin override)
    'google_client_id': '',
    'google_client_secret': '',

    # BBC-Style Smart Newsletter Subscribe Popup
    'subscribe_popup_enabled': '1',
    'subscribe_popup_delay_sec': '18',
    'subscribe_popup_headline': 'The day’s news, in your inbox',
    'subscribe_popup_subtext': 'Choose the stories you follow, from breaking news in Nigeria to business and sport around the world.',

    # Automated AI News Desk (NVIDIA NIM + Global & Nigerian Sources)
    'ai_enabled': '0',
    'ai_interval_minutes': '120',
    'ai_articles_per_run': '3',
    'ai_auto_publish': '1',
    'ai_mirror_images_r2': '1',
    'ai_auto_clean_image_logos': '1',
    'ai_add_photo_credit': '1',
    'ai_add_video_credit': '1',
    'ai_include_video': '1',
    'ai_smart_placement': '1',
    'ai_breaking_threshold': '88',
    'ai_hero_threshold': '76',
    'ai_region_mix': 'balanced',
    'ai_nvidia_model': 'nvidia/nemotron-3.5-lightning-30b-a3b',
    'ai_nvidia_api_key': '',
    'ai_last_auto_run_at': '',
    'ai_logo_backfill_cursor_v2': '',
    'ai_logo_backfill_cursor_v3': '',
    'ai_placement_recalibrated_v2': '',
    'ai_tone': 'Authoritative BBC World Service & PSG Global Media broadcast journalism — neutral, sharp, deeply contextual, and globally credible.',
    'ai_training_playbook': (
        '1. Write like a BBC World Service senior correspondent serving Nigeria, Africa, and global readers.\n'
        '2. Use crisp sentence-case headlines (never ALL CAPS, never clickbait). Lead with the concrete news development in paragraph 1 (Who, What, Where, When, Why).\n'
        '3. Structure every report with 6-8 tight paragraphs, 1-2 clear subheadings, accurate attributed quotes, and 3-4 punchy At-a-Glance takeaways.\n'
        '4. Smart Site Placement Rubric:\n'
        '   - breaking (score 88-100): Urgent breaking events — major Nigerian presidential/federal policy shocks, security emergencies, central bank shocks, major wars/diplomatic crises, historic sports victories.\n'
        '   - hero_lead (score 76-87): Top front-page national or global lead stories that define the day\'s news cycle.\n'
        '   - spotlight (score 65-75): High-impact analysis, deep business/tech shifts, major interviews, culture/sports features for the dark Spotlight band.\n'
        '   - standard (score 1-64): Solid beat/desk coverage routed to its exact News Desk (News, Politics, Business, Sports, Technology, Entertainment, World, Health, Science).\n'
        '5. Never fabricate quotes, figures, or facts not present in the source report.'
    ),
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
        """Return merged dict of DEFAULT_SETTINGS overlaid with saved DB settings (60s TTL cached on warm workers)."""
        from app.utils.ttl_cache import ttl_get_or_set

        def _load():
            merged = dict(DEFAULT_SETTINGS)
            try:
                rows = cls.query.all()
                for row in rows:
                    merged[row.key] = row.value if row.value is not None else ''
            except Exception:
                pass
            return merged

        return dict(ttl_get_or_set('site_settings', 180.0, _load))

    @classmethod
    def set_many(cls, updates: dict):
        """Upsert multiple allowed setting keys in a single transaction."""
        from app.utils.ttl_cache import ttl_invalidate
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
        ttl_invalidate('site_settings', 'active_ads')

    def __repr__(self):
        return f'<SiteSetting {self.key}>'
