#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Morning Brief — دریافت داده (فاز ۱ + شروع فاز ۲)

فاز ۱: دلار/طلا/سکه/اونس/برنت + شاخص + نمادهای پیگیری‌شده
فاز ۲: جریان پول حقیقی/حقوقی (در صورت دسترسی TSETMC) + چند نماد بیشتر

  python fetch_data.py
  python fetch_data.py --debug
  python fetch_data.py --discover
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.8",
}
TIMEOUT = 10
RAW_DIR = Path(__file__).parent / "output" / "raw"

TGJU_URLS = [
    "https://call4.tgju.org/ajax.json",
    "https://call3.tgju.org/ajax.json",
    "https://call.tgju.org/ajax.json",
]
TSETMC_CDN = "https://cdn.tsetmc.com/api"

FIELDS: dict[str, dict[str, Any]] = {
    "dollar_free":  {"label": "دلار آزاد",         "unit": "تومان", "keys": ["price_dollar_rl"],
                     "rial_source": True,  "range": (100_000, 1_200_000)},
    "dollar_nima":  {"label": "دلار توافقی/نیما",  "unit": "تومان",
                     "keys": ["price_dollar_nima", "price_dollar_sell_nima", "nima_buy", "nima"],
                     "rial_source": True,  "range": (50_000, 1_000_000)},
    "gold_18":      {"label": "طلای ۱۸ عیار (گرم)", "unit": "تومان", "keys": ["geram18"],
                     "rial_source": True,  "range": (5_000_000, 120_000_000)},
    "coin_emami":   {"label": "سکه امامی",          "unit": "تومان", "keys": ["sekee"],
                     "rial_source": True,  "range": (50_000_000, 1_200_000_000)},
    "ounce":        {"label": "اونس جهانی طلا",     "unit": "دلار",  "keys": ["ons"],
                     "rial_source": False, "range": (1_000, 20_000)},
    "brent":        {"label": "نفت برنت",           "unit": "دلار",  "keys": ["oil_brent"],
                     "rial_source": False, "range": (20, 300)},
    "silver":       {"label": "نقره جهانی",         "unit": "دلار",  "keys": ["silver"],
                     "rial_source": False, "range": (5, 200)},
    "bourse_index": {"label": "شاخص کل بورس",       "unit": "واحد",
                     "keys": ["bourse", "tse_index", "tehran_index"],
                     "rial_source": False, "range": (500_000, 50_000_000)},
}

STOCKS: list[dict[str, Any]] = [
    {"symbol": "فارس",   "name": "صنایع پتروشیمی خلیج فارس", "ins": "", "note": "پتروشیمی"},
    {"symbol": "تابان",  "name": "گروه پتروشیمی تابان فردا", "ins": "", "note": "پتروشیمی"},
    {"symbol": "پترول",  "name": "سرمایه‌گذاری صنایع پتروشیمی خلیج فارس", "ins": "", "note": "پتروشیمی"},
    {"symbol": "ومهان", "name": "گروه توسعه مالی مهر آیندگان", "ins": "", "note": "سرمایه‌گذاری"},
    {"symbol": "ونفت", "name": "سرمایه‌گذاری صنعت نفت", "ins": "", "note": "نفت"},
    {"symbol": "شسپا", "name": "نفت سپاهان", "ins": "", "note": "روانکار"},
    {"symbol": "شبهرن", "name": "نفت بهران", "ins": "", "note": "روانکار"},
    {"symbol": "شنفت", "name": "نفت پارس", "ins": "", "note": "روانکار"},
    {"symbol": "شبندر", "name": "پالایش نفت بندرعباس", "ins": "", "note": "پالایش"},
    {"symbol": "شپنا", "name": "پالایش نفت اصفهان", "ins": "", "note": "پالایش"},
    {"symbol": "جم", "name": "پتروشیمی جم", "ins": "", "note": "پتروشیمی"},
    {"symbol": "نفت جی", "name": "شرکت نفت جی", "ins": "", "note": "قیر", "watch_only": True},
    {"symbol": "فملی",   "name": "ملی صنایع مس ایران",    "ins": "35425587644337450", "note": "مس"},
    {"symbol": "فزر",    "name": "پویا زرکان آق‌دره",      "ins": "", "note": "طلا"},
    {"symbol": "کگل",    "name": "معدنی و صنعتی گل‌گهر",  "ins": "35756065425304535", "note": "سنگ‌آهن"},
    {"symbol": "ومعادن", "name": "توسعه معادن و فلزات",   "ins": "14295864372382373", "note": "هلدینگ"},
    {"symbol": "کچاد",   "name": "معدنی و صنعتی چادرملو", "ins": "65883819638651772", "note": "سنگ‌آهن"},
    {"symbol": "کگهر",   "name": "معدنی و صنعتی گهرزمین", "ins": "60350990163421111", "note": "سنگ‌آهن"},
    {"symbol": "فولاد",  "name": "فولاد مبارکه اصفهان",   "ins": "46348559193224090", "note": "فولاد"},
    {"symbol": "ذوب",    "name": "ذوب آهن اصفهان",        "ins": "", "note": "فولاد"},
    {"symbol": "فسرب",   "name": "ملی سرب و روی ایران",   "ins": "", "note": "روی/سرب"},
]

GOLD_FUNDS: list[dict[str, Any]] = [
    {"symbol": "عیار", "name": "صندوق طلای عیار"},
    {"symbol": "ناب", "name": "صندوق ناب"},
    {"symbol": "کهربا", "name": "صندوق کهربا"},
    {"symbol": "آلتون", "name": "صندوق آلتون"},
    {"symbol": "تابش", "name": "صندوق تابش"},
    {"symbol": "لیان", "name": "صندوق لیان"},
    {"symbol": "درنا", "name": "صندوق درنا"},
    {"symbol": "طلا", "name": "صندوق طلا"},
]


def _get(url, retries=2, **kw):
    """requests.get با تلاش مجدد (backoff)؛ آخرین خطا را بالا می‌دهد."""
    import time as _t
    last = None
    for i in range(retries):
        try:
            r = requests.get(url, **kw)
            r.raise_for_status()
            return r
        except Exception as e:  # noqa: BLE001
            last = e
            _t.sleep(1.5 * (i + 1))
    raise last


_TR = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٬،", "01234567890123456789,,")


def parse_number(text: Any) -> float | None:
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text).translate(_TR).replace(",", "").strip()
    m = re.search(r"[-+]?\d+(?:\.\d+)?", s)
    return float(m.group()) if m else None


def normalize(field: str, raw: float | None) -> float | None:
    if raw is None or field not in FIELDS:
        return None
    lo, hi = FIELDS[field]["range"]
    if lo <= raw <= hi:
        return raw
    if FIELDS[field].get("rial_source") and lo <= raw / 10 <= hi:
        return raw / 10
    return None


def _find_entries(obj: Any) -> dict[str, Any]:
    if isinstance(obj, dict) and isinstance(obj.get("current"), dict):
        return obj["current"]
    return obj if isinstance(obj, dict) else {}


def _entry_price(entry: Any) -> float | None:
    if isinstance(entry, dict):
        for k in ("p", "price", "value", "v"):
            if k in entry:
                return parse_number(entry[k])
        return None
    return parse_number(entry)


def _entry_change(entry: Any) -> float | None:
    if isinstance(entry, dict):
        for k in ("dp", "d", "change", "percent", "pcp"):
            if k in entry:
                return parse_number(entry[k])
    return None


def parse_tgju_json(obj: Any) -> dict[str, dict[str, Any]]:
    entries = _find_entries(obj)
    out: dict[str, dict[str, Any]] = {}
    for field, spec in FIELDS.items():
        for key in spec["keys"]:
            if key in entries:
                val = normalize(field, _entry_price(entries[key]))
                if val is not None:
                    item: dict[str, Any] = {"value": val, "key": key}
                    chg = _entry_change(entries[key])
                    if chg is not None:
                        item["change_pct"] = chg
                    out[field] = item
                    break
    return out


def fetch_tgju(debug: bool = False) -> dict[str, Any]:
    result: dict[str, Any] = {"fields": {}, "errors": [], "url": None}
    for url in TGJU_URLS:
        try:
            r = _get(url, headers=HEADERS, timeout=TIMEOUT)
            r.raise_for_status()
            data = r.json()
            if debug:
                RAW_DIR.mkdir(parents=True, exist_ok=True)
                (RAW_DIR / "tgju_ajax.json").write_text(
                    json.dumps(data, ensure_ascii=False)[:2_000_000], encoding="utf-8")
            parsed = parse_tgju_json(data)
            if parsed:
                result["fields"] = parsed
                result["url"] = url
                return result
            result["errors"].append(f"{url}: کلید مورد نظر یافت نشد")
        except Exception as e:  # noqa: BLE001
            result["errors"].append(f"{url}: {type(e).__name__}: {e}")
    return result


def _tsetmc_get(path: str, debug: bool = False) -> Any:
    url = f"{TSETMC_CDN}{path}"
    try:
        r = _get(
            url,
            headers={**HEADERS, "Referer": "https://www.tsetmc.com/"},
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        data = r.json()
        if debug:
            RAW_DIR.mkdir(parents=True, exist_ok=True)
            safe = path.strip("/").replace("/", "_")[:80]
            (RAW_DIR / f"tsetmc_{safe}.json").write_text(
                json.dumps(data, ensure_ascii=False)[:1_000_000], encoding="utf-8")
        return data
    except Exception as e:  # noqa: BLE001
        return {"__error__": f"{type(e).__name__}: {e}"}


def resolve_ins_code(symbol: str, fallback: str | None = None, debug: bool = False) -> str | None:
    data = _tsetmc_get(f"/Instrument/GetInstrumentSearch/{symbol}", debug=debug)
    if isinstance(data, dict) and "__error__" in data:
        return fallback
    try:
        items = data.get("instrumentSearch") or data.get("instruments") or []
        if isinstance(items, list):
            for it in items:
                tr = str.maketrans("يك", "یک")
                if str(it.get("lVal18AFC", "")).translate(tr).strip() == symbol.translate(tr):
                    return str(it.get("insCode") or it.get("InsCode") or "") or fallback
    except Exception:  # noqa: BLE001
        pass
    return fallback


def fetch_stock_quote(ins_code: str, debug: bool = False) -> dict[str, Any] | None:
    data = _tsetmc_get(f"/ClosingPrice/GetClosingPriceInfo/{ins_code}", debug=debug)
    if not isinstance(data, dict) or "__error__" in data:
        return None
    info = data.get("closingPriceInfo") or data
    if not isinstance(info, dict):
        return None

    last = parse_number(info.get("pDrCotVal") or info.get("last") or info.get("pClosing"))
    close = parse_number(info.get("pClosing"))
    yest = parse_number(info.get("priceYesterday") or info.get("yVal"))
    chg_pct = parse_number(info.get("priceChangePercent") or info.get("plp") or info.get("pcp"))
    ind_buy = parse_number(info.get("buy_I_Volume") or info.get("individualBuyVolume"))
    ind_sell = parse_number(info.get("sell_I_Volume") or info.get("individualSellVolume"))

    if last is None and close is None:
        return None
    price_rial = last if last is not None else close
    price_toman = price_rial / 10 if price_rial and price_rial > 500 else price_rial
    if chg_pct is None and price_rial and yest:
        chg_pct = (price_rial / yest - 1) * 100

    out: dict[str, Any] = {
        "price": round(price_toman, 1) if price_toman else None,
        "price_rial": price_rial,
        "change_pct": round(chg_pct, 2) if chg_pct is not None else None,
        "ins_code": ins_code,
    }
    if ind_buy is not None and ind_sell is not None:
        net = (ind_buy - ind_sell) * (price_rial or 0)
        out["ind_net_toman"] = net / 10
    return out


def fetch_tse_index(debug: bool = False) -> dict[str, Any] | None:
    for path in ("/Index/GetIndexB1LastDay/1", "/Index/GetIndexB1LastDay/0"):
        data = _tsetmc_get(path, debug=debug)
        if not isinstance(data, dict) or "__error__" in data:
            continue
        rows = data.get("indexB1") or data.get("index") or []
        if not isinstance(rows, list):
            continue
        picked = None
        for row in rows:
            name = str(row.get("lVal30") or row.get("name") or "")
            if "كل" in name or "کل" in name:
                picked = row
                break
        if not picked and rows:
            picked = rows[0]
        if not picked:
            continue
        val = parse_number(picked.get("xDrNivJIdx004") or picked.get("last") or picked.get("value"))
        if not val:
            continue
        return {
            "value": val,
            "change": parse_number(picked.get("indexChange") or picked.get("change")),
            "change_pct": parse_number(picked.get("xVarIdxJRfV") or picked.get("percent")),
            "name": str(picked.get("lVal30") or "شاخص کل"),
        }
    return None


def fetch_client_type_for_stocks(ins_codes: list[str], debug: bool = False) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for ins in ins_codes:
        if not ins:
            continue
        for path in (
            f"/ClientType/GetClientType/{ins}/1/0",
            f"/ClientType/GetClientType/{ins}",
        ):
            data = _tsetmc_get(path, debug=debug)
            if not isinstance(data, dict) or "__error__" in data:
                continue
            ct = data.get("clientType") or data.get("clientTypeAll") or data
            if isinstance(ct, list) and ct:
                ct = ct[-1]
            if not isinstance(ct, dict):
                continue
            buy_i = parse_number(ct.get("buy_I_Volume") or ct.get("Buy_I_Volume") or ct.get("buy_Individual_Volume"))
            sell_i = parse_number(ct.get("sell_I_Volume") or ct.get("Sell_I_Volume") or ct.get("sell_Individual_Volume"))
            if buy_i is not None or sell_i is not None:
                result[ins] = {
                    "buy_i": buy_i, "sell_i": sell_i,
                    "net_i_vol": (buy_i or 0) - (sell_i or 0),
                }
                break
    return result


def fetch_bourse(debug: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {"index": None, "stocks": [], "flow": {}, "errors": []}
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    idx = fetch_tse_index(debug=debug)
    if idx:
        out["index"] = {**idx, "source": "tsetmc.com", "fetched_at": now}
    else:
        out["errors"].append("شاخص کل از TSETMC دریافت نشد")

    resolved: list[tuple[dict, str]] = []
    for spec in STOCKS:
        if spec.get("watch_only"):
            continue
        ins = spec.get("ins")
        if not ins or len(str(ins)) < 10:
            ins = resolve_ins_code(spec["symbol"], fallback=ins, debug=debug)
        if not ins:
            out["errors"].append(f"{spec['symbol']}: insCode پیدا نشد")
            out["stocks"].append({
                "symbol": spec["symbol"], "name": spec["name"], "note": spec.get("note"),
                "ok": False, "error": "insCode نامشخص",
            })
            continue
        resolved.append((spec, str(ins)))

    flow_map = fetch_client_type_for_stocks([ins for _, ins in resolved], debug=debug)

    for spec, ins in resolved:
        q = fetch_stock_quote(ins, debug=debug)
        if q and q.get("price") is not None:
            item: dict[str, Any] = {
                "symbol": spec["symbol"],
                "name": spec["name"],
                "note": spec.get("note"),
                "price": q["price"],
                "change_pct": q.get("change_pct"),
                "ins_code": ins,
                "source": "tsetmc.com",
                "fetched_at": now,
                "ok": True,
            }
            fl = flow_map.get(ins)
            if fl:
                item["flow"] = fl
                if q.get("price_rial") and fl.get("net_i_vol") is not None:
                    item["ind_net_toman"] = (fl["net_i_vol"] * q["price_rial"]) / 10
            elif q.get("ind_net_toman") is not None:
                item["ind_net_toman"] = q["ind_net_toman"]
            out["stocks"].append(item)
        else:
            out["errors"].append(f"{spec['symbol']}: قیمت دریافت نشد")
            out["stocks"].append({
                "symbol": spec["symbol"], "name": spec["name"], "note": spec.get("note"),
                "ins_code": ins, "ok": False, "error": "بدون قیمت",
            })

    nets = [s["ind_net_toman"] for s in out["stocks"] if s.get("ok") and s.get("ind_net_toman") is not None]
    if nets:
        total = sum(nets)
        out["flow"] = {
            "tracked_symbols_net_toman": total,
            "direction": "ورود" if total > 0 else ("خروج" if total < 0 else "خنثی"),
            "fetched_at": now,
            "source": "tsetmc.com (تقریبی روی نمادهای انتخابی)",
        }
    
    out["gold_funds"] = []
    now2 = datetime.now().strftime("%Y-%m-%d %H:%M")
    for spec in GOLD_FUNDS:
        ins = resolve_ins_code(spec["symbol"], fallback=None, debug=debug)
        q = fetch_stock_quote(ins, debug=debug) if ins else None
        if q and q.get("price") is not None:
            out["gold_funds"].append({
                "symbol": spec["symbol"], "name": spec["name"],
                "price": q["price"], "change_pct": q.get("change_pct"),
                "ins_code": ins, "source": "tsetmc.com", "fetched_at": now2, "ok": True,
            })
        else:
            out["gold_funds"].append({"symbol": spec["symbol"], "name": spec["name"], "ok": False})

    return out


def theoretical_18k(ounce_usd: float, dollar_toman: float) -> float:
    return ounce_usd * dollar_toman / 31.1035 * 0.75


def theoretical_coin(ounce_usd: float, dollar_toman: float) -> float:
    return ounce_usd * dollar_toman / 31.1035 * 7.3197


def build_snapshot(debug: bool = False) -> dict[str, Any]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    t = fetch_tgju(debug)
    fields: dict[str, Any] = {}
    for f, spec in FIELDS.items():
        item = t["fields"].get(f)
        if item:
            fields[f] = {
                "value": item["value"], "unit": spec["unit"], "label": spec["label"],
                "source": "tgju.org", "grade": "C", "fetched_at": now, "origin": "auto",
            }
            if item.get("change_pct") is not None:
                fields[f]["change_pct"] = item["change_pct"]
        else:
            fields[f] = None

    bourse = fetch_bourse(debug=debug)
    if fields.get("bourse_index") is None and bourse.get("index"):
        fields["bourse_index"] = {
            "value": bourse["index"]["value"],
            "unit": "واحد",
            "label": "شاخص کل بورس",
            "source": "tsetmc.com",
            "grade": "B",
            "fetched_at": now,
            "origin": "auto",
            "change_pct": bourse["index"].get("change_pct"),
        }

    return {
        "generated_at": now,
        "fields": fields,
        "bourse": bourse,
        "errors": t["errors"] + bourse.get("errors", []),
        "phase": "1+2",
    }


def add_derived(snap: dict[str, Any]) -> None:
    f = snap["fields"]
    o, d = f.get("ounce"), f.get("dollar_free")
    snap["derived"] = {}
    if o and d:
        th18 = theoretical_18k(o["value"], d["value"])
        thc = theoretical_coin(o["value"], d["value"])
        snap["derived"]["theory_18"] = th18
        snap["derived"]["theory_coin"] = thc
        if f.get("gold_18"):
            snap["derived"]["bubble_18_pct"] = (f["gold_18"]["value"] / th18 - 1) * 100
        if f.get("coin_emami"):
            snap["derived"]["bubble_coin_pct"] = (f["coin_emami"]["value"] / thc - 1) * 100


def discover() -> None:
    print("=== TGJU ===")
    for url in TGJU_URLS:
        try:
            r = _get(url, headers=HEADERS, timeout=TIMEOUT)
            r.raise_for_status()
            entries = _find_entries(r.json())
            print(f"OK {url}: {len(entries)} کلید")
            for k, v in list(entries.items())[:250]:
                print(f"  {k}: {str(v)[:100]}")
            break
        except Exception as e:  # noqa: BLE001
            print(f"خطا {url}: {e}")
    print("\n=== TSETMC search ===")
    for sym in ("فزر", "فملی", "کگل", "ومعادن"):
        print(f"  {sym} → {resolve_ins_code(sym, debug=True)}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--discover" in sys.argv:
        discover()
    else:
        s = build_snapshot(debug="--debug" in sys.argv)
        add_derived(s)
        print(json.dumps(s, ensure_ascii=False, indent=2))
