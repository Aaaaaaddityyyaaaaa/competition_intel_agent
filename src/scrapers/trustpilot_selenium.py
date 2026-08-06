import json
import logging
from pathlib import Path

from bs4 import BeautifulSoup
from seleniumbase import SB


LOGGER = logging.getLogger(__name__)


def extract_reviews(html):
    """Extract public review cards from rendered Trustpilot HTML."""
    soup = BeautifulSoup(html, "html.parser")
    reviews = []
    for card in soup.select("article[data-service-review-card-paper]"):
        title = card.select_one("[data-service-review-title-typography]")
        text = card.select_one("[data-service-review-text-typography]")
        rating = card.select_one("img[alt*='Rated']")
        review_text = text.get_text(" ", strip=True) if text else ""
        if review_text:
            reviews.append({
                "title": title.get_text(" ", strip=True) if title else "",
                "rating": rating.get("alt", "") if rating else "",
                "review": review_text,
            })
    return reviews


def search_company(sb, company_name):
    """Search Trustpilot's public site and open the first company result."""
    sb.goto("https://www.trustpilot.com/")
    sb.wait_for_ready_state_complete()
    sb.wait_for_element_visible('input[name="query"][data-home-search-input="true"]', timeout=10)
    sb.sleep(1)
    sb.type('input[name="query"][data-home-search-input="true"]', company_name + "\n")

    sb.wait_for_ready_state_complete()
    business_card = 'a[name="business-unit-card"][data-business-unit-card-link="true"]'
    sb.wait_for_element_visible(business_card, timeout=30)
    sb.click(business_card)
    sb.wait_for_ready_state_complete()
    return sb.get_current_url()


def scrape_reviews(company_name):
    """Load one public Trustpilot company page in a standard browser session."""
    try:
        with SB(uc = True , test=True, ad_block=True ,headless=True) as sb:
            LOGGER.info("Searching Trustpilot for '%s'", company_name)
            sb.activate_cdp_mode()
            company_url = search_company(sb, company_name)
            LOGGER.info("Opened Trustpilot result: %s", company_url)
            sb.sleep(1)
            sb.click_if_visible('button[aria-label="Dismiss"]', timeout=2)
            sb.sleep(0.5)
            html = sb.get_page_source()
            if "Verifying your connection" in html:
                LOGGER.warning("Trustpilot verification page shown for '%s'", company_name)
                return []
            reviews = extract_reviews(html)
            LOGGER.info("Extracted %d Trustpilot reviews for '%s'", len(reviews), company_name)
            return reviews
    except Exception:
        LOGGER.exception("Trustpilot SeleniumBase scrape failed for '%s'", company_name)
        return []


def main(company_names, output_path):
    """Scrape reviews for one to five companies and save/return JSON data."""
    if not isinstance(company_names, list) or not 1 <= len(company_names) <= 5:
        raise ValueError("company_names must be a list containing one to five company names")

    result = {"source": "trustpilot", "companies": []}
    for company_name in company_names:
        reviews = scrape_reviews(company_name)
        if(reviews != None):
            result["companies"].append({
            "company": company_name,
            "review_count": len(reviews),
            "reviews": reviews,
            })

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    LOGGER.info("Saved Trustpilot JSON for %d companies to %s", len(company_names), path)
    return result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    main(["pipedrive" , "Salesforce"], "data/trustpilot_reviews.json")
