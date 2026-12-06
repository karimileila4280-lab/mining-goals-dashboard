"""Read headlines from public publisher RSS feeds."""
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from html import escape
from urllib.parse import urlsplit
from xml.etree import ElementTree

from http_client import get

FEEDS = {
    "فدرال رزرو": "https://www.federalreserve.gov/feeds/press_monetary.xml",
    "اداره اطلاعات انرژی آمریکا": "https://www.eia.gov/rss/todayinenergy.xml",
}

def read_feed(url):
    root = ElementTree.fromstring(get(url, headers={"User-Agent": "Mozilla/5.0 IndustryMiningGoals"}, timeout=8).raw)
    result = []
    for row in root.findall("./channel/item")[:5]:
        link = (row.findtext("link") or "").strip()
        title = (row.findtext("title") or "").strip()
        if not title or urlsplit(link).scheme != "https" or urlsplit(link).hostname != urlsplit(url).hostname:
            continue
        date = row.findtext("pubDate") or ""
        try:
            published = parsedate_to_datetime(date).isoformat(timespec="minutes")
        except (ValueError, TypeError):
            published = date
        result.append((title, link, published))
    return result

def render_feed(source, url):
    try:
        items = read_feed(url)
    except (OSError, ValueError, ElementTree.ParseError):
        items = []
    rows = "".join(f'<li><a href="{escape(link)}" target="_blank" rel="noopener noreferrer">{escape(title)}</a>'
                   f' <small dir="ltr">{escape(published)}</small></li>'
                   for title, link, published in items)
    content = f"<ul>{rows}</ul>" if rows else '<p>خبر تازه از این منبع دریافت نشد.</p>'
    return f'<div class="box"><h3>{escape(source)}</h3>{content}</div>'

def render_news():
    with ThreadPoolExecutor(max_workers=len(FEEDS)) as pool:
        jobs = [pool.submit(render_feed, label, url) for label, url in FEEDS.items()]
        return "".join(job.result() for job in jobs)
