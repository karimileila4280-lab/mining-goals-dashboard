#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تحلیل قاعده‌محور — فقط از روی اعداد دریافتی. هیچ خبر یا منبعی ساخته نمی‌شود."""
from __future__ import annotations
from typing import Any


def _pct(fields: dict, key: str) -> float | None:
    f = fields.get(key)
    if not f:
        return None
    return f.get("change_pct")


def _val(fields: dict, key: str) -> float | None:
    f = fields.get(key)
    if not f:
        return None
    return f.get("value")


def bias_from_pct(pct: float | None, hi: float = 0.8, lo: float = -0.8) -> str:
    if pct is None:
        return "نامشخص"
    if pct >= hi:
        return "صعودی"
    if pct <= lo:
        return "نزولی"
    return "خنثی"


def analyze(snap: dict[str, Any]) -> dict[str, Any]:
    fields = snap.get("fields") or {}
    derived = snap.get("derived") or {}
    bourse = snap.get("bourse") or {}

    brent_p = _pct(fields, "brent")
    dollar_p = _pct(fields, "dollar_free")
    ounce_p = _pct(fields, "ounce")
    gold_p = _pct(fields, "gold_18")
    coin_p = _pct(fields, "coin_emami")

    oil_bias = bias_from_pct(brent_p)
    fx_bias = bias_from_pct(dollar_p, hi=0.5, lo=-0.5)
    metal_bias = bias_from_pct(gold_p if gold_p is not None else ounce_p)

    # واگرایی طلای داخلی vs اونس
    divergence = None
    if ounce_p is not None and gold_p is not None:
        if ounce_p < -0.3 and gold_p > 0.3:
            divergence = "اونس منفی / طلای داخلی مثبت — واگرایی"
        elif ounce_p > 0.3 and gold_p < -0.3:
            divergence = "اونس مثبت / طلای داخلی منفی — واگرایی"
        else:
            divergence = "هم‌راستا یا خنثی"

    bubble_18 = derived.get("bubble_18_pct")
    bubble_coin = derived.get("bubble_coin_pct")
    bubble_note = None
    if bubble_18 is not None:
        if bubble_18 > 5:
            bubble_note = f"حباب ۱۸ عیار بالا ({bubble_18:+.1f}٪ نسبت به اونس×دلار)"
        elif bubble_18 < -3:
            bubble_note = f"۱۸ عیار نسبتاً ارزان ({bubble_18:+.1f}٪)"
        else:
            bubble_note = f"حباب ۱۸ در محدوده عادی ({bubble_18:+.1f}٪)"

    # تابان
    taban = None
    for s in bourse.get("stocks") or []:
        if s.get("symbol") == "تابان" and s.get("ok"):
            taban = s
            break
    taban_signal = "نامشخص"
    if taban and taban.get("change_pct") is not None:
        tp = taban["change_pct"]
        if tp >= 2:
            taban_signal = "قوی مثبت"
        elif tp >= 0.5:
            taban_signal = "مثبت"
        elif tp <= -2:
            taban_signal = "قوی منفی"
        elif tp <= -0.5:
            taban_signal = "منفی"
        else:
            taban_signal = "کم‌نوسان"

    # امتیاز سناریو ساده (-1 تا +1)
    score = 0.0
    n = 0
    for p, w in ((brent_p, 0.25), (dollar_p, 0.25), (gold_p, 0.2), (ounce_p, 0.15)):
        if p is not None:
            score += max(-3, min(3, p)) / 3.0 * w
            n += w
    if taban and taban.get("change_pct") is not None:
        score += max(-3, min(3, taban["change_pct"])) / 3.0 * 0.15
        n += 0.15
    if n:
        score = score / n * (n)  # already weighted
    if score > 0.25:
        scenario = "متمایل به صعودی"
    elif score < -0.25:
        scenario = "متمایل به نزولی"
    else:
        scenario = "پایه / خنثی"

    # جملات فقط از روی عدد — بدون ارجاع به خبر جعلی
    lines = []
    if _val(fields, "brent") is not None:
        extra = f" ({brent_p:+.2f}٪)" if brent_p is not None else ""
        lines.append({
            "tag": "نفت",
            "text": f"برنت {_val(fields,'brent'):,.1f} دلار{extra} — وضعیت {oil_bias}.",
            "source": (fields.get("brent") or {}).get("source") or "tgju.org",
            "as_of": (fields.get("brent") or {}).get("fetched_at"),
        })
    if _val(fields, "dollar_free") is not None:
        extra = f" ({dollar_p:+.2f}٪)" if dollar_p is not None else ""
        lines.append({
            "tag": "ارز",
            "text": f"دلار آزاد {_val(fields,'dollar_free'):,.0f} تومان{extra} — {fx_bias}.",
            "source": (fields.get("dollar_free") or {}).get("source") or "tgju.org",
            "as_of": (fields.get("dollar_free") or {}).get("fetched_at"),
        })
    if bubble_note:
        lines.append({
            "tag": "فلز",
            "text": bubble_note + (f" · {divergence}" if divergence else ""),
            "source": "محاسبه از اونس×دلار و قیمت داخلی",
            "as_of": (fields.get("gold_18") or {}).get("fetched_at"),
        })
    if taban:
        tp = taban.get("change_pct")
        extra = f" ({tp:+.2f}٪)" if tp is not None else ""
        lines.append({
            "tag": "تابان",
            "text": f"تابان {taban['price']:,.0f} تومان{extra} — سیگنال {taban_signal}.",
            "source": taban.get("source") or "tsetmc.com",
            "as_of": taban.get("fetched_at"),
        })

    return {
        "oil_bias": oil_bias,
        "fx_bias": fx_bias,
        "metal_bias": metal_bias,
        "divergence": divergence,
        "bubble_18": bubble_18,
        "bubble_coin": bubble_coin,
        "bubble_note": bubble_note,
        "taban_signal": taban_signal,
        "scenario": scenario,
        "score": round(score, 3),
        "lines": lines,
        "disclaimer": "تحلیل فقط از روی قیمت‌های دریافت‌شده امروز است؛ خبر سیاسی یا تیتر بدون منبع معتبر نمایش داده نمی‌شود.",
    }
