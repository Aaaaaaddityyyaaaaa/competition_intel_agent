from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from .schema import SourceDoc

logger = logging.getLogger(__name__)


MAX_DOC_CHARS = 800


def _normalize_key(company: str) -> str:
    return company.strip().lower()


def load_news_docs(path: str | Path, company_key: str) -> list[SourceDoc]:
  
    
    path = Path(path)
    if not path.exists():
        logger.warning("News data file not found: %s", path)
        return []

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        logger.error("Could not parse news data file %s: %s", path, exc)
        return []

    target_key = _normalize_key(company_key)
    docs: list[SourceDoc] = []

    for company_block in data.get("companies", []):
        if _normalize_key(company_block.get("company", "")) != target_key:
            continue

        for i, article in enumerate(company_block.get("articles", [])):
            # Prefer the full scraped article text; fall back to the
            # RSS snippet/title if the article body wasn't retrievable
            # (article_text empty + error set, per the source format).
            text = (article.get("article_text") or "").strip()
            if not text:
                text = (article.get("title") or "").strip()
            if not text:
                continue  # nothing usable at all
            text = text[:MAX_DOC_CHARS]

            docs.append(
                SourceDoc(
                    id=f"news_{target_key}_{i}",
                    company=target_key,
                    platform="news",
                    text=text,
                    url=article.get("article_url") or article.get("url", ""),
                    title=article.get("title"),
                )
            )
        break  # found the matching company block, no need to keep scanning

    if not docs:
        logger.info("No usable news docs found for '%s' in %s", company_key, path)
    return docs


def load_trustpilot_docs(
    path: str | Path,
    company_key: str,
    company_domain: Optional[str] = None,
) -> list[SourceDoc]:
    """
    Load Trustpilot reviews for one company from a trustpilot_reviews.json
    -shaped file. See module docstring re: the per-review URL limitation -
    every review gets the same company-level page URL.
    """
    path = Path(path)
    if not path.exists():
        logger.warning("Trustpilot data file not found: %s", path)
        return []

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        logger.error("Could not parse Trustpilot data file %s: %s", path, exc)
        return []

    target_key = _normalize_key(company_key)
    docs: list[SourceDoc] = []

    page_url = f"https://www.trustpilot.com/review/{company_domain}" if company_domain else ""

    for company_block in data.get("companies", []):
        if _normalize_key(company_block.get("company", "")) != target_key:
            continue

        for i, review in enumerate(company_block.get("reviews", [])):
            review_text = (review.get("review") or "").strip()
            if not review_text:
                continue

            title = review.get("title", "")
            rating = review.get("rating", "")
            # Fold title + rating into the text so the LLM has full
            # context (a 1-star "holding deposit" title is itself
            # informative, not just the body).
            combined = f"{title}\n{rating}\n{review_text}".strip()
            combined = combined[:MAX_DOC_CHARS]

            docs.append(
                SourceDoc(
                    id=f"trustpilot_{target_key}_{i}",
                    company=target_key,
                    platform="trustpilot",
                    text=combined,
                    url=page_url,
                    title=title,
                )
            )
        break

    if not docs:
        logger.info("No usable Trustpilot docs found for '%s' in %s", company_key, path)
    return docs


def load_all_docs(
    news_path: str | Path,
    trustpilot_path: str | Path,
    company_key: str,
    company_domain: Optional[str] = None,
) -> list[SourceDoc]:
    """Convenience wrapper: load both sources for one company."""
    return (
        load_news_docs(news_path, company_key)
        + load_trustpilot_docs(trustpilot_path, company_key, company_domain)
    )
