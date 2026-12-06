import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import partial
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from html import unescape
from pathlib import Path
import re
from threading import Lock, Timer
import webbrowser
from news_feed import render_news
from time import monotonic
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
KALA = 'https://qeymato.com/fa/commodities'
AHAN = 'https://ahanonline.com/product-category/'
MARKET = 'https://cdn.tsetmc.com/api/ClosingPrice/GetMarketWatch?' + urlencode({
    'market': 0, 'withBestLimits': 'false', 'hEven': 0, 'RefID': 0,
    **{f'paperTypes[{index}]': index + 1 for index in range(9)}
})
INDEX = 'https://cdn.tsetmc.com/api/MarketData/GetMarketOverview/1'
TGJU = 'https://call4.tgju.org/ajax.json'
YAHOO_COPPER = 'https://query1.finance.yahoo.com/v8/finance/chart/HG%3DF?range=5d&interval=1d'
CHANNEL = os.getenv("KANIKO_STEEL_CHANNEL", "ahan_online").strip().lstrip("@")
if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{3,31}", CHANNEL):
    raise ValueError("Invalid public Telegram channel name")
TELEGRAM = f"https://t.me/s/{CHANNEL}"
DIGITS = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يك', '01234567890123456789یک')

def normalize(value):
    return ' '.join(str(value).translate(DIGITS).split())

def numeric(value):
    text = normalize(value).replace(',', '').replace('٬','').replace('٫','.').strip()
    return float(text) if re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',text) else None

def fetch(url):
    request = Request(url, headers={'User-Agent':'Mozilla/5.0 IndustryMiningGoals/1.0', 'Accept':'*/*'})
    with urlopen(request, timeout=7) as response:
        return response.read(12_000_000).decode('utf-8-sig')

class Tables(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        if tag in ('td', 'th') and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('td','th') and self.cell is not None:
            self.row.append(normalize(' '.join(self.cell)))
            self.cell = None
        if tag == 'tr' and self.row:
            self.rows.append(self.row)
            self.row = None

def commodities(html):
    results = []
    for row in Tables(html).rows:
        if len(row) < 5 or 'تومان/کیلو' not in row[0]:
            continue
        price = numeric(row[1].split('$',1)[0])
        if price:
            results.append(dict(name=row[0].split('(')[0].strip(), price=price, unit='تومان/کیلو',
                                change=row[2], reported=row[-1]))
    return results

def steel(html):
    results = []
    for row, reported in steel_rows(html):
        if (len(row) >= 5 and row[2] in ('شاخه','کیلوگرم') and
                numeric(row[0]) and numeric(row[4])):
            results.append(dict(size=row[0], delivery=row[1], unit='تومان/' + row[2], price=numeric(row[4]), reported=reported))
    return results[:12]

def tgju(html):
    data = json.loads(html)
    entries = data.get('current', data)
    keys = {'دلار آزاد':('price_dollar_rl',10), 'طلای ۱۸ عیار':('geram18',10),
            'سکه امامی':('sekee',10), 'اونس طلا':('ons',1),
            'نفت برنت':('oil_brent',1), 'نقره جهانی':('silver',1),
            'مس لندن · TGJU':('basemetal-london-copper',1)}
    result = {}
    for label,(key,scale) in keys.items():
        entry = entries.get(key, {})
        raw = entry.get('p',entry.get('price')) if isinstance(entry,dict) else entry
        price = numeric(raw)
        if price:
            result[label] = {'price':price/scale,'unit':'دلار/تن' if key=='basemetal-london-copper' else 'تومان' if scale==10 else 'دلار',
                             'reported': entry.get('ts') if isinstance(entry,dict) else None}
    return result

def stocks(html):
    result = {}
    for row in json.loads(html)['marketwatch']:
        symbol = normalize(row.get('lva',''))
        price = numeric(row.get('pDrCotVal')) or numeric(row.get('pdv'))
        previous = numeric(row.get('priceYesterday')) or numeric(row.get('py'))
        if symbol and price:
            result[symbol] = {'price':price/10,'change':round((price/previous-1)*100,2) if previous else None}
    return result

def index_value(html):
    price = numeric(json.loads(html)['marketOverview'].get('indexLastValue'))
    return {'شاخص کل': {'price': price, 'unit': 'واحد'}} if price else {}

def steel_rows(html):
    rows = Tables(html).rows
    for index, row in enumerate(rows):
        detail = rows[index + 1] if index + 1 < len(rows) else []
        match = re.search(r"14[0-9]{2}/[0-9]{1,2}/[0-9]{1,2}", " ".join(detail)) if len(detail) == 1 else None
        yield row, match.group() if match else ""

def rebar(html):
    rows = []
    for row, reported in steel_rows(html):
        if len(row) >= 4 and numeric(row[0]) and re.fullmatch(r'A[1234]', row[1], re.I):
            cell = row[3].split('آخرین', 1)[0].strip()
            price = numeric(cell)
            if price:
                rows.append(dict(size=row[0] + ' / ' + row[1], delivery=row[2],
                                 unit='تومان · واحد فروش در منبع', price=price, reported=reported))
    return rows[:12]

def yahoo_copper(html):
    result = json.loads(html)['chart']['result'][0]
    meta = result['meta']
    price = numeric(meta.get('regularMarketPrice'))
    timestamp = meta.get('regularMarketTime')
    if meta.get('symbol') != 'HG=F' or meta.get('currency') != 'USD' or not price or not timestamp:
        return {}
    prices = [value for value in result['indicators']['quote'][0]['close']
              if isinstance(value, (int, float)) and value > 0]
    return {'مس COMEX · Yahoo': {'price': price, 'unit': 'دلار/پوند',
            'reported': datetime.fromtimestamp(timestamp, timezone.utc).isoformat(),
            'series': prices, 'contract': meta.get('shortName', 'HG=F')}}

def steel_posts(html):
    posts = []
    for segment in re.split(r'(?=data-post="[^"]+/[0-9]+")', html):
        post = re.match(r'data-post="([A-Za-z0-9_]+/[0-9]+)"', segment)
        message = re.search(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>',
                            segment, re.S)
        if not post or not message:
            continue
        plain = normalize(unescape(re.sub(r"<[^>]+>", " ", message.group(1))))
        if re.search(r"میلگرد|تیرآهن|تیر آهن", plain):
            published = re.search(r'<time[^>]+datetime="([^"]+)"', segment)
            posts.append({"title": plain[:170], "url": "https://t.me/" + post.group(1),
                          "reported": published.group(1) if published else ""})
    return posts[-3:][::-1]

SOURCES = {
    'telegram': (TELEGRAM, steel_posts),
    'copper': (YAHOO_COPPER, yahoo_copper),
    'kala': (KALA, commodities),
    'rebar': (AHAN + quote('میلگرد/قیمت-میلگرد') + '/', rebar),
    'beam': (AHAN + quote('تیرآهن-و-هاش/تیرآهن') + '/', steel),
    'tgju': (TGJU, tgju), 'stocks': (MARKET, stocks), 'index': (INDEX, index_value)
}

def collect(key, source):
    url, parse = source
    try:
        data = parse(fetch(url))
        if data:
            return dict(data=data, url=url, fetched=datetime.now(timezone.utc).isoformat())
        return dict(url=url, error='ساختار داده یا قلم مورد انتظار پیدا نشد')
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        print(f'{key}: {error}', flush=True)
        return dict(url=url, error='دریافت یا خواندن داده ممکن نشد')

STEEL_KEYS = ("rebar", "beam", "telegram")
MARKET_KEYS = tuple(key for key in SOURCES if key not in STEEL_KEYS)
market_lock, steel_lock = Lock(), Lock()
attempted_at, cached = {}, {}
INTERVALS = {'tgju': 15, 'stocks': 30, 'index': 30, 'kala': 60,
             'rebar': 30, 'beam': 30, 'copper': 60, 'telegram': 120}

def snapshot(keys=MARKET_KEYS):
    with (steel_lock if keys == STEEL_KEYS else market_lock):
        now = monotonic()
        due = [key for key in keys if key not in attempted_at or
               now - attempted_at[key] >= INTERVALS[key]]
        if due:
            with ThreadPoolExecutor(max_workers=len(due)) as pool:
                futures = {key: pool.submit(collect, key, SOURCES[key]) for key in due}
                for key, job in futures.items():
                    response = job.result()
                    attempted_at[key] = monotonic()
                    if 'error' in response and key in cached and 'data' in cached[key]:
                        cached[key] = {**cached[key], 'error': response['error']}
                    else:
                        cached[key] = response
        return {key: cached[key] for key in keys}

news_lock = Lock()
news_cached = None
news_checked = float("-inf")

def news():
    global news_cached, news_checked
    with news_lock:
        if monotonic() - news_checked >= 300:
            news_cached = render_news()
            news_checked = monotonic()
        return news_cached

class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        if self.path == "/index.html":
            self.send_header("Cache-Control", "no-store")
        super().end_headers()


    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/':
            self.path = '/index.html'
            return super().do_GET()
        if path == '/favicon.ico':
            self.send_response(204)
            self.end_headers()
            return
        if path == '/api/news':
            body = news().encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path in ('/api/prices', '/api/steel'):
            keys = STEEL_KEYS if path == '/api/steel' else MARKET_KEYS
            body = json.dumps(snapshot(keys), ensure_ascii=False).encode()
            self.send_response(200)
            self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--host', default='127.0.0.1')
    cli.add_argument('--port', type=int, default=8765)
    cli.add_argument("--open", action="store_true")
    options = cli.parse_args()
    with ThreadingHTTPServer((options.host,options.port),partial(Handler,directory=str(ROOT))) as server:
        print(f'شرکت صنعت و معدن اهداف: http://{options.host}:{options.port}',flush=True)
        if options.open:
            Timer(0.2, webbrowser.open, args=(f"http://127.0.0.1:{server.server_port}/",)).start()
        server.serve_forever()
