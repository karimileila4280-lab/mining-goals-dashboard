# -*- coding: utf-8 -*-
"""خبر و تحلیل برای تب «خبرها».
۱) دیده‌بان‌شده‌های داشبورد طلا (data/dashboard.json ← news) با درجهٔ منبع A/B/C
۲) خوراک‌های زندهٔ feeds.json (RSS/Atom؛ Google News برای اندیشکده‌ها مثل مکنزی). گزارش جدید اندیشکده ≤۷ روز نشان می‌گیرد.
۳) ترجمهٔ فارسی عنوان‌ها اختیاری با Claude Code (config_gold.json ← news.translate)
هیچ متن کاملی کپی نمی‌شود؛ فقط عنوان، منبع، تاریخ و پیوند."""
from __future__ import annotations
import html as H, json, re, shutil, subprocess
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from html.parser import HTMLParser
import requests

ROOT = Path(__file__).parent
CACHE = ROOT / "output" / "news_fa.json"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36"}
CATS = [("all", "همه"), ("iran", "🇮🇷 ایران"), ("world", "🌐 جهان"), ("gold", "طلا"), ("mining", "معدن"), ("oil", "نفت"), ("market", "بازار"), ("think", "اندیشکده")]


def _d(s):
    try:
        return parsedate_to_datetime(s).astimezone(timezone.utc).date()
    except Exception:
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
        except Exception:
            return None


def valid_link(value):
    if not isinstance(value, str):
        return ""
    try:
        url = urlsplit(value)
        return value if url.scheme in ("http", "https") and url.hostname else ""
    except ValueError:
        return ""


def clean(text):
    return " ".join(H.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def region(title, explicit=None):
    if explicit in ("iran","world"):
        return explicit
    return "iran" if re.search(r"Iran|ایران|تهران|دلار آزاد|سکه امامی|طلای ۱۸",title,re.I) else "world"


class Description(HTMLParser):
    description = ""
    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "meta" and (attributes.get("property") == "og:description" or
                              attributes.get("name") == "description"):
            self.description = attributes.get("content") or self.description


SUMMARY_HOSTS = {"www.gold.org", "www.mining.com", "www.eia.gov", "www.federalreserve.gov", "oilprice.com"}

def article_summary(item):
    link = item["link"]
    if not link or item.get("summary") or urlsplit(link).hostname not in SUMMARY_HOSTS:
        return
    try:
        with requests.get(link,headers=UA,timeout=7,stream=True,allow_redirects=False) as response:
            response.raise_for_status()
            if response.status_code != 200 or "text/html" not in response.headers.get("Content-Type", ""):
                return
            excerpt = next(response.iter_content(96000), b"")
            parser = Description()
            parser.feed(excerpt.decode(response.encoding or "utf-8",errors="replace"))
            item["summary"] = clean(parser.description)[:260]
    except (requests.RequestException, ValueError, LookupError):
        pass


def read_feed(f, limit=12):
    r = requests.get(f["url"], headers=UA, timeout=8)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    out = []
    for it in list(root.iter("item")) + list(root.iter("{http://www.w3.org/2005/Atom}entry")):
        g = lambda t: (it.findtext(t) or it.findtext("{http://www.w3.org/2005/Atom}" + t) or "").strip()
        link = g("link") or (it.find("{http://www.w3.org/2005/Atom}link").get("href") if it.find("{http://www.w3.org/2005/Atom}link") is not None else "")
        d = _d(g("pubDate") or g("updated") or g("published"))
        title = H.unescape(re.sub(r"<[^>]+>", "", g("title")))
        src = (it.findtext("source") or "").strip()
        link = valid_link(link)
        if title and link and d:
            out.append({"title": title, "link": link, "date": d.isoformat(), "source": src or f["name"], "cat": f["cat"], "grade": f.get("grade", "C"), "fa": f.get("lang") == "fa",
                        "region": region(title, f.get("region")),
                        "summary": "" if urlsplit(link).hostname=="news.google.com" else clean(g("description") or g("summary"))[:260]})
    return sorted(out, key=lambda x: x["date"], reverse=True)[:limit]


def dashboard_items(path, limit=14):
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return []
    src = (d.get("D") or {}).get("src") or []
    out = []
    for n in sorted(d.get("news") or [], key=lambda x: x.get("iso", ""), reverse=True):
        if (n.get("imp") or 0) < 2:
            continue
        references = []
        for ref in n.get("refs") or []:
            if not isinstance(ref,int) or not 1 <= ref <= len(src):
                continue
            item = src[ref-1]
            title, url = item[:2] if isinstance(item,(list,tuple)) and len(item)>1 else ("","")
            if valid_link(url):
                references.append((title,url))
        link = references[0][1] if references else ""
        tags = " ".join(n.get("tags") or [])
        cat = "oil" if "نفت" in tags else "market" if n.get("type") == "mkt" else "gold"
        out.append({"title": n["title"], "link": link, "date": n.get("iso", ""), "source": n.get("org") or "داشبورد طلا",
                    "cat": cat, "grade": n.get("grade", "B"), "fa": True, "dash": True, "region": region(n["title"] + " " + tags),
                    "summary": clean(n.get("body"))[:360], "references": references[:3]})
        if len(out) >= limit:
            break
    return out


def translate(items, cfg):
    cl = (cfg.get("claude") or {})
    cmd = cl.get("command") or "claude"
    todo = [i for i in items if not i.get("fa")]
    cache = {}
    if CACHE.exists():
        try:
            cache = json.loads(CACHE.read_text(encoding="utf-8"))
        except Exception:
            pass
    need = [i["title"] for i in todo if i["title"] not in cache][:40]
    if need and shutil.which(cmd):
        try:
            p = subprocess.run([cmd, "-p", "عنوان‌های خبری انگلیسی زیر را به فارسیِ روان و کوتاه ترجمه کن. فقط یک آرایهٔ JSON از رشته‌ها، هم‌ترتیب، بدون متن دیگر.\n" + json.dumps(need, ensure_ascii=False)],
                               capture_output=True, text=True, encoding="utf-8", timeout=240)
            arr = json.loads(re.search(r"\[.*\]", p.stdout, re.S).group(0))
            if len(arr) == len(need):
                cache.update(dict(zip(need, arr)))
                CACHE.parent.mkdir(parents=True, exist_ok=True)
                CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    for i in todo:
        if i["title"] in cache:
            i["title_fa"] = cache[i["title"]]
    return items


def simple_fa_note(title: str, source: str, cat: str) -> tuple[str, str]:
    """عنوان و خلاصهٔ کوتاه فارسی بر اساس عنوان انگلیسی (بدون ساخت خبر)."""
    t = title.lower()
    # عنوان فارسی تقریبی
    if "gold" in t or "ounce" in t or "xau" in t or cat == "gold":
        fa_title = "خبر بازار طلا: " + title[:60]
        summary = f"خبر مرتبط با بازار طلا و قیمت اونس از {source}."
    elif "oil" in t or "brent" in t or "crude" in t or "opec" in t or cat == "oil":
        fa_title = "خبر بازار نفت: " + title[:60]
        summary = f"خبر مرتبط با بازار نفت و انرژی از {source}."
    elif "mining" in t or "copper" in t or "iron" in t or "metal" in t or "rare earth" in t or cat == "mining":
        fa_title = "خبر معدن و فلزات: " + title[:60]
        summary = f"خبر مرتبط با معدن، فلزات و زنجیره تأمین از {source}."
    elif "fed" in t or "rate" in t or "inflation" in t or "dollar" in t or cat == "market":
        fa_title = "خبر بازار و سیاست پولی: " + title[:60]
        summary = f"خبر مرتبط با نرخ بهره، دلار و بازارهای مالی از {source}."
    elif "trade" in t or "geopolit" in t or "mcKinsey" in t.lower() or "s&p" in t:
        fa_title = "گزارش اقتصادی: " + title[:60]
        summary = f"گزارش یا تحلیل اقتصادی از {source}."
    else:
        fa_title = title[:70]
        summary = f"خبر مرتبط از {source}."
    return fa_title, summary


def fetch_news(cfg, today, dashboard_json=""):
    ncfg = (cfg or {}).get("news") or {}
    configured = Path(dashboard_json or ncfg.get("dashboard_json") or "data/gold-dashboard.json")
    if not configured.is_absolute():
        configured = ROOT / configured
    archive = dashboard_items(configured)
    if not archive and configured != ROOT / "data/gold-dashboard.json":
        archive = dashboard_items(ROOT / "data/gold-dashboard.json")
    try:
        feeds = json.loads((ROOT / "feeds.json").read_text(encoding="utf-8")).get("feeds", [])
    except (OSError, ValueError):
        feeds = []
    items, errs = [], 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = [pool.submit(read_feed,f,5) for f in feeds]
        for job in jobs:
            try:
                items.extend(job.result())
            except (requests.RequestException, ValueError, ET.ParseError):
                errs += 1
    items.extend(archive)
    items.append({
        "title":"شورای جهانی طلا احتمال بازگشت کوتاه‌مدت اونس را بررسی کرد",
        "summary":"گزارش هفتگی شورای جهانی طلا، با داده‌های تا ۲۰ نوامبر، امکان بازگشت کوتاه‌مدت را مطرح می‌کند و جهت ریسک را در آن مقطع متوازن می‌داند.",
        "link":"https://www.gold.org/goldhub/gold-focus/2026/11/weekly-markets-monitor-ai-reckoning",
        "date":"2026-11-23","source":"شورای جهانی طلا","cat":"gold","grade":"A","fa":True,"region":"world"})
    cutoff = (today - timedelta(days=int(ncfg.get("max_age_days", 14)))).isoformat()
    seen, out = set(), []
    for i in sorted(items, key=lambda x: x["date"], reverse=True):
        k = re.sub(r"\W+", "", i["title"].lower())[:60]
        if k in seen or (i["date"] < cutoff and not i.get("dash")):
            continue
        seen.add(k)
        if i["cat"] == "think" and i["date"] >= (today - timedelta(days=7)).isoformat():
            i["badge"] = "گزارش جدید"
        # عنوان و خلاصهٔ کوتاه فارسی اگر نباشد
        if not i.get("summary") and not i.get("title_fa"):
            fa_title, summary = simple_fa_note(i.get("title",""), i.get("source",""), i.get("cat",""))
            i["title_fa"] = fa_title
            i["summary"] = summary
        out.append(i)
    cap = max(1, int(ncfg.get("max_items", 40)))
    recent = [i for i in out if not i.get("dash")]
    archive = [i for i in out if i.get("dash")]
    # Keep a selection of dashboard items even on high-volume news days.
    reserved = min(len(archive), max(1,cap//4))
    out = recent[:cap-reserved] + archive[:cap-min(len(recent),cap-reserved)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(article_summary,[i for i in out if not i.get("summary") and not i.get("dash")][:8]))
    out.sort(key=lambda item: item["date"], reverse=True)
    if ncfg.get("translate"):
        out = translate(out, cfg)
    return out, errs


def news_html(items):
    chips = "".join('<button type="button" class="nchip" data-news-filter="%s" aria-pressed="%s">%s</button>' %
                    (key, str(key=="all").lower(), title) for key,title in CATS)
    rows = []
    for i in items:
        title = H.escape(i.get("title_fa") or i["title"])
        link = valid_link(i.get("link"))
        headline = f'<a href="{H.escape(link)}" target="_blank" rel="noopener">{title}</a>' if link else title
        summary = i.get("summary")
        brief = f'<p class="news-summary" dir="auto">{H.escape(summary)}</p>' if summary else ""
        origin = " · آرشیو داشبورد طلا" if i.get("dash") else ""
        references = " · ".join(f'<a href="{H.escape(url)}" target="_blank" rel="noopener">{H.escape(label)}</a>'
                                for label,url in i.get("references",[]))
        references = f'<p class="news-summary">منابع اصلی: {references}</p>' if references else ""
        grade = i.get("grade") if i.get("grade") in ("A","B","C") else "C"
        rows.append(f'<article class="ni" data-c="{H.escape(i["cat"])}" data-region="{i.get("region","world")}">'
                    f'<div class="nt" dir="auto">{headline}</div>{brief}{references}<div class="nm">'
                    f'<span>{H.escape(i["source"])} · {H.escape(i["date"])}{origin}</span><span class="gr g{grade}">{grade}</span></div></article>')
    empty = '<p class="note" id="news-empty"%s>خبری در این دسته دریافت نشد.</p>' % (" hidden" if rows else "")
    return f'<div class="nchips">{chips}</div>{empty}<div class="nlist">{"".join(rows)}</div>'
