import io
import os
import pytest
from PIL import Image

from app import create_app
from app.extensions import db
from app.models.article import Article
from app.models.category import Category
from app.models.user import User


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv('DATABASE_URL', f'sqlite:///{tmp_path}/test.db')
    monkeypatch.delenv('R2_ACCESS_KEY_ID', raising=False)
    monkeypatch.delenv('R2_SECRET_ACCESS_KEY', raising=False)
    monkeypatch.delenv('R2_BUCKET_NAME', raising=False)

    application = create_app('development')
    application.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,
        SQLALCHEMY_DATABASE_URI=f'sqlite:///{tmp_path}/test.db',
        UPLOAD_FOLDER=str(tmp_path / 'uploads'),
    )
    os.makedirs(application.config['UPLOAD_FOLDER'], exist_ok=True)

    with application.app_context():
        db.create_all()
        admin = User(email='editor@psgglobalmedia.com', name='PSG Editor', role='admin', is_active=True, email_verified=True)
        admin.set_password('StrongPass123!')
        cat_news = Category(name='News', slug='news', description='Top news', color='#0B4FD9', sort_order=1)
        cat_pol = Category(name='Politics', slug='politics', description='Politics & governance', color='#1D4ED8', sort_order=2)
        db.session.add_all([admin, cat_news, cat_pol])
        db.session.flush()

        art = Article(
            title='PSG Global Media Launches Digital Broadcast Desk',
            subtitle='A new chapter for independent journalism and community storytelling.',
            content_type='news',
            content_blocks=[
                {'type': 'paragraph', 'content': 'PSG Global Media has officially launched its modern digital newsroom.'},
                {'type': 'heading', 'content': 'What Readers Can Expect'},
                {'type': 'paragraph', 'content': 'Faster breaking alerts, in-depth analysis, and mobile-first coverage.'},
            ],
            status='published',
            is_featured=True,
            is_editors_pick=True,
            author_id=admin.id,
            category_id=cat_news.id,
        )
        art.update_searchable_text()
        from datetime import datetime, timezone
        art.published_at = datetime.now(timezone.utc)
        db.session.add(art)
        db.session.commit()

    yield application


@pytest.fixture
def client(app):
    return app.test_client()


def test_public_pages_render(client):
    for path in ('/', '/category/news', '/search?q=Broadcast', '/auth/login', '/auth/register', '/about-us', '/contact', '/advertise', '/privacy-policy', '/terms-of-service', '/editorial-policy', '/corrections', '/robots.txt', '/sitemap.xml', '/llms.txt'):
        res = client.get(path)
        assert res.status_code == 200, f'Expected 200 for {path}, got {res.status_code}'


def test_homepage_contains_psg_branding(client):
    res = client.get('/')
    html = res.get_data(as_text=True)
    assert 'PSG Global Media' in html
    assert 'Giving Voice to the People' in html
    assert 'psg-theme.css' in html


def test_article_page_renders(client):
    res = client.get('/article/psg-global-media-launches-digital-broadcast-desk')
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert 'PSG Global Media Launches Digital Broadcast Desk' in html
    assert 'story-body' in html


def test_r2_helper_local_fallback_optimizes_to_webp(app):
    from werkzeug.datastructures import FileStorage
    from app.utils.r2_helper import upload_to_r2

    img_buf = io.BytesIO()
    Image.new('RGB', (800, 500), color=(7, 25, 68)).save(img_buf, format='PNG')
    img_buf.seek(0)
    fs = FileStorage(stream=img_buf, filename='sample.png', content_type='image/png')

    with app.app_context():
        res = upload_to_r2(fs, folder='news')
        assert res['storage'] == 'local'
        assert res['url'].startswith('/uploads/news/')
        assert res['format'] == 'webp'
        assert res['width'] == 800
        assert res['height'] == 500
