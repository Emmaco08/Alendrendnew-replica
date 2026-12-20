from datetime import datetime, timedelta, timezone
import os
import re
import time

import pytest


@pytest.fixture
def bbc_app(tmp_path, monkeypatch):
    db_file = tmp_path / "bbc_nav_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("FLASK_ENV", "testing")
    monkeypatch.setenv("SECRET_KEY", "test-secret-bbc-nav")
    monkeypatch.delenv("R2_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("R2_BUCKET_NAME", raising=False)

    from app import create_app
    from app.extensions import db
    from app.models.article import Article
    from app.models.category import Category
    from app.models.user import User

    app = create_app("testing")
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False

    with app.app_context():
        db.create_all()
        author = User(email="editor@psgglobalmedia.com.ng", name="PSG Editor", role="admin", is_active=True, email_verified=True)
        author.set_password("StrongPass123!")
        db.session.add(author)

        cats = [
            Category(name="News", slug="news", sort_order=1, is_active=True),
            Category(name="Business", slug="business", sort_order=2, is_active=True),
            Category(name="Technology", slug="technology", sort_order=3, is_active=True),
            Category(name="Sports", slug="sports", sort_order=4, is_active=True),
            Category(name="Africa", slug="africa", sort_order=5, is_active=True),
            Category(name="Videos", slug="videos", sort_order=6, is_active=True),
        ]
        db.session.add_all(cats)
        db.session.flush()
        cat_by_slug = {c.slug: c for c in cats}

        now = datetime.now(timezone.utc)
        sample_articles = [
            Article(
                title="Central Bank unveils bold naira liquidity policy as markets rally",
                slug="cbn-naira-liquidity-rally",
                subtitle="The CBN announced sweeping market measures across Lagos and Abuja.",
                content_blocks=[{"type": "paragraph", "content": "The Central Bank of Nigeria announced sweeping liquidity reforms for commercial banks and foreign exchange markets today."}],
                featured_image="https://cdn.example.com/cbn.jpg",
                status="published",
                is_breaking=True,
                is_featured=True,
                breaking_until=now + timedelta(hours=5),
                published_at=now - timedelta(minutes=25),
                author_id=author.id,
                category_id=cat_by_slug["business"].id,
            ),
            Article(
                title="New AI model accelerates medical diagnostics across African hospitals",
                slug="ai-model-medical-diagnostics-africa",
                subtitle="Artificial intelligence researchers roll out rapid clinical screening.",
                content_blocks=[{"type": "paragraph", "content": "Artificial intelligence labs partnered with Nigerian and Kenyan clinics to launch faster diagnostic tools."}],
                featured_image="https://cdn.example.com/ai-med.jpg",
                status="published",
                is_featured=True,
                published_at=now - timedelta(hours=1),
                author_id=author.id,
                category_id=cat_by_slug["technology"].id,
            ),
            Article(
                title="Watch: Inside Lagos port expansion driving West African trade",
                slug="watch-lagos-port-expansion-trade",
                subtitle="Broadcast report from Nigeria's busiest maritime corridor.",
                content_blocks=[
                    {"type": "paragraph", "content": "Container throughput at Lagos deep-sea terminals surged following automated customs upgrades."},
                    {"type": "video", "url": "https://cdn.example.com/video/port-report.mp4", "caption": "Broadcast report"},
                ],
                featured_image="https://cdn.example.com/port.jpg",
                status="published",
                published_at=now - timedelta(hours=18),
                author_id=author.id,
                category_id=cat_by_slug["videos"].id,
            ),
            Article(
                title="Watch: African fintech founders debate next wave of cross-border payments",
                slug="watch-african-fintech-founders-payments",
                subtitle="Studio panel examines instant naira and regional settlement rails.",
                content_blocks=[
                    {"type": "paragraph", "content": "Founders in Lagos and Nairobi spoke on mobile money interoperability."},
                    {"type": "video", "url": "https://cdn.example.com/video/fintech.mp4", "caption": "Broadcast video"},
                ],
                featured_image="https://cdn.example.com/fintech.jpg",
                status="published",
                published_at=now - timedelta(hours=19),
                author_id=author.id,
                category_id=cat_by_slug["videos"].id,
            ),
            Article(
                title="Super Eagles prepare for crucial Lagos qualifier under floodlights",
                slug="super-eagles-lagos-qualifier",
                subtitle="Nigeria's football squad completes final training ahead of matchday.",
                content_blocks=[{"type": "paragraph", "content": "The Super Eagles completed tactical drills ahead of their AFCON qualifying fixture."}],
                featured_image="https://cdn.example.com/eagles.jpg",
                status="published",
                published_at=now - timedelta(hours=2),
                author_id=author.id,
                category_id=cat_by_slug["sports"].id,
            ),
        ]
        # Add extra stories so hero + right rail + latest + spotlight + watch band are all populated without overlap
        for idx in range(1, 27):
            sample_articles.append(
                Article(
                    title=f"Nigerian economic update {idx}: businesses react to fresh CBN policy",
                    slug=f"nigerian-economic-update-{idx}",
                    subtitle="Markets and manufacturers assess quarterly inflation figures.",
                    content_blocks=[{"type": "paragraph", "content": f"Analysts in Lagos reviewed CBN interest rates, naira stability, and Africa growth data in report {idx}."}],
                    featured_image=f"https://cdn.example.com/econ-{idx}.jpg",
                    status="published",
                    published_at=now - timedelta(hours=2 + idx * 0.4),
                    author_id=author.id,
                    category_id=cat_by_slug["business" if idx % 2 == 0 else "news"].id,
                )
            )

        for art in sample_articles:
            art.update_searchable_text()
            db.session.add(art)
        db.session.commit()

    yield app


def test_category_page_has_only_section_subtopics_no_double_navbar(bbc_app):
    client = bbc_app.test_client()
    resp = client.get("/category/business")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    m = re.search(r'<nav class="bbc-sec-subnav"[^>]*>(.*?)</nav>', html, re.S)
    assert m, "Expected .bbc-sec-subnav on /category/business"
    subnav_html = m.group(1)

    assert "All Business" in subnav_html
    assert "Nigerian Economy &amp; CBN" in subnav_html or "Nigerian Economy & CBN" in subnav_html
    assert "/topic/nigerian-economy-cbn" in subnav_html
    assert "/topic/global-markets" in subnav_html
    # Must NOT duplicate unrelated top-level categories from the primary navbar!
    assert "/category/sports" not in subnav_html
    assert "/category/videos" not in subnav_html


def test_topic_page_renders_bbc_category_front_with_zero_search_box(bbc_app):
    client = bbc_app.test_client()
    for topic_slug, expected_title in [
        ("ai-and-future-tech", "AI &amp; Future Tech"),
        ("nigerian-economy-cbn", "Nigerian Economy &amp; CBN"),
    ]:
        resp = client.get(f"/topic/{topic_slug}")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)

        assert re.search(rf"<h1[^>]*>\s*{re.escape(expected_title)}\s*</h1>", html, re.S)
        assert "bbc-topic-eyebrow" in html
        # Topic page main body must NEVER render a search form or search input box!
        main_section = html.split("<main", 1)[1].split("</main>", 1)[0]
        assert 'action="/search"' not in main_section
        assert 'name="q"' not in main_section


def test_menu_drawer_uses_topic_fronts_not_search_urls(bbc_app):
    client = bbc_app.test_client()
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    drawer_m = re.search(r'<nav class="bbc-drawer-nav"[^>]*>(.*?)</nav>', html, re.S)
    assert drawer_m
    drawer_nav = drawer_m.group(1)
    assert "/topic/nigerian-economy-cbn" in drawer_nav
    assert "/topic/ai-and-future-tech" in drawer_nav
    assert "/search?q=" not in drawer_nav


def test_homepage_shows_breaking_badge_explore_topics_watch_band_and_desktop_thumbs(bbc_app):
    client = bbc_app.test_client()
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    # Red BREAKING rectangle badge active on fresh breaking hero lead; ZERO "Live" badges
    assert 'class="bbc-breaking-badge">Breaking</span>' in html
    assert "ed-live-tag" not in html
    # Explore Topics quick-jump strip + Watch video showcase band
    assert "ed-topics-bar" in html
    assert "/topic/nigerian-economy-cbn" in html
    assert "ed-watch-band" in html
    assert "All Videos" in html
    # Right rail thumbnails exist in Latest tab
    assert "ed-wire-thumb" in html

    # Verify edition.css does NOT hide .ed-wire-thumb on desktop
    css_path = os.path.join(bbc_app.root_path, "static", "css", "edition.css")
    with open(css_path, "r", encoding="utf-8") as fh:
        css_text = fh.read()
    assert ".ed-bbc-grid .ed-wire-thumb {display:none}" not in css_text
    assert ".bbc-breaking-badge" in css_text


def test_desk_ai_flagship_lead_consensus_and_auto_rotation(bbc_app):
    from app.extensions import db
    from app.models.article import Article
    from app.utils.ai_newsroom import (
        _annotate_flagship_lead_signals,
        _resolve_placement,
        _rotate_center_lead,
        _score_candidate_priority,
    )

    now_ts = time.time()
    candidates = [
        {
            "title": "President Tinubu approves emergency national electricity grid overhaul",
            "source_name": "BBC News — Africa",
            "feed_rank": 0,
            "published_ts": now_ts - 1800,
            "image": "https://cdn.example.com/1.jpg",
        },
        {
            "title": "Tinubu approves emergency national electricity grid overhaul in Abuja",
            "source_name": "Channels TV Nigeria",
            "feed_rank": 0,
            "published_ts": now_ts - 1200,
            "image": "https://cdn.example.com/2.jpg",
        },
        {
            "title": "Weekend fashion roundup and lifestyle gossip tips",
            "source_name": "NotJustOk",
            "feed_rank": 5,
            "published_ts": now_ts - 3600,
            "image": "",
        },
    ]

    _annotate_flagship_lead_signals(candidates, now_ts=now_ts)
    assert candidates[0]["consensus_count"] == 2
    assert candidates[0]["is_flagship_lead"] is True
    assert candidates[2]["is_flagship_lead"] is False

    top_score = _score_candidate_priority(candidates[0], now_ts=now_ts)
    fluff_score = _score_candidate_priority(candidates[2], now_ts=now_ts)
    assert top_score > fluff_score + 60

    # Cross-outlet consensus promotes cleanly to breaking!
    tier, score, is_feat, _ed, is_brk, brk_until = _resolve_placement(
        {"title": candidates[0]["title"], "importance_score": 78, "placement": "hero_lead"},
        {"ai_smart_placement": "1"},
        published_ts=now_ts - 1800,
        has_image=True,
        is_flagship_lead=True,
        consensus_count=2,
    )
    assert tier == "breaking"
    assert is_brk is True
    assert is_feat is True
    assert score >= 90
    assert brk_until is not None

    # Automatic Center Lead rotation steps down >3h-old breaking story to is_featured=True
    with bbc_app.app_context():
        old_lead = Article.query.filter_by(slug="cbn-naira-liquidity-rally").first()
        old_lead.published_at = datetime.now(timezone.utc) - timedelta(hours=4)
        db.session.commit()

        new_lead = Article.query.filter_by(slug="ai-model-medical-diagnostics-africa").first()
        rotated = _rotate_center_lead(new_lead.id, "hero_lead")
        db.session.commit()
        assert rotated == 1

        refreshed = db.session.get(Article, old_lead.id)
        assert refreshed.is_breaking is False
        assert refreshed.is_featured is True
