from flask import Flask, Response
from datetime import datetime, timedelta, timezone
import generate_brief as report
import threading
import time

app = Flask(__name__)
TEHRAN = timezone(timedelta(hours=3, minutes=30))

_cache = {"html": "<h1>در حال آماده‌سازی گزارش...</h1><p>چند لحظه دیگر صفحه را رفرش کنید.</p>", "time": 0}
_lock = threading.Lock()

def build_report():
    try:
        html, _, _ = report.build(datetime.now(TEHRAN).date())
        with _lock:
            _cache["html"] = html
            _cache["time"] = time.time()
    except Exception as e:
        with _lock:
            _cache["html"] = f"<h1>خطا</h1><pre>{e}</pre>"

@app.route("/")
@app.route("/index.html")
def index():
    # اگر گزارش قدیمی است یا وجود ندارد، در پس‌زمینه بساز
    if time.time() - _cache["time"] > 300:
        threading.Thread(target=build_report, daemon=True).start()
    return Response(_cache["html"], mimetype="text/html; charset=utf-8")

if __name__ == "__main__":
    import os
    # یک‌بار در شروع هم بساز
    threading.Thread(target=build_report, daemon=True).start()
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
