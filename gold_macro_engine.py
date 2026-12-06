#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gold Macro Engine — قانون‌مند با داده واقعی

لایه ۱: Raw Data (مقدار، تاریخ، منبع)
لایه ۲: Signal (-2..+2) از تغییر و روند، نه حدس
لایه ۳: Outlook + Confidence

منابع:
  DFII10, DGS10, T10YIE → FRED
  DXY یا جایگزین DTWEXBGS → Yahoo/FRED
  برنت → Yahoo (از kgd)
  ETF Flow → فقط اگر داده واقعی موجود باشد (هفتگی WGC) — جعل نمی‌شود
"""
from __future__ import annotations

import statistics
from datetime import date, datetime
from typing import Any


def _z_score(x: float, hist: list[float]) -> float | None:
    if len(hist) < 8:
        return None
    mu = statistics.mean(hist)
    try:
        sd = statistics.stdev(hist)
    except Exception:
        return None
    if not sd:
        return None
    return (x - mu) / sd


def _z_to_score(z: float | None, invert: bool = False) -> int:
    """invert=True وقتی افزایش شاخص برای طلا منفی است (بازده واقعی، دلار)."""
    if z is None:
        return 0
    if invert:
        z = -z
    if z >= 1.0:
        return 2
    if z >= 0.35:
        return 1
    if z <= -1.0:
        return -2
    if z <= -0.35:
        return -1
    return 0


def _label(s: int) -> str:
    return {
        2: "حمایت قوی از طلا",
        1: "حمایت ملایم از طلا",
        0: "خنثی",
        -1: "فشار ملایم بر طلا",
        -2: "فشار قوی بر طلا",
    }.get(s, "خنثی")


def series_last_and_changes(series: list[tuple[date, float]] | None) -> dict[str, Any] | None:
    if not series or len(series) < 2:
        return None
    series = sorted(series, key=lambda x: x[0])
    d, v = series[-1]
    out: dict[str, Any] = {
        "value": v,
        "observation_date": d.isoformat() if hasattr(d, "isoformat") else str(d),
    }
    def chg(n):
        if len(series) <= n:
            return None
        return v - series[-1 - n][1]
    out["chg_1d"] = chg(1)
    out["chg_5d"] = chg(5)
    out["chg_20d"] = chg(20)
    # history of 1d changes for z
    diffs = []
    for i in range(1, min(len(series), 60)):
        diffs.append(series[-i][1] - series[-i - 1][1])
    out["hist_1d_changes"] = list(reversed(diffs))
    return out


def build_gold_macro(raw: dict[str, Any]) -> dict[str, Any]:
    """
    raw keys optional:
      dfii10: list[(date, float)]
      dgs10: list[(date, float)]
      t10yie: list[(date, float)]
      dxy_or_dollar: list[(date, float)]  # DXY or DTWEXBGS
      dollar_series_id: str  # 'DXY' or 'DTWEXBGS'
      brent: list[(date, float)] optional
      etf_flow_tonnes: float | None  # weekly net, only if real
      etf_as_of: str | None
      etf_source: str | None
    """
    indicators = []
    signals = []
    confidence_bits = []

    # --- DFII10 ---
    dfii = series_last_and_changes(raw.get("dfii10"))
    if dfii:
        z = _z_score(dfii.get("chg_5d") or 0.0, dfii.get("hist_1d_changes") or [])
        # use 5d change magnitude vs hist of 1d is imperfect; better z on 5d if enough
        hist5 = []
        ser = raw.get("dfii10") or []
        ser = sorted(ser, key=lambda x: x[0])
        for i in range(len(ser) - 1, 5, -1):
            hist5.append(ser[i][1] - ser[i - 5][1])
            if len(hist5) >= 60:
                break
        z5 = _z_score(dfii.get("chg_5d") or 0.0, hist5) if hist5 else z
        sc = _z_to_score(z5 if z5 is not None else z, invert=True)
        indicators.append({
            "id": "DFII10",
            "name": "بازده واقعی ۱۰ساله (TIPS)",
            "source": "FRED",
            "series_id": "DFII10",
            "value": dfii["value"],
            "unit": "%",
            "observation_date": dfii["observation_date"],
            "chg_1d": dfii.get("chg_1d"),
            "chg_5d": dfii.get("chg_5d"),
            "chg_20d": dfii.get("chg_20d"),
            "quality": "verified",
        })
        signals.append({"id": "DFII10", "score": sc, "label": _label(sc), "why": "↑ واقعی معمولاً فشار روی طلا (invert)"})
        confidence_bits.append(1.0)
    else:
        confidence_bits.append(0.0)

    # --- DGS10 / T10YIE control ---
    dgs = series_last_and_changes(raw.get("dgs10"))
    if dgs:
        indicators.append({
            "id": "DGS10",
            "name": "بازده اسمی ۱۰ساله",
            "source": "FRED",
            "series_id": "DGS10",
            "value": dgs["value"],
            "unit": "%",
            "observation_date": dgs["observation_date"],
            "chg_5d": dgs.get("chg_5d"),
            "quality": "verified",
        })

    t10 = series_last_and_changes(raw.get("t10yie"))
    if t10:
        indicators.append({
            "id": "T10YIE",
            "name": "تورم سربه‌سر ۱۰ساله",
            "source": "FRED",
            "series_id": "T10YIE",
            "value": t10["value"],
            "unit": "%",
            "observation_date": t10["observation_date"],
            "quality": "verified",
        })

    # consistency note
    if dfii and dgs and t10:
        approx = dgs["value"] - t10["value"]
        gap = abs(approx - dfii["value"])
        indicators.append({
            "id": "CHECK",
            "name": "کنترل DFII10 ≈ DGS10 − T10YIE",
            "source": "derived",
            "value": gap,
            "unit": "pp gap",
            "observation_date": dfii["observation_date"],
            "note": "شکاف فنی/نقدشوندگی طبیعی است؛ فقط کنترل سازگاری",
            "quality": "derived",
        })

    # --- Dollar index ---
    dol = series_last_and_changes(raw.get("dxy_or_dollar"))
    sid = raw.get("dollar_series_id") or "DTWEXBGS"
    if dol:
        ser = raw.get("dxy_or_dollar") or []
        ser = sorted(ser, key=lambda x: x[0])
        hist5 = []
        for i in range(len(ser) - 1, 5, -1):
            hist5.append(ser[i][1] - ser[i - 5][1])
            if len(hist5) >= 60:
                break
        z5 = _z_score(dol.get("chg_5d") or 0.0, hist5) if hist5 else None
        sc = _z_to_score(z5, invert=True)
        name = "شاخص دلار DXY" if sid == "DXY" else "شاخص گسترده دلار (نه DXY)"
        indicators.append({
            "id": sid,
            "name": name,
            "source": "Yahoo" if sid == "DXY" else "FRED",
            "series_id": sid,
            "value": dol["value"],
            "unit": "index",
            "observation_date": dol["observation_date"],
            "chg_1d": dol.get("chg_1d"),
            "chg_5d": dol.get("chg_5d"),
            "chg_20d": dol.get("chg_20d"),
            "quality": "verified",
        })
        signals.append({"id": sid, "score": sc, "label": _label(sc), "why": "↑ دلار معمولاً فشار روی طلا"})
        confidence_bits.append(1.0)
    else:
        confidence_bits.append(0.0)

    # --- ETF (optional real only) ---
    etf = raw.get("etf_flow_tonnes")
    if etf is not None and raw.get("etf_source"):
        # without history, mild score by sign only and mark low confidence
        sc = 1 if etf > 0 else (-1 if etf < 0 else 0)
        indicators.append({
            "id": "ETF_FLOW",
            "name": "جریان خالص ETF طلا",
            "source": raw.get("etf_source"),
            "value": etf,
            "unit": "tonnes (net)",
            "observation_date": raw.get("etf_as_of") or "",
            "quality": "external",
            "note": "هفتگی/ماهانه — به‌عنوان روزانه نمایش داده نشود",
        })
        signals.append({"id": "ETF_FLOW", "score": sc, "label": _label(sc), "why": "ورود/خروج سرمایه سرمایه‌گذاری"})
        confidence_bits.append(0.6)
    else:
        indicators.append({
            "id": "ETF_FLOW",
            "name": "جریان ETF طلا",
            "source": "WGC (pending)",
            "value": None,
            "unit": "tonnes",
            "quality": "missing",
            "note": "بدون داده واقعی وارد امتیاز نمی‌شود",
        })
        confidence_bits.append(0.0)

    # macro score = average of available signal scores (not inventing geo)
    scores = [s["score"] for s in signals]
    if scores:
        avg = sum(scores) / len(scores)
        # map avg to int outlook
        if avg >= 1.2:
            total = 2
        elif avg >= 0.35:
            total = 1
        elif avg <= -1.2:
            total = -2
        elif avg <= -0.35:
            total = -1
        else:
            total = 0
    else:
        total = 0

    conf = sum(confidence_bits) / max(len(confidence_bits), 1)

    return {
        "indicators": indicators,
        "signals": signals,
        "macro_score": total,
        "macro_label": _label(total),
        "confidence": round(conf, 2),
        "retrieved_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "disclaimer": (
            "امتیاز از تغییر نسبی داده نسبت به سابقه کوتاه‌مدت است؛ پیش‌بینی قیمت نیست. "
            "ژئوپلیتیک دستی در این نسخه وارد امتیاز نمی‌شود."
        ),
    }


def macro_to_html(m: dict[str, Any]) -> str:
    ind_rows = []
    for i in m.get("indicators") or []:
        val = i.get("value")
        val_s = "—" if val is None else (("%+.3f" % val) if isinstance(val, float) and abs(val) < 50 else str(val))
        if isinstance(val, float) and i.get("unit") == "%":
            val_s = "%.3f" % val
        chg = i.get("chg_5d")
        chg_s = "—" if chg is None else ("%+.3f" % chg)
        ind_rows.append(
            "<tr><td><b>%s</b><div style='font-size:11px;opacity:.75'>%s · %s</div></td>"
            "<td style='direction:ltr;text-align:left'>%s %s</td>"
            "<td style='direction:ltr;text-align:left'>%s</td>"
            "<td>%s</td><td style='font-size:11px'>%s</td></tr>"
            % (
                i.get("name") or i.get("id"),
                i.get("source") or "",
                i.get("series_id") or "",
                val_s,
                i.get("unit") or "",
                chg_s,
                i.get("observation_date") or "",
                i.get("quality") or "",
            )
        )
    sig_rows = []
    for s in m.get("signals") or []:
        c = "#0d9f4f" if s["score"] > 0 else ("#d92d20" if s["score"] < 0 else "#4a5568")
        sig_rows.append(
            "<tr><td>%s</td><td style='color:%s;font-weight:800'>%+d</td><td>%s</td><td style='font-size:12px'>%s</td></tr>"
            % (s["id"], c, s["score"], s["label"], s.get("why") or "")
        )

    conf_pct = int(100 * (m.get("confidence") or 0))
    return (
        "<section class='k-engine' id='gold-macro' style='margin:18px 0'>"
        "<h2>موتور کلان طلا <small>داده واقعی · قانون‌مند</small></h2>"
        "<div style='display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin-bottom:12px'>"
        "<div style='padding:12px 16px;border-radius:10px;border:1px solid #e5eaf1;background:#f6f8fb'>"
        "<div style='font-size:11px;opacity:.8'>Gold Macro Score</div>"
        "<div style='font-size:28px;font-weight:800'>%+d</div>"
        "<div>%s</div></div>"
        "<div style='padding:12px 16px;border-radius:10px;border:1px solid #e5eaf1;background:#f6f8fb'>"
        "<div style='font-size:11px;opacity:.8'>Confidence</div>"
        "<div style='font-size:28px;font-weight:800'>%d%%</div>"
        "<div>کیفیت و پوشش داده</div></div>"
        "<div style='font-size:12px;opacity:.85;max-width:420px'>%s<br><span style='opacity:.7'>دریافت: %s</span></div>"
        "</div>"
        "<h3 style='font-size:14px;margin:10px 0 6px'>لایه داده (Raw)</h3>"
        "<div style='overflow-x:auto'><table style='width:100%%;border-collapse:collapse;font-size:13px'>"
        "<thead><tr><th>شاخص</th><th>مقدار</th><th>Δ۵روز</th><th>تاریخ مشاهده</th><th>کیفیت</th></tr></thead>"
        "<tbody>%s</tbody></table></div>"
        "<h3 style='font-size:14px;margin:14px 0 6px'>لایه سیگنال</h3>"
        "<div style='overflow-x:auto'><table style='width:100%%;border-collapse:collapse;font-size:13px'>"
        "<thead><tr><th>محرک</th><th>امتیاز</th><th>برچسب</th><th>منطق</th></tr></thead>"
        "<tbody>%s</tbody></table></div>"
        "<p class='note' style='font-size:12px;margin-top:10px'>ETF فقط با داده واقعی WGC وارد امتیاز می‌شود. "
        "شاخص دلار اگر DTWEXBGS باشد با نام مستقل (نه DXY) نشان داده می‌شود.</p>"
        "</section>"
    ) % (
        m.get("macro_score", 0),
        m.get("macro_label") or "",
        conf_pct,
        m.get("disclaimer") or "",
        m.get("retrieved_at") or "",
        "".join(ind_rows) or "<tr><td colspan='5'>داده FRED/دلار در این اجرا نبود</td></tr>",
        "".join(sig_rows) or "<tr><td colspan='4'>سیگنالی نبود</td></tr>",
    )
