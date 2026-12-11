import json, math, os, urllib.request
from collections import Counter
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
PIP = 0.0001
PAIRS = ["EURUSD", "GBPUSD"]


def session_date(t):
    # A trading day runs 17:00 to 17:00 New York, named after the day it ends
    return (t + timedelta(hours=7)).date()


def fetch(pair):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{pair}=X?range=1mo&interval=5m"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    bars = []
    for ts, o, h, l in zip(res["timestamp"], q["open"], q["high"], q["low"]):
        if None not in (o, h, l):
            t = datetime.fromtimestamp(ts, NY)
            bars.append((session_date(t), o, h, l))
    return bars, res["meta"]["regularMarketPrice"]


def profile(bars):
    tpo = Counter()
    for _, _, h, l in bars:
        for k in range(math.floor(l / PIP + 1e-6), math.floor(h / PIP + 1e-6) + 1):
            tpo[k] += 1
    high = max(b[2] for b in bars)
    low = min(b[3] for b in bars)
    eq = (high + low) / 2
    poc = max(tpo, key=lambda k: (tpo[k], -abs(k * PIP - eq)))
    lo = hi = poc
    total, inside = sum(tpo.values()), tpo[poc]
    bottom, top = min(tpo), max(tpo)
    while inside < 0.7 * total and (lo > bottom or hi < top):
        up = tpo[hi + 1] if hi < top else -1
        down = tpo[lo - 1] if lo > bottom else -1
        if up >= down:
            hi += 1
            inside += up
        else:
            lo -= 1
            inside += down
    return {"VAH": hi * PIP, "POC": poc * PIP, "EQ": eq, "VAL": lo * PIP}


def report(pair, today):
    bars, last = fetch(pair)
    week = today.isocalendar()[:2]
    # Skip weekend stray ticks
    past = [b for b in bars if b[0] < today and b[0].weekday() < 5]
    day = max(b[0] for b in past)
    prev_week = max(b[0].isocalendar()[:2] for b in past if b[0].isocalendar()[:2] < week)
    pd = profile([b for b in past if b[0] == day])
    pw = profile([b for b in past if b[0].isocalendar()[:2] == prev_week])
    opening = next((b[1] for b in bars if b[0] == today), last)

    lines = [f"{pair} | open ~{opening:.5f}", f"Previous day ({day:%a %d %b})"]
    lines += [f"PD{k}: {v:.5f}" for k, v in pd.items()]
    lines.append("Previous week")
    lines += [f"PW{k}: {v:.5f}" for k, v in pw.items()]
    return "\n".join(lines)


def send(text):
    url = f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/sendMessage"
    data = json.dumps({"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text}).encode()
    req = urllib.request.Request(url, data, {"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=30)


if __name__ == "__main__":
    today = session_date(datetime.now(NY))
    parts = []
    for pair in PAIRS:
        try:
            parts.append(report(pair, today))
        except Exception as e:
            parts.append(f"{pair}: could not get levels ({e})")
    send("\n\n".join(parts))
