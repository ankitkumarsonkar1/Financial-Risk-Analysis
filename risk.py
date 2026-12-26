import json, math, os, random, statistics as st

def returns(p):
    return [b / a - 1 for a, b in zip(p, p[1:])]

def drawdowns(prices):
    peak, out = prices[0], []
    for p in prices:
        peak = max(peak, p)
        out.append(round((p / peak - 1) * 100, 2))
    return out

def histogram(data, bins=30):
    lo, hi = min(data), max(data)
    w = (hi - lo) / bins or 1
    counts = [0] * bins
    for x in data:
        counts[min(int((x - lo) / w), bins - 1)] += 1
    return {"mids": [round(lo + w * (i + .5), 2) for i in range(bins)], "counts": counts}

def series(prices):
    r = returns(prices)
    vol = [None] * min(20, len(prices)) + [
        round(st.stdev(r[i - 20:i]) * math.sqrt(252) * 100, 2) for i in range(20, len(r) + 1)]
    months = [round((prices[min(i + 21, len(prices) - 1)] / prices[i] - 1) * 100, 2)
              for i in range(0, len(prices) - 1, 21)]
    return {
        "prices": prices,
        "returns": [round(x * 100, 3) for x in r],
        "drawdown": drawdowns(prices),
        "volatility": vol,
        "histogram": histogram([x * 100 for x in r]),
        "months": months,
    }

def montecarlo(prices, value, days, paths):
    r = returns(prices)
    mu, sd = st.mean(r), st.stdev(r)
    rnd = random.Random(42)
    all_paths = []
    for _ in range(paths):
        v, path = value, [value]
        for _ in range(days):
            v *= max(0, 1 + rnd.gauss(mu, sd))
            path.append(v)
        all_paths.append(path)
    cols = [sorted(c) for c in zip(*all_paths)]
    bands = {f"p{q}": [round(c[int(q / 100 * (paths - 1))]) for c in cols] for q in (5, 25, 50, 75, 95)}
    final = cols[-1]
    return {
        "bands": bands,
        "samples": [[round(x) for x in p] for p in all_paths[:25]],
        "histogram": histogram(final),
        "summary": {
            "Median final value": round(final[paths // 2]),
            "Worst 5% value": round(final[int(.05 * (paths - 1))]),
            "Best 5% value": round(final[int(.95 * (paths - 1))]),
            "Chance of loss %": round(sum(x < value for x in final) / paths * 100, 1),
        },
    }

def correlation(a, b):
    ma, mb = st.mean(a), st.mean(b)
    den = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    return round(sum((x - ma) * (y - mb) for x, y in zip(a, b)) / den, 2) if den else 0

def compare(assets, weights):
    """assets: {name: prices}, all the same length"""
    names = list(assets)
    rets = {n: returns(assets[n]) for n in names}
    total = sum(weights)
    mix = [sum(w / total * rets[n][i] for n, w in zip(names, weights)) for i in range(len(rets[names[0]]))]
    mixed = [100]
    for x in mix:
        mixed.append(mixed[-1] * (1 + x))

    def stats(prices):
        r = returns(prices)
        sd = st.stdev(r)
        return {
            "return": round(st.mean(r) * 252 * 100, 2),
            "volatility": round(sd * math.sqrt(252) * 100, 2),
            "sharpe": round(st.mean(r) / sd * math.sqrt(252), 2) if sd else 0,
            "drawdown": round(-min(drawdowns(prices)), 2),
            "var": round(max(0, -sorted(r)[max(1, int(len(r) * .05)) - 1]) * 100, 2),
        }

    return {
        "names": names,
        "weights": [round(w / total * 100, 1) for w in weights],
        "stats": [stats(assets[n]) for n in names],
        "mix": stats(mixed),
        "growth": [[round(p / assets[n][0] * 100, 2) for p in assets[n]] for n in names],
        "mixGrowth": [round(p, 2) for p in mixed],
        "corr": [[correlation(rets[a], rets[b]) for b in names] for a in names],
    }

def analyze(prices, value, conf):
    r = returns(prices)
    mu, sd = st.mean(r), st.stdev(r)
    k = max(1, int(len(r) * (1 - conf)))
    tail = sorted(r)[:k]
    z = st.NormalDist().inv_cdf(conf)
    rnd = random.Random(42)
    sim = sorted(rnd.gauss(mu, sd) for _ in range(10000))
    peak, dd = prices[0], 0
    for p in prices:
        peak = max(peak, p)
        dd = max(dd, 1 - p / peak)
    down = math.sqrt(sum(min(x, 0) ** 2 for x in r) / len(r))
    out = sum(1 for x in r if x < mu - 2.5 * sd)
    loss = lambda x: round(max(0, -x) * value)
    return {
        "Historical VaR (1 day)": loss(tail[-1]),
        "Parametric VaR (1 day)": loss(mu - z * sd),
        "Monte Carlo VaR (1 day)": loss(sim[int(10000 * (1 - conf))]),
        "Expected Shortfall": loss(st.mean(tail)),
        "Annual volatility %": round(sd * math.sqrt(252) * 100, 2),
        "Sharpe ratio (risk-free 0)": round(mu / sd * math.sqrt(252), 2) if sd else 0,
        "Sortino ratio": round(mu / down * math.sqrt(252), 2) if down else 0,
        "Max drawdown %": round(dd * 100, 2),
        "Unusual fall days": out,
    }, {f"Market falls {s}%": round(value * s / 100) for s in (10, 20, 35)}

# Credit model: logistic regression trained on REAL LendingClub loans (see train_model.py)
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.json")) as f:
    MODEL = json.load(f)
NAMES = MODEL["features"]

# dti, missed payments, credit used, years employed, annual income, loan amount, term
LIMITS = [(0, 100), (0, 50), (0, 150), (0, 60), (1, 1e12), (1, 1e12), (36, 60)]

def _features(v):
    dti, late, used, years, income, amount, term = v
    return [dti, late, used, min(years, 10), min(amount / income * 100, 100), 1.0 if term >= 60 else 0.0]

def _prob(v):
    c = [w*(x-m)/s for w, x, m, s in zip(MODEL["weights"], _features(v), MODEL["mean"], MODEL["scale"])]
    return 1/(1+math.exp(-(MODEL["bias"]+sum(c)))), c

def curves(v):
    """How the probability changes when one factor varies and the rest stay fixed."""
    ranges = [range(0, 41, 2), range(0, 11), range(0, 101, 5), range(0, 11)]
    return [{"name": n, "x": list(r), "y": [round(_prob(v[:i] + [x] + v[i+1:])[0]*100, 1) for x in r]}
            for i, (n, r) in enumerate(zip(NAMES, ranges))]

def credit(v):
    p, c = _prob(v)
    return {"probability": round(p*100, 1),
            "level": "Low" if p < .12 else "Medium" if p < .25 else "High",
            "factors": dict(zip(NAMES, [round(i, 2) for i in c]))}
