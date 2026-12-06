# -*- coding: utf-8 -*-
"""تاریخچهٔ روزانه برای نمودار کوچک کارت‌ها و محاسبهٔ تغییر؛ فایل: output/history.json"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).parent
PATH = ROOT / "output" / "history.json"
SEED = ROOT / "history_seed.json"
KEEP = 120


class History:
    def __init__(self, path: Path = PATH):
        self.path = path
        self.d = {"fields": {}, "stocks": {}, "funds": {}}
        src = path if path.exists() else (SEED if SEED.exists() else None)
        if src:
            try:
                loaded = json.loads(src.read_text(encoding="utf-8"))
                for b in self.d:
                    self.d[b] = loaded.get(b, {})
            except Exception:
                pass

    def record(self, bucket, key, day, value, extra=None):
        arr = [e for e in self.d[bucket].setdefault(key, []) if e[0] != day]
        arr.append([day, value, extra])
        arr.sort(key=lambda e: e[0])
        self.d[bucket][key] = arr[-KEEP:]

    def series(self, bucket, key, n=30):
        return [e[1] for e in self.d[bucket].get(key, [])][-n:]

    def prev(self, bucket, key, day):
        older = [e for e in self.d[bucket].get(key, []) if e[0] < day]
        return (older[-1][0], older[-1][1]) if older else None

    def last(self, bucket, key):
        arr = self.d[bucket].get(key, [])
        return (arr[-1][0], arr[-1][1], arr[-1][2]) if arr else None

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.d, ensure_ascii=False), encoding="utf-8")
