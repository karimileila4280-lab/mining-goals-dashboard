"""Minimal GET client using the Python standard library."""
import json
from urllib.parse import quote, urlsplit, urlunsplit
from urllib.request import Request, urlopen

class Response:
    def __init__(self, raw, charset):
        self.raw = raw
        self.charset = charset

    @property
    def text(self):
        return self.raw.decode(self.charset or "utf-8-sig")

    def json(self):
        return json.loads(self.text)

    def raise_for_status(self):
        # urllib already raises HTTPError on unsuccessful status.
        return None

def get(url, *, headers=None, timeout=10):
    u = urlsplit(url)
    url = urlunsplit(u._replace(path=quote(u.path, safe="/%:@"), query=quote(u.query, safe="%&=+/:?")))
    with urlopen(Request(url, headers=headers or {}), timeout=timeout) as response:
        raw = response.read(16_000_001)
        if len(raw) > 16_000_000:
            raise ValueError("response too large")
        return Response(raw, response.headers.get_content_charset())
