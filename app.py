from flask import Flask, Response
from datetime import datetime, timedelta, timezone
import generate_brief as report
import time

app = Flask(__name__)
TEHRAN = timezone(timedelta(hours=3, minutes=30))

_cache = {"html": None, "time": 0}

@app.route("/")
@app.route("/index.html")
def index():
    now = time.time()
    if _cache["html"] and (now - _cache["time"]) < 600:
        return Response(_cache["html"], mimetype="text/html; charset=utf-8")
    try:
        html, _, _ = report.build(datetime.now(TEHRAN).date())
        _cache["html"] = html
        _cache["time"] = now
        return Response(html, mimetype="text/html; charset=utf-8")
    except Exception as e:
        return f"<h1>خطا</h1><pre>{e}</pre>", 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
