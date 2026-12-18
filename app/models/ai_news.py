from datetime import datetime, timezone
from app.extensions import db


DEFAULT_AI_SOURCES = [
    {
        'name': 'BBC News — Top Stories & World',
        'url': 'https://feeds.bbci.co.uk/news/world/rss.xml',
        'category_slug': 'world',
        'is_active': True,
        'is_default': True,
    },
    {
        'name': 'BBC News — Africa',
        'url': 'https://feeds.bbci.co.uk/news/world/africa/rss.xml',
        'category_slug': 'news',
        'is_active': True,
        'is_default': True,
    },
    {
        'name': 'BBC News — Business & Economy',
        'url': 'https://feeds.bbci.co.uk/news/business/rss.xml',
        'category_slug': 'business',
        'is_active': True,
        'is_default': True,
    },
    {
        'name': 'BBC News — Technology',
        'url': 'https://feeds.bbci.co.uk/news/technology/rss.xml',
        'category_slug': 'technology',
        'is_active': True,
        'is_default': True,
    },
    {
        'name': 'BBC News — Entertainment & Arts',
        'url': 'https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml',
        'category_slug': 'entertainment',
        'is_active': True,
        'is_default': True,
    },
]


class AISource(db.Model):
    __tablename__ = 'ai_sources'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    url = db.Column(db.String(500), nullable=False, unique=True)
    category_slug = db.Column(db.String(80), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_default = db.Column(db.Boolean, default=False, nullable=False)
    last_fetched_at = db.Column(db.DateTime(timezone=True), nullable=True)
    articles_generated = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    @classmethod
    def ensure_defaults(cls):
        """Seed permitted BBC News sources once if table is empty."""
        try:
            if cls.query.count() == 0:
                for item in DEFAULT_AI_SOURCES:
                    db.session.add(cls(**item))
                db.session.commit()
        except Exception:
            db.session.rollback()

    def __repr__(self):
        return f'<AISource {self.name}>'


class AIRunLog(db.Model):
    __tablename__ = 'ai_run_logs'

    id = db.Column(db.Integer, primary_key=True)
    source_name = db.Column(db.String(160), nullable=False)
    source_url = db.Column(db.String(600), nullable=False, index=True)
    article_id = db.Column(db.Integer, db.ForeignKey('articles.id', ondelete='SET NULL'), nullable=True)
    article_title = db.Column(db.String(300), nullable=True)
    status = db.Column(db.String(30), nullable=False, default='published')  # published | draft | skipped | error
    model_used = db.Column(db.String(120), nullable=True)
    media_found = db.Column(db.String(80), nullable=True)  # e.g. 'image + video', 'image', 'text'
    message = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)

    def __repr__(self):
        return f'<AIRunLog {self.status} {self.source_name}>'
