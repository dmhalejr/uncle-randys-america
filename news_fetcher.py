"""
Fetch real news from RSS feeds.
Apify connector is used to scrape article summaries for the top stories
when RSS descriptions are too thin.
"""
import re
import xml.etree.ElementTree as ET
import httpx
from config import NEWS_MAX_ITEMS

RSS_FEEDS = [
    "https://theonion.com/feed/",                    # The Onion (Randy has no idea)
    "https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml",  # NYT Technology
    "https://feeds.npr.org/1001/rss.xml",            # NPR Top Stories
    "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml",
    "http://feeds.bbci.co.uk/news/rss.xml",          # BBC News
    "https://feeds.a.dj.com/rss/RSSWorldNews.xml",   # Wall Street Journal
]

NS = {
    "media": "http://search.yahoo.com/mrss/",
    "dc": "http://purl.org/dc/elements/1.1/",
    "content": "http://purl.org/rss/1.0/modules/content/",
}


def _parse_feed(xml_text: str, source: str) -> list[dict]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    items = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        if not title:
            continue
        desc = (item.findtext("description") or "").strip()
        desc = re.sub(r"<[^>]+>", "", desc)[:400]
        url = (item.findtext("link") or "").strip()
        items.append({"title": title, "description": desc, "url": url, "source": source})
    return items


_MAX_PER_FEED = 3  # cap per source so all feeds contribute


def fetch_top_news() -> list[dict]:
    all_stories: list[dict] = []
    seen: set[str] = set()

    for feed_url in RSS_FEEDS:
        try:
            r = httpx.get(feed_url, timeout=15, follow_redirects=True,
                          headers={"User-Agent": "Uncle Randy's America/1.0 (news aggregator)"})
            r.raise_for_status()
            source = feed_url.split("/")[2].replace("feeds.", "").replace("rss.", "")
            added = 0
            for story in _parse_feed(r.text, source):
                if added >= _MAX_PER_FEED:
                    break
                if story["title"] not in seen:
                    seen.add(story["title"])
                    all_stories.append(story)
                    added += 1
        except Exception:
            pass  # Skip broken feeds silently

    return all_stories[:NEWS_MAX_ITEMS]
