# -*- coding: utf-8 -*-
"""انتشار برگه برای گوشی: کپی در مخزن Git (Cloudflare Pages / GitHub Pages) + پیام تلگرام اختیاری.
تنظیم در config_gold.json ← "deploy". هر مرحله‌ای که تنظیم نشده باشد رد می‌شود."""
from __future__ import annotations
import shutil, subprocess
from pathlib import Path
import requests


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8")


def run(cfg: dict, page_path: Path, root: Path, today_label: str) -> list[str]:
    log = []
    dep = (cfg or {}).get("deploy") or {}
    repo = dep.get("git_repo_dir")
    if repo:
        repo = Path(repo)
        shutil.copy(page_path, repo / "index.html")
        if (root / "icon-180.png").exists():
            shutil.copy(root / "icon-180.png", repo / "icon-180.png")
        for item in dep.get("extra_files") or []:      # مثلاً داشبورد طلا → gold/index.html
            src, dst = Path(item["src"]), repo / item["dst"]
            if src.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(src, dst)
            else:
                log.append("فایل پیدا نشد: %s" % src)
        _git(repo, "add", "-A")
        if _git(repo, "status", "--porcelain").stdout.strip():
            c = _git(repo, "commit", "-m", "برگه صبح " + today_label)
            p = _git(repo, "push")
            log.append("git push: " + ("OK" if p.returncode == 0 else "خطا: " + (p.stderr or c.stderr)[:300]))
        else:
            log.append("git: تغییری نبود")
    tg = dep.get("telegram") or {}
    if tg.get("token") and tg.get("chat_id") and dep.get("site_url"):
        try:
            for cid in [x for x in str(tg["chat_id"]).replace(" ", "").split(",") if x]:
                r = requests.post("https://api.telegram.org/bot%s/sendMessage" % tg["token"],
                                  json={"chat_id": cid, "text": "برگه صبح %s\n%s" % (today_label, dep["site_url"])}, timeout=20)
                log.append("telegram %s: %s" % (cid, r.status_code))
        except Exception as e:  # noqa: BLE001
            log.append("telegram خطا: %s" % e)
    return log
