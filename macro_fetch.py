# -*- coding: utf-8 -*-
"""دادهٔ کلان آنلاین بدون کلید: FRED (CSV عمومی) و Yahoo Finance. اگر kgd_lib هست، به‌عنوان پشتیبان."""
from __future__ import annotations
import csv, io, re, time
from datetime import date, datetime
import requests

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36"}


def _get(url, tries=3, timeout=20):
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, headers=H, timeout=timeout)
            r.raise_for_status()
            return r
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise last


def fred(sid):
    r = _get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + sid)
    rows = csv.reader(io.StringIO(r.text))
    next(rows, None)
    out = []
    for row in rows:
        try:
            out.append((date.fromisoformat(row[0]), float(row[1])))
        except Exception:  # '.' = بدون مقدار
            pass
    return out[-150:]


def yahoo(sym):
    j = _get("https://query1.finance.yahoo.com/v8/finance/chart/%s?range=6mo&interval=1d" % sym).json()
    res = j["chart"]["result"][0]
    cl = res["indicators"]["quote"][0]["close"]
    return [(datetime.utcfromtimestamp(t).date(), c) for t, c in zip(res["timestamp"], cl) if c is not None]


def fetch_macro_raw():
    raw, errs = {}, []
    for key, sid in (("dfii10", "DFII10"), ("dgs10", "DGS10"), ("t10yie", "T10YIE")):
        try:
            ser = fred(sid)
            if ser:
                raw[key] = ser
        except Exception as e:  # noqa: BLE001
            errs.append("FRED %s: %s" % (sid, e))
    try:
        raw["dxy_or_dollar"], raw["dollar_series_id"] = yahoo("DX-Y.NYB"), "DXY"
    except Exception as e:  # noqa: BLE001
        errs.append("Yahoo DXY: %s" % e)
        try:
            raw["dxy_or_dollar"], raw["dollar_series_id"] = fred("DTWEXBGS"), "DTWEXBGS"
        except Exception as e2:  # noqa: BLE001
            errs.append("FRED DTWEXBGS: %s" % e2)
    if not raw.get("dfii10"):  # پشتیبان اختیاری
        try:
            from kgd_lib import fetch as kgd
            ser = kgd.fred("DFII10")
            if ser:
                raw["dfii10"] = ser
        except Exception:
            pass
    raw["_errors"] = errs
    return raw


TGJU = "https://www.tgju.org/profile/"
_ROW = re.compile(r"(14\d\d/\d\d/\d\d)\s+([\d,.]+)\s+([\d,.]+)\s+([\d,.]+)\s+([\d,.]+)")
_NOW = re.compile(r"نرخ فعلی\s*:*\s*([\d,]+(?:\.\d+)?)")
# کلید گزارش ← اسلاگ صفحهٔ tgju (برای نمودار روند واقعی از «آرشیو قیمت‌ها»)
SLUGS = {"dollar_free": "price_dollar_rl", "gold_18": "geram18", "coin_emami": "sekee", "ounce": "ons",
         "brent": "energy-brent-oil", "silver": "silver", "copper_lme": "basemetal-london-copper"}


def _num(x):
    return float(x.replace(",", ""))


def tgju_profile(slug):
    """مقدار فعلی + بسته‌شدن‌های روزانه (قدیم → جدید) از صفحهٔ پروفایل tgju."""
    html = _get(TGJU + slug).text
    text = re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S))
    text = re.sub(r"[|]", " ", text)
    now = _NOW.search(text)
    rows = [(d, _num(c)) for d, o, lo, hi, c in _ROW.findall(text)]
    rows = sorted(dict(rows).items())[-25:]
    return {"value": _num(now.group(1)) if now else (rows[-1][1] if rows else None),
            "date": rows[-1][0] if rows else None, "series": [c for _, c in rows]}


_cache = {}


def tgju_series(key):
    """نمودار روند واقعی کارت‌ها؛ در صورت خطا لیست خالی."""
    slug = SLUGS.get(key)
    if not slug:
        return []
    try:
        if slug not in _cache:
            _cache[slug] = tgju_profile(slug)
        return _cache[slug]["series"]
    except Exception:
        return []


def fetch_copper():
    """مس با دو منبعِ به‌روز: ۱) tgju «مس / بازار لندن» (LME) ۲) Yahoo HG=F (COMEX، دلار/پوند ← دلار/تن)."""
    out = {}
    try:
        p = tgju_profile("basemetal-london-copper")
        if p["value"]:
            out["copper_lme"] = {"value": p["value"], "unit": "دلار/تن", "source": "tgju (LME)", "series": p["series"],
                                 "note": "LME · tgju" + (" " + p["date"][5:] if p["date"] else "")}
    except Exception:  # noqa: BLE001
        pass
    try:
        ser = yahoo("HG=F")
        if ser:
            out["copper_comex"] = {"value": ser[-1][1] * 2204.62, "unit": "دلار/تن", "source": "Yahoo HG=F",
                                   "series": [v * 2204.62 for _, v in ser[-25:]], "note": "COMEX · Yahoo"}
    except Exception:  # noqa: BLE001
        pass
    return out
