import json
import os
from datetime import datetime, timezone

import pytest

from app import create_app
from app.extensions import db
from app.models.ai_news import AIBatchJob, AISource
from app.models.article import Article
from app.models.category import Category
from app.models.setting import SiteSetting
from app.models.user import User
from tests.test_routes import SOURCE_BODY, _well_formed_ai_blocks, sign_in


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv('DATABASE_URL', f'sqlite:///{tmp_path}/desk_ai_v2.db')
    monkeypatch.setenv('CRON_SECRET', 'test-desk-ai-cron-secret-key')
    monkeypatch.delenv('R2_ACCESS_KEY_ID', raising=False)
    monkeypatch.delenv('R2_SECRET_ACCESS_KEY', raising=False)
    monkeypatch.delenv('R2_BUCKET_NAME', raising=False)

    application = create_app('development')
    application.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,
        SQLALCHEMY_DATABASE_URI=f'sqlite:///{tmp_path}/desk_ai_v2.db',
        UPLOAD_FOLDER=str(tmp_path / 'uploads'),
    )
    os.makedirs(application.config['UPLOAD_FOLDER'], exist_ok=True)

    with application.app_context():
        db.create_all()
        superadmin = User(
            email='chief@psgglobalmedia.com.ng',
            name='Chief Editor',
            role='superadmin',
            is_active=True,
            email_verified=True,
        )
        superadmin.set_password('StrongPass123!')
        admin2 = User(
            email='desk@psgglobalmedia.com.ng',
            name='Managing Editor',
            role='admin',
            is_active=True,
            email_verified=True,
        )
        admin2.set_password('StrongPass123!')
        inactive_admin = User(
            email='inactive@psgglobalmedia.com.ng',
            name='Former Admin',
            role='admin',
            is_active=False,
            email_verified=True,
        )
        inactive_admin.set_password('StrongPass123!')
        reader = User(
            email='reader@example.org',
            name='Reader',
            role='reader',
            is_active=True,
            email_verified=True,
        )
        reader.set_password('StrongPass123!')

        cat_news = Category(name='News', slug='news', description='Top news', color='#000000', sort_order=1)
        cat_biz = Category(name='Business', slug='business', description='Business', color='#000000', sort_order=2)
        db.session.add_all([superadmin, admin2, inactive_admin, reader, cat_news, cat_biz])
        db.session.commit()

    yield application


@pytest.fixture
def client(app):
    return app.test_client()


def test_desk_ai_ui_hides_models_and_check_button_and_shows_launch_modal(client):
    sign_in(client, user_id=1)
    res = client.get('/admin/ai-newsroom')
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    # Zero model identifiers, zero check button, zero manual publish checkbox on main page
    for forbidden in (
        'Test & Pick Fastest',
        'test-nvidia',
        'ai_nvidia_model',
        'nemotron',
        'llama-3',
        'qwen/',
        'Publish Live Immediately',
    ):
        assert forbidden.lower() not in html.lower(), f'Forbidden UI text leaked: {forbidden}'

    # Required Desk AI v2.0 interactive components
    assert 'batch-launch-modal' in html
    assert 'Auto-Publish Live' in html
    assert 'Manual Editorial Review' in html
    assert 'schedule-countdown' in html
    assert 'mission-telemetry-log' in html


def test_cloud_batch_survives_disconnect_and_enforces_hmac(client, app, monkeypatch):
    from app.utils import ai_newsroom as ai

    monkeypatch.setattr(ai, 'get_nvidia_api_key', lambda settings: 'test-key')
    monkeypatch.setattr(ai, 'kick_cloud_worker', lambda **kw: True)
    monkeypatch.setattr(
        ai,
        'discover_batch_candidates',
        lambda **kw: [
            {
                'title': 'Coastal road consultation opens for Lagos residents',
                'url': 'https://example.org/story-1',
                'source_name': 'BBC News',
                'region': 'international',
                'category_slug': 'news',
            }
        ],
    )
    monkeypatch.setattr(
        ai,
        'extract_story_details',
        lambda url, **kw: {'url': url, 'title': kw.get('fallback_title', 'Consultation'), 'text': SOURCE_BODY},
    )
    monkeypatch.setattr(
        ai,
        '_fine_tune_story',
        lambda *a, **kw: (
            {
                'title': 'Lagos coastal road consultation opens to residents',
                'subtitle': 'Officials invite public feedback on the proposed flood response corridor.',
                'category_slug': 'news',
                'importance_score': 82,
                'placement': 'hero_lead',
                'placement_reason': 'High civic relevance for commuters and local residents.',
                'blocks': _well_formed_ai_blocks(),
            },
            'nvidia/nemotron-3.5-super-vl-120b-a12b',
        ),
    )

    sign_in(client, user_id=1)
    start = client.post(
        '/admin/ai-newsroom/batch/start',
        json={'count': 1, 'publish_mode': 'manual', 'region': 'balanced'},
    )
    assert start.status_code == 200
    data = start.json
    assert data['ok'] is True
    job_id = data['job']['id']
    assert data['job']['publish_mode'] == 'manual'
    assert data['job']['status'] == 'running'

    # Unauthenticated / invalid HMAC call to /api/cron/ai-worker must fail 401
    guest = app.test_client()
    bad_resp = guest.post(
        '/api/cron/ai-worker',
        data=json.dumps({'job_id': job_id}),
        content_type='application/json',
        headers={'X-PSG-Signature': 'deadbeef'},
    )
    assert bad_resp.status_code == 401

    # Valid HMAC-signed worker step runs cleanly even with NO browser session!
    body = json.dumps({'job_id': job_id, 'concurrency': 2}, separators=(',', ':'))
    sig = ai.compute_worker_signature(body)
    ok_resp = guest.post(
        '/api/cron/ai-worker',
        data=body,
        content_type='application/json',
        headers={'X-PSG-Signature': sig},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json['ok'] is True
    assert ok_resp.json['done'] is True
    assert ok_resp.json['job']['status'] == 'completed'
    assert ok_resp.json['job']['completed_count'] == 1

    with app.app_context():
        art = Article.query.filter_by(title='Lagos coastal road consultation opens to residents').one()
        assert art.status == 'draft'
        assert art.is_featured is True
        # Zero "Reporting compiled and adapted" boilerplate credit in saved blocks
        raw_blocks_json = json.dumps(art.content_blocks or [])
        assert 'reporting compiled and adapted' not in raw_blocks_json.lower()
        job = db.session.get(AIBatchJob, job_id)
        assert job.status == 'completed'
        assert job.completed_count == 1


def test_desk_ai_v3_verbatim_fallback_preserves_full_source_without_credit(app, monkeypatch):
    """If NVIDIA AI fails or is unreachable, Desk AI v3.0 falls back cleanly to word-for-word full source reporting."""
    from app.utils import ai_newsroom as ai

    monkeypatch.setattr(ai, 'get_nvidia_api_key', lambda settings: '')
    monkeypatch.setattr(ai, 'kick_cloud_worker', lambda **kw: True)
    monkeypatch.setattr(
        ai,
        'extract_story_details',
        lambda url, **kw: {
            'url': url,
            'title': 'Senate committees review Lagos coastal road flood design',
            'text': SOURCE_BODY,
            'quote_evidence': [
                {'text': 'Drainage upgrades must finish before peak rains.', 'attribution': 'Ngozi Bello'}
            ],
        },
    )

    with app.app_context():
        res = ai.generate_from_single_url(
            article_url='https://www.premiumtimesng.com/news/lagos-coastal-review',
            source_name='Premium Times Nigeria',
            draft_only=False,
            fine_tune=True,
        )
        assert res['ok'] is True
        art = Article.query.get(res['article']['id'])
        assert art.status == 'published'
        blocks_text = ' '.join(
            str(b.get('content') or b.get('text') or '') for b in art.public_content_blocks
        )
        assert len(blocks_text.split()) >= 120
        assert 'Reporting compiled and adapted' not in blocks_text


def test_scheduled_run_emails_all_active_admins_and_superadmins(app, monkeypatch):
    from app.utils import ai_newsroom as ai
    from app.utils import brevo_mailer

    sent_emails = []
    monkeypatch.setattr(ai, 'get_nvidia_api_key', lambda settings: 'test-key')
    monkeypatch.setattr(ai, 'kick_cloud_worker', lambda **kw: True)
    monkeypatch.setattr(
        ai,
        'discover_batch_candidates',
        lambda **kw: [
            {
                'title': 'Central bank outlines fresh liquidity guidance for lenders',
                'url': 'https://example.org/cbn-guidance',
                'source_name': 'Channels TV',
                'region': 'nigeria',
                'category_slug': 'business',
            }
        ],
    )
    monkeypatch.setattr(
        ai,
        'extract_story_details',
        lambda url, **kw: {'url': url, 'title': kw.get('fallback_title', 'Liquidity guidance'), 'text': SOURCE_BODY},
    )
    monkeypatch.setattr(
        ai,
        '_fine_tune_story',
        lambda *a, **kw: (
            {
                'title': 'Central bank outlines fresh liquidity guidance for lenders',
                'subtitle': 'Commercial banks review updated reserve rules ahead of the next quarter.',
                'category_slug': 'business',
                'importance_score': 92,
                'placement': 'breaking',
                'placement_reason': 'Urgent monetary policy update impacting markets across Nigeria.',
                'blocks': _well_formed_ai_blocks(),
            },
            'nvidia/nemotron-3.5-super-vl-120b-a12b',
        ),
    )
    monkeypatch.setattr(
        brevo_mailer,
        'send_brevo_email',
        lambda **kw: sent_emails.append(kw) or {'ok': True, 'message_id': 'msg-1'},
    )

    with app.app_context():
        AISource.ensure_defaults(sync_missing=False)
        SiteSetting.set_many({
            'brevo_api_key': 'test-brevo-key',
            'ai_enabled': '1',
            'ai_interval_minutes': '60',
            'ai_articles_per_run': '1',
            'ai_auto_publish': '1',
            'ai_last_auto_run_at': '',
        })
        result = ai.run_scheduler_tick(force_scheduled=False, site_origin='https://www.psgglobalmedia.com.ng')
        assert result['ok'] is True
        assert result['done'] is True
        assert result['job']['trigger_type'] == 'scheduled'
        assert result['job']['email_sent'] is True

        # Must email BOTH active superadmin & admin, and NEVER inactive admins or readers!
        recipients = {e['to_email'] for e in sent_emails}
        assert recipients == {'chief@psgglobalmedia.com.ng', 'desk@psgglobalmedia.com.ng'}
        for mail in sent_emails:
            assert 'Central bank outlines fresh liquidity guidance for lenders' in mail['html_content']
            assert 'BREAKING' in mail['html_content']
            assert 'nemotron' not in mail['html_content'].lower()

        # Telemetry now shows positive countdown (~60m) for next scheduled cycle
        telemetry = ai.get_schedule_telemetry()
        assert telemetry['enabled'] is True
        assert telemetry['seconds_remaining'] > 3500


def test_advert_scrubber_and_dangling_heading_removal():
    from app.utils.story_quality import sanitize_polished_blocks, scrub_editorial_paragraph

    # Glued Punch/BusinessDay ads and WhatsApp/Forex spam must be completely scrubbed
    assert scrub_editorial_paragraph(
        'NEWS FLASH: Nigerians can now earn $3000-$10,000 with premium domains, monthly salary is no longer enough.'
    ) == ''
    assert scrub_editorial_paragraph(
        'Follow The Punch Newspaper on WhatsApp for real-time updates, breaking news, and exclusive content.'
    ) == ''
    assert scrub_editorial_paragraph('Read also: 2027: When the ballot becomes a battlefield') == ''
    assert scrub_editorial_paragraph(
        'The bishops urged citizens to vote peacefully. AdvertisementAdvertisement'
    ) == 'The bishops urged citizens to vote peacefully.'
    assert scrub_editorial_paragraph(
        'Three firefighters were treated at the clinic.Make PUNCH part of your everyday routine.'
    ) == 'Three firefighters were treated at the clinic.'

    # Dangling trailing heading (scraped related link at article bottom) must be stripped
    blocks = sanitize_polished_blocks(
        {'quote_evidence': []},
        {
            'blocks': [
                {'type': 'heading', 'content': 'Leading heading should be dropped'},
                {'type': 'paragraph', 'content': 'Arsenal manager Mikel Arteta spoke warmly about his early career alongside Mauricio Pochettino.'},
                {'type': 'paragraph', 'content': 'Both coaches now prepare to meet on opposite sides of the touchline in the Premier League this weekend.'},
                {'type': 'heading', 'content': 'The evolution of Arsenal - what is the next step for Arteta?'},
            ]
        },
    )
    assert [b['type'] for b in blocks] == ['paragraph', 'paragraph']


def test_top_latest_news_ranked_ahead_of_stale_and_fluff():
    import time
    from app.utils.ai_newsroom import _score_candidate_priority

    now = time.time()
    fresh_breaking = {
        'title': 'CBN raises benchmark rate as President Tinubu reviews inflation plan',
        'description': 'Central Bank officials in Abuja unveiled urgent monetary measures.',
        'source_name': 'Channels TV',
        'published_ts': now - 1800,  # 30 mins ago
        'feed_rank': 0,
        'image': 'https://cdn.example.org/img.jpg',
    }
    stale_story = {
        'title': 'Old regional meeting concludes in London',
        'description': 'Delegates met last week.',
        'source_name': 'BBC News — Top Stories & World',
        'published_ts': now - (96 * 3600),  # 4 days old
        'feed_rank': 0,
    }
    fluff_story = {
        'title': 'Pundit predicts weekend score and hints at transfer rumour',
        'description': 'Video game sequel and darts predictions.',
        'source_name': 'Complete Sports Nigeria',
        'published_ts': now - 7200,  # 2 hours ago
        'feed_rank': 3,
    }
    s_fresh = _score_candidate_priority(fresh_breaking, now_ts=now)
    s_stale = _score_candidate_priority(stale_story, now_ts=now)
    s_fluff = _score_candidate_priority(fluff_story, now_ts=now)
    assert s_fresh > s_fluff + 30
    assert s_fresh > s_stale + 80


def test_clean_at_a_glance_eliminates_ellipsis_kicker_and_duplicates():
    from app.utils.story_quality import build_clean_at_a_glance, scrub_editorial_paragraph

    assert scrub_editorial_paragraph("...Presidential Air Fleet commander advised against President's flight – Onanuga") == ''

    blocks = [
        {'type': 'paragraph', 'content': 'The African Democratic Congress has accused President Bola Tinubu of cancelling his Kano trip to avoid facing angry crowds.'},
        {'type': 'paragraph', 'content': 'Presidential spokesperson Bayo Onanuga dismissed the claim, explaining that the Presidential Air Fleet commander advised against flying due to poor visibility.'},
        {'type': 'paragraph', 'content': 'Party leaders in Kano said residents had waited hours at the airport before officials confirmed the visit would be rescheduled.'},
        {'type': 'paragraph', 'content': 'Political analysts say the clash highlights intensifying northern campaigning ahead of the 2027 national elections.'},
    ]
    glance = build_clean_at_a_glance(
        headline='ADC accuses Tinubu of dodging hostile Kano reception',
        subtitle="...Presidential Air Fleet commander advised against President's flight – Onanuga",
        raw_summary="...Presidential Air Fleet commander advised against President's flight – Onanuga",
        raw_bullets=["...Presidential Air Fleet commander advised against President's flight – Onanuga"],
        blocks=blocks,
    )
    assert glance['summary'] and not glance['summary'].startswith('...')
    assert len(glance['bullets']) == 3
    for b in glance['bullets']:
        assert not b.startswith('...')
        assert b != glance['summary']


def test_anti_ad_multi_image_and_editorial_video_extraction():
    from app.utils.ai_newsroom import _extract_editorial_images, _extract_editorial_video

    html = """
    <article>
      <p>Lead reporting paragraph.</p>
      <figure><img src="https://cdn.example.org/photos/hero-main.jpg" alt="Hero"><figcaption>Lead</figcaption></figure>
      <div class="ad-unit"><img src="https://ads.example.org/banner-728x90.jpg" width="728" height="90" alt="Advertisement"></div>
      <a href="https://doubleclick.net/click"><img src="https://cdn.example.org/photos/forex-promo.jpg" width="800" height="500" alt="Forex trading"></a>
      <aside class="related-stories"><img src="https://cdn.example.org/photos/other-story.jpg" width="800" height="450" alt="Other story"></aside>
      <figure><img src="https://cdn.example.org/photos/scene-second.jpg" width="1200" height="720" alt="Emergency crews inspect the site"><figcaption>Firefighters surveying the Lagos warehouse.</figcaption></figure>
      <figure><img src="https://cdn.example.org/photos/scene-third.jpg" width="1000" height="660" alt="Governor addresses crowd"><figcaption>Officials speaking to affected residents.</figcaption></figure>
      <iframe data-lazy-src="https://www.youtube.com/embed/3Yt__A3PDi8?rel=0"></iframe>
    </article>
    """
    imgs = _extract_editorial_images(html, 'https://example.org/story', hero_url='https://cdn.example.org/photos/hero-main.jpg')
    urls = [i['url'] for i in imgs]
    assert urls == [
        'https://cdn.example.org/photos/scene-second.jpg',
        'https://cdn.example.org/photos/scene-third.jpg',
    ]
    assert imgs[0]['caption'] == 'Firefighters surveying the Lagos warehouse.'

    vid = _extract_editorial_video(html, html, 'https://example.org/story')
    assert vid == 'https://www.youtube.com/embed/3Yt__A3PDi8'


def test_breaking_promotion_and_stale_breaking_never_locks_hero(app, client):
    from datetime import datetime, timedelta, timezone
    import time as _t
    from app.extensions import db
    from app.models.article import Article
    from app.models.category import Category
    from app.models.user import User
    from app.utils.ai_newsroom import _resolve_placement

    # 1. Urgent fresh breaking story promotes cleanly to breaking
    tier, score, is_feat, is_pick, is_brk, brk_until = _resolve_placement(
        {'title': 'Factory explosion kills 16 and displaces thousands near capital', 'importance_score': 83, 'placement': 'hero_lead'},
        {'ai_smart_placement': '1', 'ai_breaking_threshold': '88', 'ai_hero_threshold': '76'},
        site_ctx={'active_breaking_count': 0, 'hero_needs_refresh': True},
        published_ts=_t.time() - 1200,
    )
    assert tier == 'breaking' and is_brk is True and is_feat is True and brk_until is not None

    # 2. A 3-day-old breaking story MUST NOT hijack the homepage Center Lead over today's featured story
    with app.app_context():
        admin = User.query.filter_by(role='superadmin').first()
        cat = Category.query.first()
        now = datetime.now(timezone.utc)
        old_brk = Article(
            title='Stale 3-Day-Old Grid Collapse Headline',
            slug='stale-3-day-old-grid-collapse',
            content_blocks=[{'type': 'paragraph', 'content': 'Old breaking story from three days ago.'}],
            status='published',
            is_featured=True,
            is_breaking=True,
            breaking_until=None,
            featured_image='https://cdn.example.org/old.jpg',
            published_at=now - timedelta(days=3),
            author_id=admin.id,
            category_id=cat.id,
        )
        fresh_lead = Article(
            title='Fresh Breaking Dispatch From Today Takes Center Lead',
            slug='fresh-breaking-dispatch-today',
            content_blocks=[{'type': 'paragraph', 'content': 'Brand new headline published minutes ago.'}],
            status='published',
            is_featured=True,
            is_breaking=False,
            featured_image='https://cdn.example.org/new.jpg',
            published_at=now - timedelta(minutes=5),
            author_id=admin.id,
            category_id=cat.id,
        )
        db.session.add_all([old_brk, fresh_lead])
        db.session.commit()

    html = client.get('/').get_data(as_text=True)
    assert '<h1 class="ed-lead-headline">Fresh Breaking Dispatch From Today Takes Center Lead</h1>' in html
    assert 'ed-live-tag' not in html


