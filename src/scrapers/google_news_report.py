import logging
import json
import re
from pathlib import Path
from urllib.parse import quote_plus
from xml.etree import ElementTree

import requests
from bs4 import BeautifulSoup

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


NEWS_LIMIT = 15
HEADERS = {
    "User-Agent": "competitive-intel-agent/1.0 (news research; contact@example.com)"
}
LOGGER = logging.getLogger(__name__)


def get_google_news(company_name):
    """Return up to 15 Google News RSS items in the existing JSON-like shape."""
    rss_url = (
        "https://news.google.com/rss/search?q="
        f"{quote_plus(company_name)}&hl=en-US&gl=US&ceid=US:en"
    )
    LOGGER.info("Fetching Google News RSS for '%s'", company_name)
    response = requests.get(rss_url, headers=HEADERS, timeout=20)
    response.raise_for_status()
    root = ElementTree.fromstring(response.content)
    news_items = []

    for item in root.findall("./channel/item")[:NEWS_LIMIT]:
        title = item.findtext("title", default="")
        link = item.findtext("link", default="")
        published = item.findtext("pubDate", default="")
        outlet = item.findtext("source", default="")
        news_items.append({
            "source": "news",
            "platform": "google_news_rss",
            "company": company_name,
            "text": item.findtext("description", default=""),
            "url": link,
            "title": title,
            "created_utc": None,
            "score": None,
            "extra": {"published": published, "outlet": outlet},
        })
    LOGGER.info("Google News returned %d items for '%s'", len(news_items), company_name)
    return news_items


def extract_article_text(html):
    """Extract readable text from a publisher's HTML page."""
    soup = BeautifulSoup(html, "html.parser")
    for unwanted in soup(["script", "style", "nav", "header", "footer", "aside"]):
        unwanted.decompose()

    article = soup.find("article")
    paragraphs = (article or soup).find_all("p")
    return "\n".join(paragraph.get_text(" ", strip=True) for paragraph in paragraphs).strip()


def fetch_article(browser, url):
    """Render one Google News article link in Chromium and extract its text."""
    page = browser.new_page()
    try:
        try:
            response = page.goto(url, wait_until="commit")
        except Exception as error:
            
            if "ERR_ABORTED" not in str(error):
                raise
            response = None

        try:
            page.wait_for_url(re.compile(r"^https?://(?!news\.google\.com/)"),
                              wait_until="domcontentloaded", timeout=10_000)
        except Exception:
            if "news.google.com" in page.url:
                return url, "", "Google News did not redirect to the publisher page."

        page.wait_for_load_state("domcontentloaded", timeout=10_000)
        text = extract_article_text(page.content())
        LOGGER.info("Article status=%s url=%s chars=%d",
                    response.status if response else "no response", page.url, len(text))
        return page.url, text, "" if text else "No readable article text was found."
    except Exception as error:
        LOGGER.exception("Could not fetch article URL: %s", url)
        return url, "", f"Fetch failed: {error}"
    finally:
        page.close()


def main(company_names, output_path):
    """Get 15 Google News articles for each of one to five companies as JSON."""
    if not isinstance(company_names, list) or not 1 <= len(company_names) <= 5:
        raise ValueError("company_names must be a list containing one to five company names")
    if not all(isinstance(company, str) and company.strip() for company in company_names):
        raise ValueError("every company name must be a non-empty string")
    if len({company.casefold().strip() for company in company_names}) != len(company_names):
        raise ValueError("company_names must not contain duplicates")

    if sync_playwright is None:
        raise RuntimeError("Install Playwright first: pip install playwright; python -m playwright install chromium")

    result = {"source": "google_news_rss", "companies": []}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            for company_name in company_names:
                try:
                    news_items = get_google_news(company_name)
                except Exception:
                    LOGGER.exception("Could not get Google News RSS for '%s'", company_name)
                    result["companies"].append({"company": company_name, "article_count": 0, "articles": []})
                    continue

                for item in news_items:
                    final_url, content, error = fetch_article(browser, item["url"])
                    item["article_url"] = final_url
                    item["article_text"] = content
                    item["error"] = error
                result["companies"].append({
                    "company": company_name,
                    "article_count": len(news_items),
                    "articles": news_items,
                })
        finally:
            browser.close()

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    LOGGER.info("Saved Google News JSON for %d companies to %s", len(company_names), output)
    return result


