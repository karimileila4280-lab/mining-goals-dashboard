# -*- coding: utf-8 -*-
"""قیمت میلگرد و تیرآهن از پیش‌نمایش عمومی کانال تلگرام (t.me/s/نام‌کانال) — بدون ربات و بدون توکن.
پیام‌ها از جدید به قدیم بررسی می‌شوند؛ اولین پیام ≤۳ روز که کنار کلمهٔ محصول عدد معقول داشته باشد پذیرفته می‌شود.
واحد خودکار: ریال/کیلو، تومان/کیلو یا تومان/تن ← تومان/کیلو. اگر قالب پیام‌های کانال فرق دارد:  python telegram_steel.py
"""
from __future__ import annotations
import html as H, re
from datetime import date, datetime
import requests

HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36", "Accept-Language": "fa"}
NUM = re.compile(r"(?<!\d)(\d{1,3}(?:[,٬]\d{3})+|\d{5,10})(?!\d)")
TR = str.maketrans("۰۱۲۳۴۵۶۷۸۹٫", "0123456789.")
KEYS = {"rebar_tg": re.compile(r"میلگرد"), "tirahan_tg": re.compile(r"تیر\s*آهن")}


def to_toman_kg(n):
    if 600_000 <= n <= 2_500_000: return n / 10          # ریال/کیلو
    if 60_000 <= n <= 250_000: return float(n)            # تومان/کیلو
    if 60_000_000 <= n <= 250_000_000: return n / 1000    # تومان/تن
    return None


def parse_messages(page, today=None):
    today = today or date.today()
    msgs = re.findall(r'<div class="tgme_widget_message_text[^>]*>(.*?)</div>.*?<time[^>]*datetime="([^"]+)"', page, re.S)
    res = {}
    for body, dt in reversed(msgs):                       # جدید → قدیم
        try:
            d = datetime.fromisoformat(dt.replace("Z", "+00:00")).date()
        except Exception:
            continue
        if (today - d).days > 3:
            continue
        text = H.unescape(re.sub(r"<[^>]+>", "\n", body.replace("<br/>", "\n").replace("<br>", "\n"))).translate(TR)
        for key, rx in KEYS.items():
            if key in res:
                continue
            for line in text.split("\n"):
                m = rx.search(line)
                if not m:
                    continue
                for n in NUM.finditer(line[m.end():m.end() + 90]):
                    v = to_toman_kg(int(re.sub(r"[,٬]", "", n.group(1))))
                    if v:
                        res[key] = {"value": float(v), "unit": "تومان/کیلو", "source": "t.me", "date": d.isoformat(), "note": "کانال " + d.isoformat()[5:]}
                        break
                if key in res:
                    break
    return res


def fetch_telegram_steel(channel, debug=False):
    if not channel:
        return {}
    try:
        r = requests.get("https://t.me/s/" + channel.lstrip("@").split("/")[-1], headers=HDR, timeout=15)
        r.raise_for_status()
        out = parse_messages(r.text)
        if debug:
            print(len(r.text), "bytes ·", out or "هیچ قیمتی پیدا نشد؛ ۵۰۰ نویسهٔ اول متن پیام‌ها:", "" if out else re.sub(r"<[^>]+>", " ", r.text)[:500])
        return out
    except Exception as e:  # noqa: BLE001
        if debug:
            print("ERR", e)
        return {}


if __name__ == "__main__":
    import json, pathlib
    cfg = json.loads((pathlib.Path(__file__).parent / "config_gold.json").read_text(encoding="utf-8"))
    print(fetch_telegram_steel((cfg.get("steel") or {}).get("telegram_channel", "kanicosteel"), debug=True))
