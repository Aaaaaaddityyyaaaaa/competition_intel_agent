from __future__ import annotations

import logging

from src.state import GraphState
from src.scrapers.google_news_report import main as fetch_news
from src.scrapers.trustpilot_selenium import main as fetch_trustpilot

logger = logging.getLogger(__name__)


def run_scrapers_node(state: GraphState) -> dict:
    company_names = [state.target_company_name] + [
        c.name for c in state.competitors if not c.is_duplicate
    ]

    logger.info("Fetching fresh source data for: %s", company_names)

    if not (1 <= len(company_names) <= 5):
        logger.warning(
            "Company set has %d entries, but the scrapers only support 1-5 "
            "per call - skipping both scraper calls this run. Existing data "
            "in %s / %s (if any) will be used as-is, or grounding will find "
            "nothing and skip extraction gracefully. Consider capping "
            "competitors to 4 (1 target + 4 = 5) or loosening the scrapers' "
            "own limit if you need more.",
            len(company_names), state.news_data_path, state.trustpilot_data_path,
        )
        return {}

    try:
        fetch_news(company_names, state.news_data_path)
    except Exception:
        logger.exception(
            "Google News scraping failed - grounding will find no news docs this run"
        )

    try:
        fetch_trustpilot(company_names, state.trustpilot_data_path)
    except Exception:
        logger.exception(
            "Trustpilot scraping failed - grounding will find no Trustpilot docs this run"
        )

    return {}
