"""Tests for Original Audio/Video Podcasts and Mid-Roll Audio Ad Jingles (Upload & AI Generator)."""
import io
from datetime import datetime, timezone
from unittest.mock import patch

import pytest


@pytest.fixture()
def app(tmp_path, monkeypatch):
    db_file = tmp_path / 'test_psg_podcasts.db'
    upload_dir = tmp_path / 'uploads'
    monkeypatch.setenv('DATABASE_URL', f'sqlite:///{db_file}')
    monkeypatch.setenv('SECRET_KEY', 'test-secret-psg-pod')
    monkeypatch.setenv('R2_ACCESS_KEY_ID', '')
    monkeypatch.setenv('R2_SECRET_ACCESS_KEY', '')
    monkeypatch.setenv('R2_BUCKET_NAME', '')

    from app import create_app
    from app.extensions import db
    from app.models.article import Article
    from app.models.category import Category
    from app.models.user import User

    flask_app = create_app('development')
    flask_app.config['TESTING'] = True
    flask_app.config['WTF_CSRF_ENABLED'] = False
    flask_app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{db_file}'
    flask_app.config['UPLOAD_FOLDER'] = str(upload_dir)

    with flask_app.app_context():
        db.drop_all()
        db.create_all()

        admin = User(email='admin@psgglobalmedia.com.ng', name='PSG Editor', role='admin', is_active=True, email_verified=True)
        admin.set_password('AdminPass123!')
        cat = Category(name='Business', slug='business', description='Markets', color='#111111', is_active=True)
        db.session.add_all([admin, cat])
        db.session.commit()

        art = Article(
            title='Central Bank Launches Instant Settlement Upgrade',
            slug='cbn-instant-settlement-upgrade',
            subtitle='Banks prepare for faster regional clearing.',
            content_type='news',
            content_blocks=[
                {'type': 'paragraph', 'content': 'The Central Bank announced a sweeping settlement upgrade designed to speed up cross-border transfers and cut fees for Nigerian businesses.'},
                {'type': 'paragraph', 'content': 'Industry executives welcomed the move, noting that real-time clearing will boost trade volumes across West Africa.'},
            ],
            status='published',
            published_at=datetime.now(timezone.utc),
            author_id=admin.id,
            category_id=cat.id,
        )
        db.session.add(art)
        db.session.commit()

    return flask_app


def _login_admin(client):
    from app.models.user import User
    with client.application.app_context():
        admin = User.query.filter_by(email='admin@psgglobalmedia.com.ng').first()
        uid = str(admin.id)
    with client.session_transaction() as sess:
        sess['_user_id'] = uid
        sess['_fresh'] = True


def _make_valid_test_mp3(duration_sec: float = 1.2) -> bytes:
    """Synthesize a real short stereo MP3 using our own broadcast chime + lameenc."""
    from app.utils.audio_jingles import synthesize_broadcast_chime_pcm
    import lameenc

    pcm = synthesize_broadcast_chime_pcm(ascending=True) * 3
    enc = lameenc.Encoder()
    enc.set_bit_rate(64)
    enc.set_in_sample_rate(24000)
    enc.set_channels(2)
    enc.set_quality(7)
    return bytes(enc.encode(pcm) + enc.flush())


def test_original_audio_and_video_podcasts_end_to_end(app):
    client = app.test_client()
    _login_admin(client)

    # Admin Studio renders cleanly
    r_studio = client.get('/admin/podcasts')
    assert r_studio.status_code == 200
    assert 'Original Audio &amp; Video Podcasts' in r_studio.get_data(as_text=True)
    assert 'Mid-Roll Audio Ad Jingles' in r_studio.get_data(as_text=True)

    # Upload an audio podcast file via server fallback
    sample_mp3 = _make_valid_test_mp3()
    r_up = client.post(
        '/admin/podcasts/upload-file',
        data={'kind': 'audio', 'file': (io.BytesIO(sample_mp3), 'studio-show.mp3')},
        content_type='multipart/form-data',
    )
    assert r_up.status_code == 200
    up_j = r_up.get_json()
    assert up_j['ok'] is True
    assert up_j['url'].startswith('/uploads/')
    assert up_j['duration_seconds'] > 0.5

    # Save Original Audio Podcast linked to article #1
    r_ep1 = client.post('/admin/podcasts/episodes/save', json={
        'title': 'PSG Weekly Business Roundtable',
        'show_name': 'PSG Originals',
        'host_names': 'Ada & Tunde',
        'media_type': 'audio',
        'media_url': up_j['url'],
        'duration_seconds': 640,
        'article_id': 1,
        'status': 'published',
        'is_featured': '1',
    })
    assert r_ep1.status_code == 200
    ep1 = r_ep1.get_json()['episode']
    assert ep1['media_type'] == 'audio'
    assert ep1['slug'] == 'psg-weekly-business-roundtable'

    # Save Original Video Podcast with YouTube URL normalization
    r_ep2 = client.post('/admin/podcasts/episodes/save', json={
        'title': 'Inside Lagos Markets Video Special',
        'media_type': 'video',
        'media_url': 'https://youtu.be/dQw4w9WgXcQ',
        'status': 'published',
    })
    assert r_ep2.status_code == 200
    ep2 = r_ep2.get_json()['episode']
    assert ep2['media_type'] == 'video'
    assert 'youtube-nocookie.com/embed/dQw4w9WgXcQ' in ep2['embed_url']

    # Public /audio hub shows BOTH Original Audio & Video Podcasts
    r_hub = client.get('/audio')
    assert r_hub.status_code == 200
    hub_html = r_hub.get_data(as_text=True)
    assert 'Original Audio &amp; Video Podcasts' in hub_html
    assert 'PSG Weekly Business Roundtable' in hub_html
    assert 'Inside Lagos Markets Video Special' in hub_html

    # Standalone /podcast/<slug> page renders cleanly for video & audio
    r_pd = client.get(f"/podcast/{ep2['slug']}")
    assert r_pd.status_code == 200
    assert 'youtube-nocookie.com/embed/dQw4w9WgXcQ' in r_pd.get_data(as_text=True)

    # Linked article embeds the newsroom's original podcast alongside AI player
    r_art = client.get('/article/cbn-instant-settlement-upgrade')
    assert r_art.status_code == 200
    art_html = r_art.get_data(as_text=True)
    assert 'PSG Weekly Business Roundtable' in art_html
    assert 'Original Podcast' in art_html

    # Public JSON feed & play counter
    r_api = client.get('/api/podcasts')
    assert r_api.status_code == 200
    assert r_api.get_json()['count'] == 2

    r_play = client.post(f"/api/podcasts/{ep1['id']}/play")
    assert r_play.status_code == 204


def test_jingle_upload_ai_generation_and_midroll_blending(app):
    from app.utils.audio_jingles import (
        build_midroll_break_turns,
        decode_audio_to_studio_pcm,
        pick_midroll_jingle,
        synthesize_broadcast_chime_pcm,
        synthesize_music_bed_pcm,
    )
    from app.utils.audio_narrator import _master_podcast_stereo_mp3, select_podcast_duo

    client = app.test_client()
    _login_admin(client)

    # 1. Verify synthesized studio chime & music bed produce real stereo PCM
    chime_in = synthesize_broadcast_chime_pcm(ascending=True)
    bed = synthesize_music_bed_pcm(3.0, style='upbeat_radio')
    assert len(chime_in) > 20000
    assert len(bed) > 100000

    # 2. Verify AI Jingle Generator endpoint (mocking Edge TTS turn with valid stereo MP3)
    sample_mp3 = _make_valid_test_mp3()

    async def _fake_synth_turn(*args, **kwargs):
        return sample_mp3, 1.2

    with patch('app.utils.audio_narrator._synth_one_turn', side_effect=_fake_synth_turn), \
         patch('app.utils.audio_jingles.generate_ai_jingle_script', return_value={
             'turns': [{'speaker': 'A', 'text': 'Fast transfers with Zenith Pay!'}],
             'script_text': 'Fast transfers with Zenith Pay!',
             'lead_in_cue': "Let's take a quick break to hear from Zenith Pay.",
             'return_cue': 'Welcome back to PSG Global Media!',
         }):
        r_gen = client.post('/admin/podcasts/jingles/generate', json={
            'sponsor_name': 'Zenith Pay',
            'brief': 'Zero-fee instant transfers across Nigeria.',
            'cta': 'Download Zenith Pay today.',
            'style_preset': 'upbeat_radio',
            'duration_seconds': 15,
            'music_bed': '1',
        })
        assert r_gen.status_code == 200
        gj = r_gen.get_json()
        assert gj['ok'] is True
        assert gj['audio_url'].startswith('/uploads/')
        assert gj['duration_seconds'] > 1.0

    # 3. Save & activate the AI-generated jingle
    r_save = client.post('/admin/podcasts/jingles/save', json={
        'title': 'Zenith Pay Mid-Roll Spot',
        'sponsor_name': 'Zenith Pay',
        'mode': 'ai_generated',
        'audio_url': gj['audio_url'],
        'duration_seconds': gj['duration_seconds'],
        'script_text': gj['script_text'],
        'lead_in_cue': gj['lead_in_cue'],
        'return_cue': gj['return_cue'],
        'placement': 'both',
        'is_active': '1',
    })
    assert r_save.status_code == 200
    saved_j = r_save.get_json()['jingle']
    assert saved_j['is_active'] is True

    # 4. Verify mid-roll picker + seamless stereo mastering blend with presenter cues
    with app.app_context():
        picked = pick_midroll_jingle(placement='article', category_slug='business', seed_key='art:1')
        assert picked is not None
        assert picked['sponsor_name'] == 'Zenith Pay'

        duo = select_podcast_duo()
        lead_t, ret_t = build_midroll_break_turns(picked, duo, site_name='PSG Global Media', break_speaker='A')
        assert 'Zenith Pay' in lead_t['text']
        assert lead_t.get('_jingle_lead_in') is True
        assert ret_t.get('_jingle_return') is True

        jingle_pcm, j_dur = decode_audio_to_studio_pcm(sample_mp3)
        assert j_dur > 0.5

        base_turns = [
            {'speaker': 'A', 'text': 'Opening line one.'},
            {'speaker': 'B', 'text': 'Opening line two.'},
            {'speaker': 'A', 'text': 'Middle discussion.'},
            lead_t,
            ret_t,
            {'speaker': 'B', 'text': 'Closing takeaway.'},
        ]
        chunks = [sample_mp3 for _ in base_turns]
        no_ad = _master_podcast_stereo_mp3(chunks, base_turns, intro_boundary_idx=1)
        with_ad = _master_podcast_stereo_mp3(
            chunks, base_turns, intro_boundary_idx=1, midroll_insert={'after_idx': 3, 'pcm': jingle_pcm}
        )
        assert no_ad is not None and with_ad is not None
        assert with_ad[1] > no_ad[1] + 1.0  # Blended mid-roll adds chime + jingle + return chime cleanly!
