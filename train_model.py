"""Train the loan default model on real LendingClub loans. Pure Python, no pip.

    python train_model.py      # writes model.json

Method: logistic regression fitted by Newton's method on an 80% training split.
The remaining 20% is never used for fitting and gives every reported metric.
"""
import csv, gzip, json, math, os, random

ROOT = os.path.dirname(os.path.abspath(__file__))
FEATURES = ["Debt to income %", "Missed payments (2 years)", "Credit used %", "Years employed",
            "Loan / annual income %", "60-month term"]

def load():
    rows = []
    with gzip.open(os.path.join(ROOT, "data", "loans.csv.gz"), "rt", newline="") as f:
        for r in csv.DictReader(f):
            if any(v == "" for v in r.values()) or float(r["annual_inc"]) <= 0:
                continue   # skip incomplete rows
            rows.append(([float(r["dti"]), float(r["delinq_2yrs"]), float(r["revol_util"]), float(r["emp_length"]),
                          float(r["loan_amnt"]) / float(r["annual_inc"]) * 100, 1.0 if r["term"] == "60" else 0.0],
                         int(r["bad_loan"])))
    return rows

def solve(a, b):
    """Gaussian elimination with partial pivoting."""
    n = len(b)
    m = [row + [v] for row, v in zip(a, b)]
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(m[k][i]))
        m[i], m[p] = m[p], m[i]
        for k in range(i + 1, n):
            f = m[k][i] / m[i][i]
            m[k] = [x - f * y for x, y in zip(m[k], m[i])]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (m[i][n] - sum(m[i][j] * x[j] for j in range(i + 1, n))) / m[i][i]
    return x

def sigmoid(t):
    return 1 / (1 + math.exp(-t))

def fit(X, y, steps=8):
    n = len(X[0])
    w = [0.0] * n
    for step in range(steps):
        g = [0.0] * n
        h = [[0.0] * n for _ in range(n)]
        for x, t in zip(X, y):
            p = sigmoid(sum(i * j for i, j in zip(w, x)))
            e, s = p - t, p * (1 - p)
            for i in range(n):
                g[i] += e * x[i]
                sx = s * x[i]
                for j in range(i, n):
                    h[i][j] += sx * x[j]
        for i in range(n):
            for j in range(i):
                h[i][j] = h[j][i]
        delta = solve(h, g)
        w = [a - d for a, d in zip(w, delta)]
        print(f"  step {step + 1}: change {max(map(abs, delta)):.6f}")
    return w

def confusion(scores, y, threshold):
    c = {"tp": 0, "fp": 0, "tn": 0, "fn": 0}
    for p, t in zip(scores, y):
        yes = p >= threshold
        c[("tp" if t else "fp") if yes else ("fn" if t else "tn")] += 1
    return c

def metrics(c):
    tp, fp, tn, fn = c["tp"], c["fp"], c["tn"], c["fn"]
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    specificity = tn / (tn + fp) if tn + fp else 0
    return {"accuracy": (tp + tn) / (tp + fp + tn + fn), "precision": precision, "recall": recall,
            "specificity": specificity, "balanced_accuracy": (recall + specificity) / 2,
            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0}

def roc(scores, y):
    """ROC curve points and area under it."""
    pos = sum(y)
    neg = len(y) - pos
    pairs = sorted(zip(scores, y), reverse=True)
    tp = fp = 0
    area, last_f, last_t, points = 0.0, 0.0, 0.0, [(0.0, 0.0)]
    for i, (p, t) in enumerate(pairs):
        tp += t
        fp += 1 - t
        if i + 1 == len(pairs) or pairs[i + 1][0] != p:
            f, r = fp / neg, tp / pos
            area += (f - last_f) * (r + last_t) / 2
            last_f, last_t = f, r
            if f - points[-1][0] >= .02 or i + 1 == len(pairs):
                points.append((f, r))
    return [{"x": round(a, 4), "y": round(b, 4)} for a, b in points], area

def main():
    rows = load()
    random.Random(7).shuffle(rows)
    cut = int(len(rows) * .8)
    train, test = rows[:cut], rows[cut:]
    n = len(FEATURES)
    mean = [sum(x[i] for x, _ in train) / len(train) for i in range(n)]
    scale = [math.sqrt(sum((x[i] - mean[i]) ** 2 for x, _ in train) / len(train)) for i in range(n)]
    prep = lambda x: [1.0] + [(v - m) / s for v, m, s in zip(x, mean, scale)]
    print(f"Training on {len(train):,} loans, testing on {len(test):,}")
    Xtr, ytr = [prep(x) for x, _ in train], [t for _, t in train]
    w = fit(Xtr, ytr)
    score = lambda X: [sigmoid(sum(i * j for i, j in zip(w, x))) for x in X]
    # The decision threshold is picked on TRAINING data only
    str_ = score(Xtr)
    threshold = max((t / 100 for t in range(5, 51)),
                    key=lambda t: metrics(confusion(str_, ytr, t))["balanced_accuracy"])
    Xte, yte = [prep(x) for x, _ in test], [t for _, t in test]
    ste = score(Xte)
    curve, auc = roc(ste, yte)
    table = []
    for t in sorted({.1, .15, .2, .25, .3, .4, .5, threshold}):
        c = confusion(ste, yte, t)
        table.append({"threshold": t, **c, **metrics(c)})
    order = sorted(zip(ste, yte))
    deciles = []
    for d in range(10):
        part = order[d * len(order) // 10:(d + 1) * len(order) // 10]
        deciles.append({"predicted": round(sum(p for p, _ in part) / len(part) * 100, 2),
                        "actual": round(sum(t for _, t in part) / len(part) * 100, 2)})
    model = {
        "features": FEATURES, "mean": mean, "scale": scale, "bias": w[0], "weights": w[1:],
        "threshold": threshold, "base_rate": sum(ytr) / len(ytr),
        "train_size": len(train), "test_size": len(test),
        "baseline_accuracy": 1 - sum(yte) / len(yte), "auc": auc, "roc": curve,
        "table": table, "deciles": deciles,
        "source": "LendingClub loans (h2oai/app-consumer-loan on GitHub)",
    }
    with open(os.path.join(ROOT, "model.json"), "w") as f:
        json.dump(model, f, indent=1)
    best = next(r for r in table if r["threshold"] == threshold)
    print(f"Threshold {threshold}  AUC {auc:.3f}  accuracy {best['accuracy']:.3f}  "
          f"recall {best['recall']:.3f}  precision {best['precision']:.3f}")
    print("Confusion matrix:", {k: best[k] for k in ("tn", "fp", "fn", "tp")})
    print("Weights:", dict(zip(FEATURES, [round(v, 3) for v in w[1:]])))

if __name__ == "__main__":
    main()
