# -*- coding: utf-8 -*-
"""قیمت میلگرد و تیرآهن «بورس کالا» به‌صورت آنلاین، با Claude Code (جست‌وجوی وب) و اعتبارسنجی سخت.
چرا Claude Code؟ بورس کالا APIٔ عمومی ثابت ندارد و خبرگزاری‌ها قالب‌های متغیر دارند؛ جست‌وجوی هوشمند
از میان اطلاعیه‌ها/گزارش‌های همان روز عدد را پیدا می‌کند. نتیجه فقط وقتی پذیرفته می‌شود که:
JSON معتبر باشد، قیمت در بازهٔ معقول باشد، تاریخ حداکثر ۵ روز قدیمی باشد و آدرس منبع داشته باشد.
نیاز: Claude Code نصب و login (config_gold.json ← claude.enabled). کش روزانه: output/ime_cache.json"""
from __future__ import annotations
import json, re, shutil, subprocess
from datetime import date, datetime
from pathlib import Path

CACHE = Path(__file__).parent / "output" / "ime_cache.json"
LO, HI = 400_000, 2_500_000          # ریال بر کیلو
PROMPT = """امروز {today} است. فقط با جست‌وجوی وب، آخرین قیمت «میلگرد» (آجدار یا ساده؛ رایج‌ترین گروه) و «تیرآهن»
در تالار صنعتی بورس کالای ایران را پیدا کن. ترجیح: قیمت معامله‌شده/کشف‌شدهٔ همان روز؛ اگر نبود، قیمت پایهٔ عرضهٔ همان روز.
منبع باید رسمی (ime.co.ir) یا خبرگزاری معتبر باشد، نه بازار آزاد و نه سایت فروشگاهی. عدد نساز.
خروجی فقط یک JSON، بدون هیچ متن دیگر:
{{"rebar":{{"price_rial_kg":عدد,"kind":"traded|base","date":"YYYY-MM-DD","source_url":"https://..."}},
  "tirahan":{{"price_rial_kg":عدد,"kind":"traded|base","date":"YYYY-MM-DD","source_url":"https://..."}}}}
اگر محصولی را پیدا نکردی، مقدارش را null بگذار."""


def _valid(item, today):
    try:
        p = float(item["price_rial_kg"]); d = date.fromisoformat(item["date"])
        ok = LO <= p <= HI and 0 <= (today - d).days <= 5 and str(item.get("source_url", "")).startswith("http")
        return ok and item.get("kind") in ("traded", "base")
    except Exception:
        return False


def fetch_ime(cfg: dict, today: date, debug=False) -> dict:
    cache = {}
    if CACHE.exists():
        try:
            cache = json.loads(CACHE.read_text(encoding="utf-8"))
        except Exception:
            pass
    if cache.get("day") == today.isoformat() and cache.get("ok"):
        return cache["result"]
    if cache.get("day") == today.isoformat() and cache.get("tried_at") and \
            (datetime.now() - datetime.fromisoformat(cache["tried_at"])).seconds < 3600:
        return {}                                   # امروز تلاش شده و جواب نداده؛ تا یک ساعت دوباره نزن
    cl = (cfg or {}).get("claude") or {}
    cmd = cl.get("command") or "claude"
    result = {}
    if cl.get("enabled", True) and shutil.which(cmd):
        try:
            p = subprocess.run([cmd, "-p", PROMPT.format(today=today.isoformat()), "--allowedTools", "WebSearch WebFetch"],
                               capture_output=True, text=True, encoding="utf-8", timeout=int(cl.get("ime_timeout_min", 8)) * 60)
            m = re.search(r"\{.*\}", p.stdout, re.S)
            data = json.loads(m.group(0)) if m else {}
            if debug:
                print(p.stdout[:800])
            for key, out in (("rebar", "rebar_ime"), ("tirahan", "tirahan_ime")):
                it = data.get(key)
                if it and _valid(it, today):
                    kind = "معامله" if it["kind"] == "traded" else "پایه"
                    result[out] = {"value": float(it["price_rial_kg"]) / 10, "unit": "تومان/کیلو", "source": it["source_url"],
                                   "note": "%s %s" % (kind, it["date"][5:])}
        except Exception as e:  # noqa: BLE001
            if debug:
                print("ERR", e)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps({"day": today.isoformat(), "ok": bool(result), "tried_at": datetime.now().isoformat(),
                                 "result": result}, ensure_ascii=False), encoding="utf-8")
    return result


if __name__ == "__main__":
    import sys
    cfg = json.loads((Path(__file__).parent / "config_gold.json").read_text(encoding="utf-8"))
    print(fetch_ime(cfg, date.today(), debug=True))
