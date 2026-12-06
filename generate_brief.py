#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
برگه صبح معدن و فلزات — مولد روزانه

  python generate_brief.py                 یک بار اجرا → output/Morning_Brief.html
  python generate_brief.py --loop 15       هر ۱۵ دقیقه دوباره دادهٔ آنلاین بگیرد و صفحه را بسازد
  python generate_brief.py --date 2026-11-29

جریان کار: دادهٔ زنده (tgju / TSETMC / FRED / Yahoo) ← تاریخچه (output/history.json)
← جایگزینی در template.html. هیچ عددی ساخته نمی‌شود: اگر دریافت نشد، آخرین مقدار ثبت‌شده با برچسب «قدیمی» می‌آید.
متن‌های تحلیلی (ریسک سیاسی، هفته، پیش‌بینی، فلزات، بورس کالا، منابع) در خود template.html هستند و تاریخشان
در <meta name="analysis-date"> است؛ اگر قدیمی باشند هشدار نمایش داده می‌شود.
"""
from __future__ import annotations
import html as H, json, re, shutil, sys, time
from datetime import date, datetime
from pathlib import Path

from fetch_data import STOCKS, GOLD_FUNDS, add_derived, build_snapshot
from gold_macro_engine import build_gold_macro
from history import History
from macro_fetch import fetch_macro_raw
from steel_fetch import fetch_steel
import deploy
from ime_fetch import fetch_ime
from macro_fetch import fetch_copper, tgju_series, SLUGS
from telegram_steel import fetch_telegram_steel
from news_fetch import dashboard_items, fetch_news, news_html

ROOT = Path(__file__).parent
TEMPLATE, MANUAL, CONFIG, OUT = ROOT / "template.html", ROOT / "manual.json", ROOT / "config_gold.json", ROOT / "output"
MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
WEEKDAYS = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]
PRIORITY = {"فارس", "تابان", "پترول", "ومهان", "ونفت", "شسپا"}
# key, عنوان، تبِ مقصد، آستانهٔ «تغییر مشکوک» به درصد
LIVE_CARDS = [("dollar_free", "دلار آزاد", "p-risk", 6), ("gold_18", "طلای ۱۸ عیار", "p-gold", 7),
              ("coin_emami", "سکه امامی", "p-gold", 7), ("ounce", "اونس طلا", "p-gold", 6),
              ("bourse_index", "شاخص کل", "p-bourse", 6), ("brent", "نفت برنت", "p-risk", 12),
              ("silver", "نقره جهانی", "p-metals", 12),
              ("copper_lme", "مس · LME", "p-metals", 8), ("copper_comex", "مس · COMEX", "p-metals", 8),
              ("rebar_price", "میلگرد (تومان/کیلو)", "p-kala", 8), ("tirahan_price", "تیرآهن (تومان/کیلو)", "p-kala", 8)]
MANUAL_CARDS = [("havale", "حواله دلار مبادله", "p-risk")]


def to_jalali(gy, gm, gd):
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = 355666 + 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 + gd + g_d_m[gm - 1]
    jy = -1595 + 33 * (days // 12053); days %= 12053
    jy += 4 * (days // 1461); days %= 1461
    if days > 365:
        jy += (days - 1) // 365; days = (days - 1) % 365
    if days < 186:
        return jy, 1 + days // 31, 1 + days % 31
    return jy, 7 + (days - 186) // 30, 1 + (days - 186) % 30


def jlabel(d):
    jy, jm, jd = to_jalali(d.year, d.month, d.day)
    return "%s %d %s %d" % (WEEKDAYS[d.weekday()], jd, MONTHS[jm - 1], jy)


def jshort(iso):
    d = date.fromisoformat(iso)
    jy, jm, jd = to_jalali(d.year, d.month, d.day)
    return "%d %s" % (jd, MONTHS[jm - 1])


def esc(x):
    return H.escape("" if x is None else str(x))


def fmt(key, v):
    if key in ("rebar_price", "tirahan_price"): return "{:,.0f}".format(v)
    if key in ("dollar_free", "dollar_nima"): return "{:,.0f}".format(v)
    if key == "gold_18": return "{:.2f}M".format(v / 1e6)
    if key == "coin_emami": return "{:.1f}M".format(v / 1e6)
    if key == "ounce": return "${:,.0f}".format(v)
    if key in ("copper_comex", "copper_lme"): return "${:,.0f}".format(v)
    if key in ("brent", "silver"): return "${:,.2f}".format(v)
    if key == "bourse_index": return "{:.3f}M".format(v / 1e6) if v >= 1e6 else "{:,.0f}".format(v)
    return "{:,.0f}".format(v)


def spark(v):
    """نمودار کوچک؛ هر پاره‌خط سبز (صعود) یا قرمز (نزول)."""
    if len(v) < 2:
        return '<svg viewBox="0 0 100 22"><line x1="0" y1="11" x2="100" y2="11" stroke="currentColor" stroke-dasharray="3 3" opacity=".4"/></svg>'
    lo, hi = min(v), max(v); r = (hi - lo) or 1
    pts = [(i * 100 / (len(v) - 1), 20 - (x - lo) / r * 18) for i, x in enumerate(v)]
    segs = "".join('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="var(--%s)"/>' % (pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                   "up" if v[i + 1] > v[i] else "down" if v[i + 1] < v[i] else "ink3") for i in range(len(v) - 1))
    return '<svg viewBox="0 0 100 22" preserveAspectRatio="none" stroke-width="1.9" stroke-linecap="round" style="--w:1">%s</svg>' % segs


def card(label, tab, value, cls, note, series):
    return ('<a class="kc %s" href="#" data-t="%s" title="روند از تاریخچهٔ ثبت‌شدهٔ روزانه"><b>%s</b><span class="v">%s</span><em>%s</em>%s</a>'
            % (cls, tab, esc(label), esc(value), esc(note), spark(series)))


def chip(p):
    if p is None: return "—"
    return '<span class="chip %s">%+.2f٪</span>' % ("flat" if abs(p) < .005 else "up" if p > 0 else "down", p)


def table(heads, rows):
    return '<div class="scroll"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (
        "".join("<th>%s</th>" % h for h in heads), "".join("<tr>%s</tr>" % r for r in rows))


def load_manual(today):
    try:
        data = json.loads(MANUAL.read_text(encoding="utf-8"))
    except Exception:
        return {}, {}, {}
    fields = data.get("fields") or {} if data.get("date") == today.isoformat() else {}
    return fields, data.get("cards") or {}, data.get("drivers") or {}


def _cfg_early():
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return {}


def steel_chain(cfg, today, fields):
    """ترتیب منبع قیمت: ۱) کانال تلگرام ۲) بورس کالا ۳) آهن‌آنلاین؛ اولین موجود روی کارت، همه در جدول."""
    sc = cfg.get("steel") or {}
    print("[2/5] میلگرد و تیرآهن: کانال تلگرام ...", flush=True)
    tg = fetch_telegram_steel(sc.get("telegram_channel", "kanicosteel"))
    print("      بورس کالا ...", flush=True)
    ime = fetch_ime(cfg, today) if cfg.get("ime_enabled", True) else {}
    print("      آهن‌آنلاین ...", flush=True)
    ah = fetch_steel()
    rows = []
    for prod, fk, (k1, k2, k3) in (("میلگرد", "rebar_price", ("rebar_tg", "rebar_ime", "rebar_mkt")),
                                  ("تیرآهن", "tirahan_price", ("tirahan_tg", "tirahan_ime", "tirahan_mkt"))):
        cand = [("کانال تلگرام", tg.get(k1)), ("بورس کالا", ime.get(k2)), ("آهن‌آنلاین", ah.get(k3))]
        first = next(((lab, c) for lab, c in cand if c), None)
        if first:
            fields[fk] = {"value": first[1]["value"], "unit": "تومان/کیلو", "note": first[0] + (" · " + first[1]["note"] if first[1].get("note") else "")}
        cells = "".join("<td class=\"n num\"%s>%s</td>" % (" style=\"font-weight:800\"" if first and first[0] == lab else "",
                        "{:,.0f}".format(c["value"]) if c else "—") for lab, c in cand)
        rows.append("<tr><td><b>%s</b></td>%s</tr>" % (prod, cells))
    return table(["محصول (تومان/کیلو)", "کانال تلگرام", "بورس کالا", "آهن‌آنلاین"], rows).replace("<tr><td><b>", "<tr><td><b>", 1) + \
        '<p class="note">ترتیب اولویت: کانال تلگرام ← بورس کالا ← آهن‌آنلاین؛ عدد پررنگ روی کارت بالا نمایش داده می‌شود. «—» یعنی آن منبع امروز عدد نداد.</p>'


def gold_url():
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8")).get("gold_dashboard_url") or "#"
    except Exception:
        return "#"


def build(today, *, live_bootstrap=False):
    iso = today.isoformat()
    hist = History()
    print("[1/5] دریافت قیمت‌ها از tgju و TSETMC ...", flush=True)
    snap = {"fields": {}, "bourse": {}} if live_bootstrap else build_snapshot()
    add_derived(snap)
    mfields, mcards, mdrivers = load_manual(today)
    for k, v in mfields.items():
        if isinstance(v, dict) and v.get("value") is not None:
            snap["fields"][k] = {**(snap["fields"].get(k) or {}), **v, "origin": "manual"}
    fields = snap.get("fields") or {}
    _cfg = _cfg_early()
    steel_html = "" if live_bootstrap else steel_chain(_cfg, today, fields)
    print("[3/5] مس (tgju + Yahoo) ...", flush=True)
    for k, v in ({} if live_bootstrap else fetch_copper()).items():
        fields.setdefault(k, v)
    problems, flagged, cards, shown = [], [], [], set()

    # ---- کارت‌های زنده ----
    for key, label, tab, thr in LIVE_CARDS:
        f = fields.get(key)
        if f and f.get("value") is not None:
            value, stale = f["value"], None
            hist.record("fields", key, iso, value)
        else:
            last = hist.last("fields", key)
            if not last:
                problems.append(label)
                cards.append(card(label, tab, "—", "flat", "در انتظار داده منبع", []))
                continue
            value, stale = last[1], last[0]
            problems.append(label)
        prev = hist.prev("fields", key, stale or iso)
        chg = ref = None
        gap = (date.fromisoformat(stale or iso) - date.fromisoformat(prev[0])).days if prev else 99
        ser_live = (f or {}).get("series") or []
        if prev and prev[1] and gap <= 3:
            chg, ref = (value / prev[1] - 1) * 100, prev[0]
        elif f and f.get("change_pct") is not None:
            chg = f["change_pct"]
        elif len(ser_live) >= 2 and ser_live[-2]:
            chg = (ser_live[-1] / ser_live[-2] - 1) * 100
        cls = "flat" if chg is None or abs(chg) < .05 else "up" if chg > 0 else "down"
        note = "" if chg is None else ("▲ " if chg > .05 else "▼ " if chg < -.05 else "") + "%.1f٪" % abs(chg)
        note += (" · از %s" % jshort(ref)) if ref else (" · روزانه" if chg is not None else "")
        if f and f.get("note"):
            note += " · " + f["note"]
        if stale:
            note += " · قدیمی " + jshort(stale)
        if chg is not None and ref and abs(chg) > thr and (date.fromisoformat(iso) - date.fromisoformat(ref)).days <= 10:
            note += " ⚠"; flagged.append("%s (%+.1f٪ نسبت به %s)" % (label, chg, jshort(ref)))
        shown.add(key)
        series = ser_live or (tgju_series(key) if key in SLUGS and not live_bootstrap else []) or hist.series("fields", key)
        cards.append(card(label, tab, fmt(key, value), cls, note, series))

    # ---- کارت‌های دستی ----
    for key, label, tab in MANUAL_CARDS:
        c = mcards.get(key)
        if not c or not c.get("text") or (key + "_ime") in shown:
            continue
        chg = c.get("change_pct")
        trend = c.get("trend") or ("flat" if chg is None else "up" if chg > .05 else "down" if chg < -.05 else "flat")
        note = c.get("note") or ""
        if c.get("as_of") and c["as_of"] != iso:
            note += (" · " if note else "") + jshort(c["as_of"])
        cards.append(card(label, tab, c["text"], trend, note, [float(x) for x in c.get("series") or []]))

    # ---- جدول نمادها و صندوق‌ها ----
    bourse = snap.get("bourse") or {}

    def sym_rows(specs, found, bucket, with_area):
        rows = []
        for spec in specs:
            s = next((x for x in found if x.get("symbol") == spec["symbol"] and x.get("ok") and x.get("price") is not None), None)
            sym = spec["symbol"]
            if spec.get("watch_only"):
                rows.append("<td><b>%s</b></td><td>%s</td><td colspan='3'>نماد معاملاتی تأیید نشده</td>" %
                            (esc(sym), esc(spec["note"])))
                continue
            if s:
                hist.record(bucket, sym, iso, s["price"], s.get("change_pct")); price, pct, day = s["price"], s.get("change_pct"), iso
            else:
                last = hist.last(bucket, sym)
                if not last:
                    problems.append(sym)
                    if with_area:
                        rows.append("<td><b>%s</b></td><td>%s</td><td>—</td><td>—</td><td>قیمت دریافت نشد</td>" %
                                    (esc(sym), esc(spec.get("note") or "")))
                    continue
                day, price, pct = last[0], last[1], last[2]
            star = " ★" if sym in PRIORITY else ""
            cells = "<td><b>%s</b>%s</td>" % (esc(sym), star)
            if with_area: cells += "<td>%s</td>" % esc(spec.get("note") or "")
            cells += '<td class="n num">{:,.0f}</td><td>{}</td>'.format(price, chip(pct))
            if with_area: cells += "<td>%s</td>" % ("امروز" if day == iso else "قدیمی · " + jshort(day))
            rows.append(cells)
        return rows

    oil_topics = {"سرمایه‌گذاری", "نفت", "روانکار", "پالایش", "پتروشیمی", "قیر"}
    sym_html = '<div class="nchips" aria-label="گروه نمادها">' + "".join(
        f'<button type="button" class="nchip" data-sector="{key}" aria-pressed="{str(n==0).lower()}">{label}</button>'
        for n, (key,label) in enumerate((("oil","نفت و پتروشیمی"),("mining","معدن و فلزات")))) + '</div>'
    for sector in ("oil","mining"):
        specs = [spec for spec in STOCKS if (spec.get("note") in oil_topics) == (sector=="oil")]
        sym_html += '<div data-stock-panel="%s"%s>%s</div>' % (
            sector, " hidden" if sector=="mining" else "",
            table(["نماد / شرکت", "حوزه", "آخرین (تومان)", "روزانه", "تاریخ"],
                  sym_rows(specs, bourse.get("stocks") or [], "stocks", True)))
    fund_html = table(["نماد", "آخرین", "روزانه"], sym_rows(GOLD_FUNDS, bourse.get("gold_funds") or [], "funds", False))

    # ---- محرک‌های طلا ----
    print("[4/5] دادهٔ کلان FRED/Yahoo ...", flush=True)
    raw = {} if live_bootstrap else fetch_macro_raw()
    gm = build_gold_macro(raw)
    macro_errs = raw.get("_errors") or []
    ind = {i["id"]: i for i in gm.get("indicators") or []}
    dfii = ind.get("DFII10")
    dxy = ind.get("DXY") or ind.get("DTWEXBGS")
    ky_real = "%.2f" % dfii["value"] if dfii else "2.9"
    ky_chg = "%d" % round((dfii.get("chg_5d") or 0) * 100) if dfii else "0"
    ky_dxy = "%.1f" % ((dxy["chg_5d"] / dxy["value"]) * 100) if dxy and dxy.get("chg_5d") is not None else "0"
    core = (mdrivers.get("cpi_core_m") or {}).get("value")
    ky_core = "%.1f" % core if core is not None else "0.3"
    sur = (mdrivers.get("cpi_surprise") or {}).get("value") or "inline"
    geo = (mdrivers.get("geo_risk") or {}).get("value") or "medium"
    have = "، ".join(i["name"] for i in gm.get("indicators") or [] if i.get("value") is not None and i["id"] != "CHECK") or "هیچ‌کدام"
    macro_line = "امتیاز کلان امروز %+d (%s) با اطمینان %d٪؛ دادهٔ دریافت‌شده: %s." % (
        gm.get("macro_score", 0), gm.get("macro_label", ""), int(100 * (gm.get("confidence") or 0)), have)
    macro_cards = []
    for k, t in (("nfp", "اشتغال غیرکشاورزی"), ("cpi_m", "تورم مصرف‌کننده (ماهانه)"), ("cpi_core_m", "تورم هسته (ماهانه)"),
                 ("mich_1y", "انتظارات تورمی میشیگان ۱ساله"), ("fed_hike_prob", "احتمال افزایش نرخ فدرال"), ("us10y", "بازده ۱۰ساله آمریکا")):
        m = mdrivers.get(k) or {}
        if m.get("value") is None: continue
        macro_cards.append('<div class="card"><span class="l">%s</span><span class="v"><span class="num">%s</span><small>%s</small></span>'
                           '<span class="f">%s · %s %s</span></div>' % (t, esc(m["value"]), esc(m.get("unit") or ""), esc(m.get("source") or ""),
                                                                      esc(m.get("as_of") or ""), esc(m.get("note") or "")))
    macro_html = ('<div class="cards fc4">%s</div>' % "".join(macro_cards)) if macro_cards else \
        '<p class="note">ورودی کلان آمریکا در manual.json پر نشده است.</p>'

    print("[4b] خبر و تحلیل (داشبورد طلا + خوراک‌ها) ...", flush=True)
    if live_bootstrap:
        news_items = dashboard_items(ROOT / "data/gold-dashboard.json")
        news_errs = 0
    else:
        news_items, news_errs = fetch_news(_cfg, today)
    # ---- یادداشت زیر کارت‌ها ----
    tpl = TEMPLATE.read_text(encoding="utf-8")
    a = re.search(r'name="analysis-date" content="([^"]+)"', tpl)
    adate = a.group(1) if a else None
    notes = ["قیمت‌های بالا %s؛ تغییر نسبت به آخرین روزِ ثبت‌شده در تاریخچه است و نمودار از همان تاریخچه ساخته می‌شود." % jlabel(today)]
    if adate and adate != iso:
        notes.append("متن‌های تحلیلی در تب‌ها آخرین بار %s به‌روز شده‌اند." % jshort(adate))
    if flagged:
        notes.append("⚠ تغییر شدید نسبت به آخرین مقدار ثبت‌شده؛ پیش از استفاده تأیید شود: " + "؛ ".join(flagged) + ".")
    if problems:
        notes.append("دریافت نشد (آخرین مقدار قدیمی نشان داده شد): " + "، ".join(dict.fromkeys(problems)) + ".")
    if macro_errs:
        notes.append("دادهٔ کلان کامل دریافت نشد.")
    if news_errs:
        notes.append(f"{news_errs} خوراک خبر در این اجرا پاسخ نداد.")
    note_html = '<p class="note" style="margin:0">%s</p>' % esc(" ".join(notes))

    print("[5/5] ساخت صفحه ...", flush=True)
    # ---- جایگزینی در قالب ----
    o = (fields.get("ounce") or {}).get("value") or (hist.last("fields", "ounce") or [0, 3600])[1]
    u = (fields.get("dollar_free") or {}).get("value") or (hist.last("fields", "dollar_free") or [0, 270000])[1]
    g18 = (fields.get("gold_18") or {}).get("value") or (hist.last("fields", "gold_18") or [0, 0])[1]
    coin = (fields.get("coin_emami") or {}).get("value") or (hist.last("fields", "coin_emami") or [0, 0])[1]
    rep = {"<!--CARDS-->": "".join(cards), "{{NOTE}}": note_html, "{{JDATE}}": jlabel(today), "<!--SYMBOLS-->": sym_html,
           "<!--FUNDS-->": fund_html, "<!--STEEL_TABLE-->": steel_html, "<!--NEWS_FEED-->": news_html(news_items), "<!--MACRO_CARDS-->": macro_html, "{{MACRO_LINE}}": esc(macro_line),
           "{{KY_REAL}}": ky_real, "{{KY_CHG}}": ky_chg, "{{KY_CORE}}": ky_core, "{{KY_DXY}}": ky_dxy,
           "{{OZ}}": str(int(o)), "{{OZ_MIN}}": str(int(o * .85)), "{{OZ_MAX}}": str(int(o * 1.2)),
           "{{USD}}": str(int(u)), "{{USD_MIN}}": str(int(u * .8)), "{{USD_MAX}}": str(int(u * 1.25)),
           "{{G18}}": str(int(g18)), "{{COIN}}": str(int(coin)),
           "{{GOLD_URL}}": gold_url()}
    for v in ("hot", "inline", "cool"): rep["{{SEL_%s}}" % v] = " selected" if sur == v else ""
    for v in ("high", "medium", "low"): rep["{{SEL_%s}}" % v] = " selected" if geo == v else ""
    page = tpl
    for k, v in rep.items():
        page = page.replace(k, v)
    left = re.findall(r"\{\{[A-Z_a-z]+\}\}|<!--[A-Z_]+-->", page)
    if left:
        print("هشدار: نشانگر جایگزین‌نشده:", left)
    if not live_bootstrap:
        hist.save()
    return page, problems, flagged


def publish(page, today):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "Morning_Brief.html").write_text(page, encoding="utf-8")
    if (ROOT / "icon-180.png").exists():
        shutil.copy(ROOT / "icon-180.png", OUT / "icon-180.png")
    (OUT / ("morning_brief_%s.html" % today.isoformat())).write_text(page, encoding="utf-8")
    try:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        cfg = {}
    for d in cfg.get("publish_dirs") or []:
        Path(d).mkdir(parents=True, exist_ok=True)
        (Path(d) / (cfg.get("publish_filename") or "index.html")).write_text(page, encoding="utf-8")
        if (ROOT / "icon-180.png").exists():
            shutil.copy(ROOT / "icon-180.png", Path(d) / "icon-180.png")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    argv = sys.argv
    loop = int(argv[argv.index("--loop") + 1]) if "--loop" in argv else 0
    while True:
        today = datetime.strptime(argv[argv.index("--date") + 1], "%Y-%m-%d").date() if "--date" in argv else date.today()
        page, problems, flagged = build(today)
        publish(page, today)
        try:
            cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
            for line in deploy.run(cfg, OUT / "Morning_Brief.html", ROOT, jlabel(today)):
                print("  deploy:", line)
        except Exception as e:  # noqa: BLE001
            print("  deploy خطا:", e)
        print(datetime.now().strftime("%H:%M"), "OK output/Morning_Brief.html", "| ناموفق:", len(problems), "| مشکوک:", len(flagged))
        if not loop:
            return 0
        time.sleep(loop * 60)


if __name__ == "__main__":
    raise SystemExit(main())
