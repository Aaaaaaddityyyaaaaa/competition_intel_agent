"""
The assignment's three required tests, consolidated into one file:

    "Tests (minimum 3):
     - Unreachable, blocked, or empty source handling
     - Deduplication of the same claim/complaint appearing across
       multiple sources
     - Preservation of conflicting viewpoints about the same company"

Each test below maps directly to one of these three.
"""
from unittest.mock import patch

from src.scrapers.google_news_report import main as fetch_news
from src.grounding.schema import Claim
from src.dedup_cluster.dedupe_claims import dedupe_claims


# --- Required test 1: unreachable/blocked/empty source handling ---

@patch("src.scrapers.google_news_report.get_google_news")
def test_blocked_source_is_skipped_gracefully_not_crashed(mock_get_news):
    """
    Simulates one company's news source being blocked/unreachable while
    others succeed. The pipeline must log and skip that company - not
    crash the whole run - per the assignment's required behavior:
    "Skip sources that are empty, unreachable, blocked, or rate-limited
    - log the skip, do not crash or fabricate a substitute."
    """
    def side_effect(company_name):
        if company_name == "BlockedCo":
            raise ConnectionError("simulated: source unreachable")
        return [{
            "source": "news", "platform": "google_news_rss", "company": company_name,
            "text": "ok", "url": "https://x.com", "title": "t",
            "created_utc": None, "score": None, "extra": {},
        }]

    mock_get_news.side_effect = side_effect

    result = fetch_news(["WorkingCo", "BlockedCo"], "/tmp/test_news_output.json")

    by_company = {c["company"]: c for c in result["companies"]}
    assert by_company["WorkingCo"]["article_count"] == 1
    assert by_company["BlockedCo"]["article_count"] == 0  # skipped, not crashed
    assert by_company["BlockedCo"]["articles"] == []


# --- Required test 2: dedup of the same claim across multiple sources ---

def test_same_claim_from_multiple_sources_is_deduplicated():
    """
    The same underlying complaint appearing in two different source
    documents (e.g. a news article and a Trustpilot review) must be
    merged into one claim with both sources attached - not listed
    twice as if they were separate findings.
    """
    claims = [
        Claim(company="AWS", dimension="support", statement="Customer support response times are slow",
              quote="q1", source_doc_id="doc_1", source_url="https://a.com",
              platform="news", sentiment="negative"),
        Claim(company="AWS", dimension="support", statement="Support response times are slow",
              quote="q2", source_doc_id="doc_2", source_url="https://b.com",
              platform="trustpilot", sentiment="negative"),
    ]
    deduped = dedupe_claims(claims)

    assert len(deduped) == 1
    assert deduped[0].merged_count == 2
    source_urls = {s["source_url"] for s in deduped[0].sources}
    assert source_urls == {"https://a.com", "https://b.com"}


# --- Required test 3: preservation of conflicting viewpoints ---

def test_conflicting_opinions_about_same_company_are_both_preserved():
    """
    When some sources praise a company on a topic and others criticize
    it on the same topic, both viewpoints must survive with their own
    attribution - never resolved/collapsed into a single blended answer.
    """
    claims = [
        Claim(company="AWS", dimension="pricing", statement="Users praise the flexible pricing model",
              quote="q1", source_doc_id="doc_1", source_url="https://a.com",
              platform="news", sentiment="positive"),
        Claim(company="AWS", dimension="pricing", statement="Users criticize the confusing pricing model",
              quote="q2", source_doc_id="doc_2", source_url="https://b.com",
              platform="trustpilot", sentiment="negative"),
    ]
    deduped = dedupe_claims(claims)

    assert len(deduped) == 2
    sentiments = {c.sentiment for c in deduped}
    assert sentiments == {"positive", "negative"}