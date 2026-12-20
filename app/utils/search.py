from app.extensions import db
from app.models.article import Article
from sqlalchemy import or_

def search_articles(query: str, limit: int = 20, offset: int = 0):
    """Basic search that works on both SQLite and PostgreSQL."""
    if not query or len(query.strip()) < 2:
        return [], 0
    
    query = query.strip()
    search_term = f'%{query}%'
    
    # Simple LIKE-based search (works on all databases)
    search_query = (
        Article.query
        .filter(Article.status == 'published')
        .filter(Article.published_at.isnot(None))
        .filter(
            or_(
                Article.title.ilike(search_term),
                Article.subtitle.ilike(search_term),
                Article.searchable_text.ilike(search_term),
                Article.ai_summary.ilike(search_term),
            )
        )
    )
    
    # Get total count
    total = search_query.count()
    
    # Order by recency
    results = (
        search_query
        .order_by(Article.published_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )
    
    return results, total

_RELATED_STOPWORDS = frozenset({
    'the', 'and', 'for', 'with', 'that', 'from', 'this', 'have', 'has', 'had', 'will',
    'into', 'over', 'after', 'amid', 'says', 'said', 'about', 'their', 'they', 'been',
    'were', 'what', 'when', 'where', 'which', 'while', 'over', 'more', 'than', 'also',
    'news', 'report', 'update', 'nigeria', 'nigerian', 'state', 'ahead', 'against', 'after',
})


def _story_keywords(article) -> set[str]:
    import re
    raw = f"{getattr(article, 'title', '') or ''} {getattr(article, 'subtitle', '') or ''}"
    tokens = re.findall(r"[a-zA-Z0-9]{3,}", raw.lower())
    return {t for t in tokens if t not in _RELATED_STOPWORDS}


def _story_tags(article) -> set[str]:
    tags = getattr(article, 'ai_tags', None) or []
    if not isinstance(tags, list):
        return set()
    return {str(t).strip().lower() for t in tags if str(t).strip()}


def get_smart_related_stories(article, limit: int = 6, exclude_ids=None):
    """
    Rank genuinely related stories using shared tags, shared headline/entity keywords,
    same news desk, and recency — strictly deduplicated and never returning self.
    """
    from datetime import datetime, timezone

    if not article:
        return []

    excluded = set(exclude_ids or [])
    excluded.add(article.id)

    pool = (
        Article.query
        .filter(Article.status == 'published')
        .filter(~Article.id.in_(excluded))
        .order_by(Article.published_at.desc(), Article.id.desc())
        .limit(90)
        .all()
    )
    if not pool:
        return []

    base_kw = _story_keywords(article)
    base_tags = _story_tags(article)
    now = datetime.now(timezone.utc)

    scored = []
    for cand in pool:
        score = 0.0
        if article.category_id and cand.category_id == article.category_id:
            score += 9.0

        cand_tags = _story_tags(cand)
        if base_tags and cand_tags:
            score += min(28.0, len(base_tags & cand_tags) * 14.0)

        cand_kw = _story_keywords(cand)
        if base_kw and cand_kw:
            score += min(36.0, len(base_kw & cand_kw) * 9.0)

        pub = cand.published_at or cand.created_at
        if pub:
            if pub.tzinfo is None:
                pub = pub.replace(tzinfo=timezone.utc)
            age_h = max(0.0, (now - pub).total_seconds() / 3600.0)
            if age_h <= 48:
                score += 6.0
            elif age_h <= 168:
                score += 3.0

        if cand.featured_image:
            score += 2.0

        ts = pub.timestamp() if pub else 0.0
        scored.append((score, ts, cand))

    scored.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return [row[2] for row in scored[:limit]]


def related_articles(article, limit=4):
    """Find topically related published articles."""
    return get_smart_related_stories(article, limit=limit)


def get_related_by_category(article, limit=4):
    """Get topically related articles preferring the same desk."""
    return get_smart_related_stories(article, limit=limit)


def get_related_by_tags(article, limit=4):
    """Get articles with similar tags & keywords."""
    return get_smart_related_stories(article, limit=limit)
