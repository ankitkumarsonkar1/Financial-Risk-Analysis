"""VaR backtesting, portfolio optimiser and market data. Standard library only."""
import csv, json, math, os, random, re, statistics as st, time, urllib.error, urllib.parse, urllib.request
from risk import returns

ROOT = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(ROOT, "cache")

# ---------- VaR backtesting ----------
def chi2_p(lr):
    """p-value of a chi-square statistic with 1 degree of freedom."""
    return math.erfc(math.sqrt(max(lr, 0) / 2))

def _ll(k, n, p):
    """Bernoulli log-likelihood: k events in n trials."""
    return (k * math.log(p) if k else 0) + ((n - k) * math.log(1 - p) if n - k else 0)

def kupiec(x, n, p):
    """Is the NUMBER of exceptions consistent with the expected rate p?"""
    return chi2_p(-2 * (_ll(x, n, p) - _ll(x, n, x / n)))

def christoffersen(hits):
    """Are exceptions independent, or do they come in clusters?"""
    c = [[0, 0], [0, 0]]
    for a, b in zip(hits, hits[1:]):
        c[a][b] += 1
    n0, n1 = sum(c[0]), sum(c[1])
    total = n0 + n1
    pi = (c[0][1] + c[1][1]) / total
    split = (_ll(c[0][1], n0, c[0][1] / n0) if n0 else 0) + (_ll(c[1][1], n1, c[1][1] / n1) if n1 else 0)
    return chi2_p(-2 * (_ll(c[0][1] + c[1][1], total, pi) - split))

def zone(x, n, p):
    """Basel traffic light: how surprising is this many exceptions or more."""
    cdf = sum(math.exp(math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1) + _ll(k, n, p))
              for k in range(x + 1))
    return "Green" if cdf < .95 else "Yellow" if cdf < .9999 else "Red"

def backtest(prices, conf, window):
    r = returns(prices)
    if len(r) < window + 60:
        raise ValueError(f"Need at least {window + 61} prices for a {window}-day window")
    p = 1 - conf
    z = st.NormalDist().inv_cdf(conf)
    var = {"Historical": [], "Parametric": [], "EWMA": []}
    ewma = st.pvariance(r[:window])
    for x in r[:window]:
        ewma = .94 * ewma + .06 * x * x
    for t in range(window, len(r)):
        past = r[t - window:t]                     # only data known before day t
        k = max(1, int(window * p))
        var["Historical"].append(-sorted(past)[k - 1])
        var["Parametric"].append(z * st.stdev(past) - st.mean(past))
        var["EWMA"].append(z * math.sqrt(ewma))
        ewma = .94 * ewma + .06 * r[t] * r[t]
    real = r[window:]
    n = len(real)
    results = []
    for name, series in var.items():
        hits = [int(x < -v) for x, v in zip(real, series)]
        count = sum(hits)
        kp, ip = kupiec(count, n, p), christoffersen(hits)
        total, running = 0, []
        for h in hits:
            total += h
            running.append(total)
        results.append({"method": name, "exceptions": count, "rate": round(count / n * 100, 2),
                        "kupiec": round(kp, 4), "independence": round(ip, 4), "zone": zone(count, n, p),
                        "pass": kp >= .05 and ip >= .05, "var": [round(-v * 100, 3) for v in series],
                        "cumulative": running})
    return {"days": n, "expected": round(n * p, 1), "returns": [round(x * 100, 3) for x in real], "methods": results}

# ---------- portfolio optimiser ----------
def _moments(rets):
    mean = [st.mean(x) for x in rets]
    n = len(rets[0])
    cov = [[sum((a - ma) * (b - mb) for a, b in zip(x, y)) / (n - 1) for y, mb in zip(rets, mean)]
           for x, ma in zip(rets, mean)]
    return mean, cov

def _perf(w, mean, cov):
    ret = sum(a * b for a, b in zip(w, mean)) * 252
    var = sum(w[i] * w[j] * cov[i][j] for i in range(len(w)) for j in range(len(w))) * 252
    vol = math.sqrt(max(var, 0))
    return ret * 100, vol * 100, ret / vol if vol else 0

def optimize(assets):
    """Choose weights on the first 70% of days, then check them on the last 30%."""
    names = list(assets)
    rets = [returns(assets[n]) for n in names]
    cut = int(len(rets[0]) * .7)
    if len(rets[0]) - cut < 20:
        raise ValueError("Need at least 70 prices per asset to optimise")
    train = _moments([x[:cut] for x in rets])
    test = _moments([x[cut:] for x in rets])
    rnd = random.Random(42)
    k = len(names)
    tries = [[float(i == j) for j in range(k)] for i in range(k)] + [[1 / k] * k]
    for _ in range(4000):
        raw = [rnd.expovariate(1) ** rnd.choice((1, 2)) for _ in range(k)]
        tries.append([x / sum(raw) for x in raw])
    scored = [(w, _perf(w, *train)) for w in tries]
    picks = {"Max Sharpe": max(scored, key=lambda s: s[1][2])[0],
             "Min risk": min(scored, key=lambda s: s[1][1])[0],
             "Equal weight": [1 / k] * k}
    out = []
    for name, w in picks.items():
        a, b = _perf(w, *train), _perf(w, *test)
        out.append({"name": name, "weights": [round(x * 100, 1) for x in w],
                    "train": {"return": round(a[0], 2), "volatility": round(a[1], 2), "sharpe": round(a[2], 2)},
                    "test": {"return": round(b[0], 2), "volatility": round(b[1], 2), "sharpe": round(b[2], 2)}})
    return {"names": names, "portfolios": out, "train_days": cut, "test_days": len(rets[0]) - cut,
            "cloud": [{"x": round(p[1], 2), "y": round(p[0], 2)} for _, p in scored[::6]]}

# ---------- market data ----------
def parse_yahoo(data):
    res = data["chart"]["result"][0]
    ind = res["indicators"]
    close = ind["adjclose"][0]["adjclose"] if ind.get("adjclose") else ind["quote"][0]["close"]
    offset = res["meta"].get("gmtoffset", 0)
    rows = [(time.strftime("%Y-%m-%d", time.gmtime(t + offset)), round(c, 4))
            for t, c in zip(res["timestamp"], close) if c]
    return {"dates": [d for d, _ in rows], "prices": [c for _, c in rows], "currency": res["meta"].get("currency", "")}

def market(symbol, span):
    symbol = symbol.strip().upper()
    if symbol == "SAMPLE":
        with open(os.path.join(ROOT, "data", "sample_AAPL.csv"), newline="") as f:
            rows = list(csv.DictReader(f))
        return {"dates": [r["Date"] for r in rows], "prices": [float(r["Close"]) for r in rows],
                "currency": "USD", "source": "Bundled sample: real Apple (AAPL) prices, 2015 to 2017"}
    if not re.fullmatch(r"[A-Z0-9^][A-Z0-9.\-=&^]{0,19}", symbol):
        raise ValueError("Enter a symbol such as RELIANCE.NS, TCS.NS, ^NSEI or AAPL")
    if span not in ("1y", "2y", "5y"):
        raise ValueError("Range must be 1y, 2y or 5y")
    cached = os.path.join(CACHE, re.sub(r"[^A-Z0-9]", "_", symbol) + f"_{span}.json")
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}"
           f"?range={span}&interval=1d")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=12) as r:
            out = parse_yahoo(json.load(r))
        if not out["prices"]:
            raise ValueError("empty")
        out["source"] = f"Yahoo Finance, fetched {time.strftime('%d-%m-%Y %H:%M')}"
        os.makedirs(CACHE, exist_ok=True)
        with open(cached, "w") as f:
            json.dump(out, f)
        return out
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise ValueError(f"Symbol {symbol} not found. NSE symbols end in .NS, BSE in .BO")
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        pass
    if os.path.exists(cached):
        with open(cached) as f:
            out = json.load(f)
        out["source"] = "OFFLINE COPY: " + out["source"]
        return out
    raise ValueError("Could not get data. Check your internet, or load SAMPLE")
