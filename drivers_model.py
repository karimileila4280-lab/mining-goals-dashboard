#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
مدل محرک‌های توافق‌شده

محور آمریکا → نرخ → اونس → طلای داخلی
محور ایران → دلار تومان → طلا/سکه ریالی
محور انرژی → برنت → تابان / نفت

اعداد کلان آمریکا فقط اگر در manual.json با تاریخ امروز باشند نمایش داده می‌شوند.
"""
from __future__ import annotations
from typing import Any
import math


def _f(fields: dict, key: str) -> dict | None:
    return fields.get(key)


def _pct(fields: dict, key: str) -> float | None:
    f = _f(fields, key)
    return None if not f else f.get("change_pct")


def _val(fields: dict, key: str) -> float | None:
    f = _f(fields, key)
    return None if not f else f.get("value")


def tangent_sensitivity(pct: float | None, scale: float = 1.5) -> str | None:
    """بازه تانژانتی: حساسیت غیرخطی بر اساس شیب تغییر.
    در بازه‌های کوچک خنثی، در لبه‌ها تندتر می‌شود."""
    if pct is None:
        return None
    # محدود کردن به بازه منطقی
    x = max(-8.0, min(8.0, pct))
    # تانژانت نرمال‌شده (در ±45 درجه ≈ ±1)
    tan_val = math.tan(math.radians(x * scale * 5.6))  # scale so ~1% ≈ moderate
    abs_t = abs(tan_val)
    direction = "صعودی" if tan_val > 0 else "نزولی"
    if abs_t < 0.25:
        return f"خنثی ({direction} ضعیف)"
    elif abs_t < 0.7:
        return f"{direction} متوسط"
    elif abs_t < 1.5:
        return f"{direction} قوی"
    else:
        return f"{direction} خیلی قوی (لبه تانژانتی)"


def build_drivers(snap: dict, macro: dict | None = None) -> dict[str, Any]:
    """
    macro از manual.json بخش drivers (اختیاری):
    {
      "nfp": {"value": 165, "unit": "K", "unemployment": 4.1, "source": "...", "as_of": "2026-11-..."},
      "cpi_m": {"value": 0.4, ...},
      "cpi_core_m": {"value": 0.3},
      "mich_1y": {"value": 4.3},
      "fed_hike_prob": {"value": 94},
      "us10y": {"value": 5.15}
    }
    فقط اگر as_of یا تاریخ manual همان امروز باشد در generate استفاده شود.
    """
    fields = snap.get("fields") or {}
    derived = snap.get("derived") or {}
    macro = macro or {}

    brent_p = _pct(fields, "brent")
    dollar_p = _pct(fields, "dollar_free")
    ounce_p = _pct(fields, "ounce")
    gold_p = _pct(fields, "gold_18")

    # --- روابط زنده قیمت + حساسیت تانژانتی ---
    live_links = []
    tangent_notes = []

    for label, pct in [("اونس", ounce_p), ("دلار آزاد", dollar_p), ("طلای ۱۸", gold_p), ("برنت", brent_p)]:
        sens = tangent_sensitivity(pct)
        if sens:
            tangent_notes.append(f"{label}: {sens}")

    if dollar_p is not None and gold_p is not None:
        if dollar_p > 0.3 and gold_p > 0.2:
            live_links.append("دلار و طلای داخلی هم‌جهت صعودی — فشار ریالی روی فلز داخلی")
        elif dollar_p < -0.3 and gold_p < -0.2:
            live_links.append("دلار و طلای داخلی هم‌جهت نزولی")
        elif abs(dollar_p) > 0.3 and gold_p is not None and dollar_p * (gold_p or 0) < 0:
            live_links.append("واگرایی دلار و طلای داخلی")

    if ounce_p is not None and gold_p is not None:
        if ounce_p < -0.3 and gold_p > 0.2:
            live_links.append("اونس منفی / طلای داخلی مثبت → غلبه دلار یا تقاضای داخلی")
        elif ounce_p > 0.3 and gold_p < -0.2:
            live_links.append("اونس مثبت / طلای داخلی منفی → واگرایی")

    if brent_p is not None:
        if brent_p > 0.5:
            live_links.append("برنت صعودی → حمایت نسبی فضای انرژی و نمادهایی مثل تابان")
        elif brent_p < -0.5:
            live_links.append("برنت نزولی → فشار نسبی بر داستان نفت/پتروشیمی")

    if tangent_notes:
        live_links.insert(0, "حساسیت تانژانتی: " + " | ".join(tangent_notes))

    bubble_18 = derived.get("bubble_18_pct")
    bubble_coin = derived.get("bubble_coin_pct")

    # --- مدل کلان (فقط اگر داده manual باشد) ---
    macro_cards = []
    for key, title, unit in [
        ("nfp", "اشتغال غیرکشاورزی (NFP)", "K"),
        ("cpi_m", "تورم مصرف‌کننده ماهانه", "%"),
        ("cpi_core_m", "تورم هسته ماهانه", "%"),
        ("mich_1y", "انتظارات تورمی میشیگان ۱ساله", "%"),
        ("fed_hike_prob", "احتمال افزایش نرخ فدرال", "%"),
        ("us10y", "بازده اوراق ۱۰ ساله آمریکا", "%"),
    ]:
        item = macro.get(key)
        if isinstance(item, dict) and item.get("value") is not None:
            macro_cards.append({
                "key": key,
                "title": title,
                "value": item["value"],
                "unit": item.get("unit") or unit,
                "source": item.get("source") or "manual",
                "as_of": item.get("as_of") or "",
                "note": item.get("note") or "",
            })

    # نرخ بهره واقعی تقریبی اگر 10y و mich موجود
    real_rate = None
    if macro.get("us10y", {}).get("value") is not None and macro.get("mich_1y", {}).get("value") is not None:
        real_rate = float(macro["us10y"]["value"]) - float(macro["mich_1y"]["value"])

    # تفسیر مدل (ثابت + داده)
    interpretation = []
    interpretation.append(
        "مدل پایه: اشتغال قوی + تورم چسبنده ← احتمال نرخ بالاتر ← بازده واقعی بالاتر ← فشار نزولی روی اونس."
    )
    interpretation.append(
        "کاهش انتظارات تورمی مصرف‌کننده می‌تواند این فشار را کمی خنثی کند."
    )
    interpretation.append(
        "اثر مستقیم روی دلار آزاد ایران محدود است؛ کانال اصلی اونس و بعداً طلای داخلی از مسیر اونس×دلار است."
    )
    if real_rate is not None:
        interpretation.append(f"نرخ بهره واقعی تقریبی (۱۰ساله − انتظار ۱ساله میشیگان): {real_rate:+.2f}٪")
        if real_rate > 1:
            interpretation.append("واقعی بالا → معمولاً محیط سخت‌تر برای طلای جهانی.")
        elif real_rate < 0:
            interpretation.append("واقعی منفی/پایین → معمولاً محیط حمایت‌گرتر برای طلای جهانی.")

    if not macro_cards:
        interpretation.append(
            "اعداد NFP/CPI/میشیگان/احتمال فدرال در این اجرا وارد نشده‌اند — "
            "برای نمایش، در manual.json بخش drivers با تاریخ امروز پر شود."
        )

    # زنجیره اثر استاندارد
    chain = [
        {"from": "NFP / اشتغال", "to": "انتظارات نرخ فدرال", "sign": "↑ اشتغال → ↑ احتمال نرخ"},
        {"from": "CPI / تورم", "to": "انتظارات نرخ فدرال", "sign": "↑ تورم → ↑ احتمال نرخ"},
        {"from": "انتظارات تورمی", "to": "نرخ واقعی", "sign": "↓ انتظار تورم → ↑ نرخ واقعی (با بازده ثابت)"},
        {"from": "نرخ واقعی", "to": "اونس", "sign": "↑ واقعی → معمولاً ↓ اونس"},
        {"from": "DXY", "to": "اونس / نفت", "sign": "↑ دلار جهانی → فشار روی کامودیتی دلاری"},
        {"from": "اونس", "to": "طلای ۱۸ / سکه", "sign": "از مسیر اونس×دلار تومان"},
        {"from": "دلار تومان", "to": "طلای ۱۸ / سکه", "sign": "↑ دلار → ↑ ریالی حتی با اونس ثابت"},
        {"from": "برنت", "to": "تابان / انرژی", "sign": "↑ برنت → حمایت نسبی داستان پتروشیمی"},
    ]

    return {
        "macro_cards": macro_cards,
        "live_links": live_links,
        "real_rate": real_rate,
        "interpretation": interpretation,
        "chain": chain,
        "bubble_18": bubble_18,
        "bubble_coin": bubble_coin,
        "live": {
            "brent_pct": brent_p,
            "dollar_pct": dollar_p,
            "ounce_pct": ounce_p,
            "gold_pct": gold_p,
        },
    }


def drivers_to_html(model: dict) -> str:
    cards = model.get("macro_cards") or []
    card_html = []
    if cards:
        for c in cards:
            card_html.append(
                f"<div class='card' style='background:#fff;border:1px solid #e5eaf1;border-radius:12px;padding:12px'>"
                f"<div style='font-size:11px;color:#64748b'>{c['title']}</div>"
                f"<div style='font-size:20px;font-weight:800;direction:ltr;text-align:left'>{c['value']}{c.get('unit') or ''}</div>"
                f"<div style='font-size:11px;color:#64748b;margin-top:4px'>{c.get('source','')} · {c.get('as_of','')}</div>"
                f"<div style='font-size:11px;margin-top:4px'>{c.get('note','')}</div></div>"
            )
    else:
        card_html.append(
            "<div class='card' style='grid-column:1/-1;padding:12px;border:1px dashed #cbd5e1;border-radius:12px;color:#64748b'>"
            "اعداد اشتغال/تورم/میشیگان/فدرال برای امروز در manual وارد نشده. "
            "ساختار مدل و روابط زنده قیمت در پایین هست.</div>"
        )

    live = "".join(f"<li>{x}</li>" for x in (model.get("live_links") or ["رابطهٔ بارز قیمتی در این اجرا دیده نشد."]))
    interp = "".join(f"<li>{x}</li>" for x in (model.get("interpretation") or []))
    chain = "".join(
        f"<tr><td>{c['from']}</td><td>{c['to']}</td><td>{c['sign']}</td></tr>"
        for c in (model.get("chain") or [])
    )
    b18 = model.get("bubble_18")
    b18s = f"{b18:+.2f}%" if b18 is not None else "—"

    return f"""
<section id="drivers-live" class="k-engine" style="margin:16px 0">
  <h2>محرک‌های نرخ بهره و طلا <small>مدل توافق‌شده · داده زنده + کلان اختیاری</small></h2>
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin-bottom:12px">
    {''.join(card_html)}
  </div>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px">
    <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:12px">
      <b>روابط زنده از قیمت امروز</b>
      <ul style="margin:8px 0 0;padding-right:18px;font-size:13px;line-height:1.7">{live}</ul>
      <p style="font-size:12px;color:#64748b;margin:8px 0 0">حباب ۱۸ محاسباتی: <b>{b18s}</b></p>
    </div>
    <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:12px">
      <b>برداشت مدل</b>
      <ul style="margin:8px 0 0;padding-right:18px;font-size:13px;line-height:1.7">{interp}</ul>
    </div>
  </div>
  <div style="overflow-x:auto">
    <table style="width:100%;border-collapse:collapse;font-size:13px">
      <thead><tr><th style="text-align:right;padding:8px;border-bottom:1px solid #e2e8f0">از</th>
      <th style="text-align:right;padding:8px;border-bottom:1px solid #e2e8f0">به</th>
      <th style="text-align:right;padding:8px;border-bottom:1px solid #e2e8f0">رابطه</th></tr></thead>
      <tbody>{chain}</tbody>
    </table>
  </div>
  <p class="note">اعداد کلان فقط با منبع و تاریخ در manual.json → drivers. قیمت‌ها از tgju/TSETMC.</p>
</section>
"""
