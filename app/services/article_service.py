from datetime import datetime, timezone
from app.extensions import db

def _make_aware(dt):
    """Convert naive datetime to UTC-aware datetime."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt

def publish_article(article, user):
    """Publish an article — set status, timestamps."""
    now = datetime.now(timezone.utc)
    
    article.status = 'published'
    article.publish_at = None
    article.published_at = now

    # Create revision
    revision = article.create_revision(user.id, 'Published')
    db.session.add(revision)
    db.session.commit()
    
    return article

def unpublish_article(article):
    """Unpublish an article."""
    article.status = 'draft'
    article.published_at = None
    db.session.commit()
    return article

def schedule_article(article, publish_at):
    """Schedule article for future publishing."""
    # Keep old 'ready' rows on hold until the editor explicitly reschedules.
    article.status = 'scheduled'
    article.published_at = None
    article.publish_at = _make_aware(publish_at)
    db.session.commit()
    return article

def release_due_articles():
    from app.models.article import Article

    now = datetime.now(timezone.utc)
    due = Article.query.filter(Article.status == 'scheduled', Article.publish_at <= now)
    if due.with_entities(Article.id).first():
        due.update({Article.status: 'published', Article.published_at: Article.publish_at,
                    Article.publish_at: None, Article.updated_at: now}, synchronize_session=False)
        db.session.commit()
