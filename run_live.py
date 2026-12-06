"""Serve the Claude-layout report with automatic market refresh."""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Thread, Timer
import time
from urllib.parse import urlsplit
import webbrowser
from http.server import ThreadingHTTPServer

import generate_brief as report
from live_sources import Handler

ROOT = Path(__file__).resolve().parent
PREFIX = '<script src="/live-update.js"></script>'
TEHRAN = timezone(timedelta(hours=3, minutes=30))
page = b""

def refresh_report():
    global page
    while True:
        try:
            html, _, _ = report.build(datetime.now(TEHRAN).date())
            page = html.encode()
        except Exception as error:
            print(f"Report background refresh failed: {error}", flush=True)
        time.sleep(300)

class LiveHandler(Handler):
    def reply(self, body, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ("/", "/index.html", "/Morning_Brief.html"):
            self.reply(page.replace(b"<!-- live-addon -->", PREFIX.encode()),
                       "text/html; charset=utf-8")
        elif path == "/live-update.js":
            self.reply((ROOT / "live-update.js").read_bytes(), "text/javascript; charset=utf-8")
        elif path == "/icon-180.png":
            self.reply((ROOT / "icon-180.png").read_bytes(), "image/png")
        else:
            super().do_GET()

def main():
    global page
    cli = argparse.ArgumentParser()
    cli.add_argument("--port", type=int, default=8767)
    cli.add_argument("--open", action="store_true")
    args = cli.parse_args()
    page = report.build(datetime.now(TEHRAN).date(), live_bootstrap=True)[0].encode()
    with ThreadingHTTPServer(("127.0.0.1",args.port),LiveHandler) as web:
        url = f"http://127.0.0.1:{web.server_port}/"
        print(f"شرکت صنعت و معدن اهداف Live: {url}",flush=True)
        Thread(target=refresh_report,daemon=True).start()
        if args.open:
            Timer(0.2,webbrowser.open,args=(url,)).start()
        web.serve_forever()

if __name__ == "__main__":
    main()
