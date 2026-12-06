# -*- coding: utf-8 -*-
"""بات تلگرام برای برگه صبح (ایفون و اندروید).  اجرا: python telegram_bot.py
دستورها:  /brief ← دکمهٔ باز کردن برگه داخل تلگرام (Mini App) + فایل HTML   /refresh ← ساخت دوبارهٔ برگه با داده زنده
          /gold ← داشبورد طلا
تنظیم: config_gold.json ← deploy.telegram {token, chat_id}، deploy.site_url (آدرس https برگه)، gold_dashboard_url
فقط chat_id مجاز جواب می‌گیرد. تلگرام از ایران فیلتر است؛ ایفون و کامپیوتر باید VPN داشته باشند."""
import json, subprocess, sys, time
from pathlib import Path
import requests

ROOT = Path(__file__).parent
cfg = json.loads((ROOT / "config_gold.json").read_text(encoding="utf-8"))
dep = cfg.get("deploy") or {}
tg = dep.get("telegram") or {}
API = "https://api.telegram.org/bot%s/" % tg.get("token", "")
ALLOWED = {x for x in str(tg.get("chat_id", "")).replace(" ", "").split(",") if x}   # چند نفر: "111,222"
HTML = ROOT / "output" / "Morning_Brief.html"


def call(m, **kw):
    return requests.post(API + m, json=kw, timeout=40).json()


def open_button(url, text="باز کردن برگه"):
    return {"inline_keyboard": [[{"text": text, "web_app": {"url": url}}]]} if url.startswith("https://") else None


def handle(msg):
    chat = str(msg["chat"]["id"]); text = (msg.get("text") or "").split("@")[0].strip()
    if chat not in ALLOWED:
        return
    if text in ("/start", "/brief"):
        if dep.get("site_url"):
            call("sendMessage", chat_id=chat, text="برگه صبح امروز:", reply_markup=open_button(dep["site_url"]))
        if HTML.exists():
            requests.post(API + "sendDocument", data={"chat_id": chat}, files={"document": open(HTML, "rb")}, timeout=60)
    elif text == "/refresh":
        call("sendMessage", chat_id=chat, text="در حال ساخت؛ حدود ۱ تا ۳ دقیقه...")
        r = subprocess.run([sys.executable, "-u", str(ROOT / "generate_brief.py")], capture_output=True, text=True, encoding="utf-8")
        call("sendMessage", chat_id=chat, text="تمام شد." if r.returncode == 0 else "خطا:\n" + (r.stdout + r.stderr)[-600:],
             reply_markup=open_button(dep.get("site_url", "")))
    elif text == "/gold" and cfg.get("gold_dashboard_url", "").startswith("http"):
        call("sendMessage", chat_id=chat, text="داشبورد طلا:", reply_markup=open_button(cfg["gold_dashboard_url"], "باز کردن داشبورد"))


def main():
    if not tg.get("token"):
        sys.exit("deploy.telegram.token را در config_gold.json بگذارید.")
    off = 0
    print("بات روشن شد؛ برای توقف Ctrl+C")
    while True:
        try:
            for u in call("getUpdates", offset=off, timeout=30).get("result", []):
                off = u["update_id"] + 1
                if "message" in u:
                    handle(u["message"])
        except Exception as e:  # noqa: BLE001
            print("خطا:", e); time.sleep(5)


if __name__ == "__main__":
    main()
