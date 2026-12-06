# -*- coding: utf-8 -*-
"""قیمت بازار آزاد آهن از ahanonline.com (ریال بر کیلو ← تومان بر کیلو).
توجه: این قیمت بازار/کارخانه است، نه بورس کالا. ساختار HTML سایت از محیط توسعه تأیید نشد؛
اگر تجزیه نشود None برمی‌گردد و صفحه آخرین مقدار ثبت‌شده را با برچسب «قدیمی» نشان می‌دهد.
عیب‌یابی: python steel_fetch.py   (نمونه‌های پیدا‌شده را چاپ می‌کند)"""
from __future__ import annotations
import re, statistics, time
import requests

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36", "Accept-Language": "fa-IR,fa;q=0.9"}
BASE = "https://ahanonline.com/product-category/"
# کلید: (مسیر صفحه، الگوی نام محصول مرجع)
ITEMS = {"rebar_mkt": (["میلگرد/قیمت-میلگرد/", ""], r"میلگرد\s*14"),
         "tirahan_mkt": (["تیرآهن-و-هاش/تیرآهن/", ""], r"تیرآهن[^\d\n]{0,30}16(?!\d)")}
RANGE = re.compile(r"بازه\s*([\d,]{6,9})\s*تا\s*([\d,]{6,9})\s*تومان")   # متن ثابت صفحهٔ اصلی: قیمت کیلویی آهن
NUM = re.compile(r"(?<!\d)(\d{1,3}(?:,\d{3}){2,}|\d{6,8})(?!\d)")
LO, HI = 60_000, 250_000          # بازهٔ معقول تومان بر کیلو


def _get(url):
    last = None
    for i in range(3):
        try:
            r = requests.get(url, headers=H, timeout=20)
            r.raise_for_status()
            return r.text
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise last


def parse(html, name_rx):
    """قیمت‌های (تومان/کیلو) نزدیک به نام محصول مرجع."""
    out = []
    plain = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S)
    plain = re.sub(r"<[^>]+>", " ", plain)
    for src in (plain, html):                       # متن دیده‌شده، سپس JSON داخل صفحه
        for m in re.finditer(name_rx, src):
            for n in NUM.finditer(src[m.end(): m.end() + 400]):
                toman = int(n.group(1).replace(",", "")) / 10
                if LO <= toman <= HI:
                    out.append(toman)
                    break
        if out:
            break
    return out


def fetch_steel(debug=False):
    res = {}
    for key, (paths, rx) in ITEMS.items():
        vals, how = [], ""
        for path in paths:
            try:
                html = _get(BASE + path if path else "https://ahanonline.com/")
                vals = parse(html, rx)
                if debug:
                    print(key, repr(path), vals[:8])
                    if not vals:
                        m = re.search(rx, re.sub(r"<[^>]+>", " ", html))
                        print("   نمونه:", (re.sub(r"<[^>]+>", " ", html)[m.start(): m.start() + 300] if m else "الگو پیدا نشد"))
                if vals:
                    how = "قیمت محصول"; break
                if not path and key == "rebar_mkt":      # آخرین راه: بازهٔ کلی کیلویی صفحهٔ اصلی
                    r = RANGE.search(re.sub(r"<[^>]+>", " ", html))
                    if r:
                        lo, hi = (int(x.replace(",", "")) for x in r.groups())
                        vals, how = [(lo + hi) / 2], "بازهٔ کلی آهن‌آلات"
            except Exception as e:  # noqa: BLE001
                if debug:
                    print(key, "ERR", e)
        if vals:
            res[key] = {"value": float(statistics.median(vals)), "unit": "تومان/کیلو", "source": "ahanonline.com", "note": how}
    return res


if __name__ == "__main__":
    print(fetch_steel(debug=True))
