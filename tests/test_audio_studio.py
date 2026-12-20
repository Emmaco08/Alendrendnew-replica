import os
from datetime import datetime, timezone

import pytest

from app import create_app
from app.extensions import db
from app.models.article import Article
from app.models.category import Category
from app.models.user import User


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv('DATABASE_URL', f'sqlite:///{tmp_path}/audio_studio.db')
    monkeypatch.delenv('R2_ACCESS_KEY_ID', raising=False)
    monkeypatch.delenv('R2_SECRET_ACCESS_KEY', raising=False)
    monkeypatch.delenv('R2_BUCKET_NAME', raising=False)

    application = create_app('development')
    application.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,
        SQLALCHEMY_DATABASE_URI=f'sqlite:///{tmp_path}/audio_studio.db',
        UPLOAD_FOLDER=str(tmp_path / 'uploads'),
    )
    os.makedirs(application.config['UPLOAD_FOLDER'], exist_ok=True)

    with application.app_context():
        db.create_all()
        admin = User(
            email='editor@psgglobalmedia.com.ng',
            name='PSG Editor',
            role='admin',
            is_active=True,
            email_verified=True,
        )
        admin.set_password('StrongPass123!')
        cat_news = Category(name='News', slug='news', description='Top news', color='#000000', sort_order=1)
        cat_biz = Category(name='Business', slug='business', description='Business', color='#000000', sort_order=2)
        db.session.add_all([admin, cat_news, cat_biz])
        db.session.flush()

        art = Article(
            title='CBN unveils ₦500bn liquidity plan for Nigerian lenders',
            subtitle='Regulators aim to boost market confidence across Lagos and Abuja.',
            slug='cbn-unveils-500bn-liquidity-plan',
            content_type='news',
            content_blocks=[
                {'type': 'paragraph', 'content': 'The CBN announced a ₦500bn support window alongside $2.4m in technical grants.'},
                {'type': 'heading', 'content': 'What banks expect next'},
                {'type': 'quote', 'text': 'Liquidity stability remains our top priority.', 'attribution': 'Ada Okafor'},
                {'type': 'paragraph', 'content': '<em>Reporting compiled and adapted by PSG Global Media Newsroom from BBC News.</em>'},
            ],
            status='published',
            is_featured=True,
            author_id=admin.id,
            category_id=cat_biz.id,
            published_at=datetime.now(timezone.utc),
        )
        art.update_searchable_text()
        db.session.add(art)
        db.session.commit()

    yield application


@pytest.fixture
def client(app):
    return app.test_client()


def test_broadcast_script_pronunciation_and_credit_stripping(app):
    from app.utils.audio_narrator import build_article_narration_script, format_duration

    with app.app_context():
        art = Article.query.first()
        script = build_article_narration_script(art, mode='full')
        assert 'C. B. N.' in script
        assert '500 billion naira' in script
        assert '2.4 million dollars' in script
        assert 'Ada Okafor said: Liquidity stability remains our top priority.' in script
        assert 'Reporting compiled and adapted' not in script
        assert format_duration(165) == '2:45'
        assert format_duration(45) == '0:45'


def test_audio_api_synthesizes_and_caches_two_host_podcast(client, app, monkeypatch):
    from app.utils import audio_narrator as narrator

    synth_calls = []

    def fake_dialogue(article, duo, mode='full'):
        return [
            {'speaker': 'A', 'text': 'Welcome to our briefing on the Central Bank liquidity plan.'},
            {'speaker': 'B', 'text': 'This five hundred billion naira window targets commercial lenders.'},
            {'speaker': 'A', 'text': 'How quickly could businesses feel the relief?'},
            {'speaker': 'B', 'text': 'Analysts expect calmer market conditions within weeks.'},
        ]

    def fake_synth_podcast(turns, duo):
        synth_calls.append((duo['hosts_label'], len(turns)))
        return b'ID3' + (b'\x00' * 18000), 68.4

    monkeypatch.setattr(narrator, 'generate_podcast_dialogue', fake_dialogue)
    monkeypatch.setattr(narrator, 'synthesize_podcast_mp3', fake_synth_podcast)

    with app.app_context():
        art = Article.query.first()
        # Nigerian story auto-selects Amaka & Tunde (zero user voice picking needed!)
        assert narrator.select_podcast_duo(art)['hosts_label'] == 'Amaka & Tunde'

    # First call synthesizes & caches two-host podcast MP3
    r1 = client.get('/api/audio/article/cbn-unveils-500bn-liquidity-plan')
    assert r1.status_code == 200
    d1 = r1.json
    assert d1['ok'] is True
    assert d1['cached'] is False
    assert d1['format'] == 'podcast'
    assert d1['hosts'] == 'Amaka & Tunde'
    assert d1['audio_url'].startswith('/uploads/audio/podcast/')
    assert d1['duration_label'] == '1:08'
    assert len(synth_calls) == 1

    # Second call serves from cache with ZERO re-synthesis
    r2 = client.get('/api/audio/article/cbn-unveils-500bn-liquidity-plan')
    assert r2.status_code == 200
    assert r2.json['cached'] is True
    assert r2.json['hosts'] == 'Amaka & Tunde'
    assert len(synth_calls) == 1

    # Audio briefing endpoint
    brief = client.get('/api/audio/briefing?category=business').json
    assert brief['ok'] is True
    assert brief['count'] == 1
    assert brief['tracks'][0]['duration_label']


def test_bbc_podcast_ui_is_clean_minimal_with_zero_voice_picker_or_credit(client):
    for path in ('/', '/audio', '/article/cbn-unveils-500bn-liquidity-plan'):
        res = client.get(path)
        assert res.status_code == 200
        html = res.get_data(as_text=True)
        assert 'voice-total' in html
        assert 'data-seek="-15"' in html
        assert 'data-seek="15"' in html
        assert 'Two-host discussion' in html
        # Zero voice selector clutter, zero fraction counters, zero newsroom credit boilerplate
        assert 'voice-select' not in html
        assert '1 / 1' not in html
        assert '1 / 5' not in html
        assert 'Reporting compiled and adapted' not in html

    audio_html = client.get('/audio').get_data(as_text=True)
    assert 'data-track="0"' in audio_html
    assert 'Play Latest' in audio_html
    assert '>All<' in audio_html
