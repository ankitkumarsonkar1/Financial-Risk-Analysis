import hashlib, hmac, json, math, os, secrets, sqlite3, time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import advanced
import risk

ROOT = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(ROOT, "static")
SESSIONS = {}          # token -> (email, expiry)
FAILS = {}             # email -> (count, locked_until)
TTL = 3600

# Only these files are served (no path traversal)
FILES = {
    "/static/style.css": ("style.css", "text/css"),
    "/static/common.js": ("common.js", "text/javascript"),
    "/static/auth.js": ("auth.js", "text/javascript"),
    "/static/app.js": ("app.js", "text/javascript"),
    "/static/advanced.js": ("advanced.js", "text/javascript"),
    "/static/vendor/chart.umd.js": ("vendor/chart.umd.js", "text/javascript"),
}

def db():
    c = sqlite3.connect(os.path.join(ROOT, "users.db"))
    c.execute("CREATE TABLE IF NOT EXISTS users(email TEXT PRIMARY KEY, name TEXT, salt BLOB, hash BLOB)")
    c.execute("CREATE TABLE IF NOT EXISTS history(email TEXT, time TEXT, kind TEXT, result TEXT)")
    # Upgrade an older users.db
    if "value" not in [r[1] for r in c.execute("PRAGMA table_info(history)")]:
        c.execute("ALTER TABLE history ADD COLUMN value REAL")
    return c

def query(sql, args=()):
    c = db()
    try:
        with c:
            return c.execute(sql, args).fetchall()
    finally:
        c.close()

def save(email, kind, result, value):
    query("INSERT INTO history(email,time,kind,result,value) VALUES(?,?,?,?,?)",
          (email, time.strftime("%d-%m-%Y %H:%M"), kind, result, value))

def hashpw(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 600_000)

def num(x, lo, hi):
    x = float(x)
    if not math.isfinite(x) or not lo <= x <= hi:
        raise ValueError(f"Value must be between {lo} and {hi}")
    return x

def prices_of(raw):
    p = [num(x, .0001, 1e12) for x in raw]
    if not 30 <= len(p) <= 5000:
        raise ValueError("Enter 30 to 5000 prices")
    return p

class H(BaseHTTPRequestHandler):
    def send(self, code, body, ctype="application/json", cookie=None, location=None):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                         "font-src https://fonts.gstatic.com; img-src 'self' data:")
        if ctype == "application/json":
            self.send_header("Cache-Control", "no-store")
        if location:
            self.send_header("Location", location)
        if cookie:
            self.send_header("Set-Cookie", f"sid={cookie}; HttpOnly; SameSite=Strict; Path=/")
        self.end_headers()
        self.wfile.write(data)

    def file(self, name, ctype):
        with open(os.path.join(STATIC, name), "rb") as f:
            self.send(200, f.read(), ctype)

    def sid(self):
        c = SimpleCookie(self.headers.get("Cookie", ""))
        return c["sid"].value if "sid" in c else ""

    def user(self):
        s = SESSIONS.get(self.sid())
        return s[0] if s and s[1] > time.time() else None

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in FILES:
            return self.file(*FILES[path])
        user = self.user()
        if path in ("/", "/login", "/signup"):
            if user:
                return self.send(302, b"", "text/plain", location="/app")
            if path == "/":
                return self.send(302, b"", "text/plain", location="/login")
            return self.file(path[1:] + ".html", "text/html")
        if path == "/app":
            if not user:
                return self.send(302, b"", "text/plain", location="/login")
            return self.file("app.html", "text/html")
        if not path.startswith("/api/"):
            return self.send(404, {"error": "Not found"})
        if not user:
            return self.send(401, {"error": "Please log in first"})
        if path == "/api/me":
            name = query("SELECT name FROM users WHERE email=?", (user,))[0][0]
            return self.send(200, {"name": name, "email": user})
        if path == "/api/history":
            found = query("SELECT rowid,time,kind,result,value FROM history WHERE email=? ORDER BY rowid DESC LIMIT 200", (user,))
            return self.send(200, {"rows": [dict(zip(("id", "time", "kind", "result", "value"), r)) for r in found]})
        self.send(404, {"error": "Not found"})

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
            if self.headers.get("Content-Type") != "application/json" or not 0 < n < 700_000:
                return self.send(400, {"error": "Invalid request (is the file too large?)"})
            d = json.loads(self.rfile.read(n))
            if self.path in ("/api/signup", "/api/login"):
                return self.auth(d)
            if self.path == "/api/logout":
                SESSIONS.pop(self.sid(), None)
                return self.send(200, {}, cookie="; Max-Age=0")
            user = self.user()
            if not user:
                return self.send(401, {"error": "Please log in first"})
            route = getattr(self, "api_" + self.path.removeprefix("/api/").replace("/", "_"), None)
            if not self.path.startswith("/api/") or not route:
                return self.send(404, {"error": "Not found"})
            return self.send(200, route(user, d))
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError) as e:
            self.send(400, {"error": str(e)})

    def api_analyze(self, user, d):
        p = prices_of(d["prices"])
        value = num(d["value"], 1, 1e12)
        m, s = risk.analyze(p, value, num(d["confidence"], .9, .99))
        var = m["Historical VaR (1 day)"]
        save(user, "Portfolio", f"VaR Rs {var:,}", round(var / value * 100, 2))
        return {"metrics": m, "stress": s, "series": risk.series(p)}

    def api_montecarlo(self, user, d):
        p = prices_of(d["prices"])
        out = risk.montecarlo(p, num(d["value"], 1, 1e12), int(num(d["days"], 5, 252)), int(num(d["paths"], 100, 2000)))
        chance = out["summary"]["Chance of loss %"]
        save(user, "Simulation", f"Loss chance {chance}%", chance)
        return out

    def api_compare(self, user, d):
        assets = d["assets"]
        if not 2 <= len(assets) <= 6:
            raise ValueError("Enter 2 to 6 assets")
        prices = {}
        for a in assets:
            name = str(a["name"]).strip()[:30]
            if not name or name in prices:
                raise ValueError("Give each asset a different name")
            prices[name] = prices_of(a["prices"])
        if len({len(p) for p in prices.values()}) != 1:
            raise ValueError("All assets need the same number of prices")
        weights = [num(a["weight"], 0, 1000) for a in assets]
        if not sum(weights):
            raise ValueError("At least one weight must be above 0")
        out = risk.compare(prices, weights)
        save(user, "Compare", f"{len(prices)} assets, mix volatility {out['mix']['volatility']}%", out["mix"]["volatility"])
        return out

    def api_market(self, user, d):
        return advanced.market(str(d["symbol"]), str(d["range"]))

    def api_backtest(self, user, d):
        p = prices_of(d["prices"])
        return advanced.backtest(p, num(d["confidence"], .9, .99), int(num(d["window"], 50, 500)))

    def api_optimize(self, user, d):
        assets = d["assets"]
        if not 2 <= len(assets) <= 6:
            raise ValueError("Enter 2 to 6 assets")
        prices = {}
        for a in assets:
            name = str(a["name"]).strip()[:30]
            if not name or name in prices:
                raise ValueError("Give each asset a different name")
            prices[name] = prices_of(a["prices"])
        if len({len(p) for p in prices.values()}) != 1:
            raise ValueError("All assets need the same number of prices")
        return advanced.optimize(prices)

    def api_model(self, user, d):
        return risk.MODEL

    def api_credit(self, user, d):
        v = [num(x, *l) for x, l in zip(d["values"], risk.LIMITS, strict=True)]
        out = risk.credit(v)
        out["curves"] = risk.curves(v)
        save(user, "Loan", f"{out['level']} ({out['probability']}%)", out["probability"])
        return out

    def api_history_delete(self, user, d):
        if d.get("all") is True:
            query("DELETE FROM history WHERE email=?", (user,))
        else:
            query("DELETE FROM history WHERE rowid=? AND email=?", (int(d["id"]), user))
        return {}

    def api_profile(self, user, d):
        name = str(d["name"]).strip()[:60]
        if not name:
            raise ValueError("Name cannot be empty")
        query("UPDATE users SET name=? WHERE email=?", (name, user))
        return {"name": name}

    def api_password(self, user, d):
        salt, old = query("SELECT salt,hash FROM users WHERE email=?", (user,))[0]
        if not hmac.compare_digest(old, hashpw(str(d["old"]), salt)):
            raise ValueError("Current password is wrong")
        new = str(d["new"])
        if len(new) < 8:
            raise ValueError("New password needs at least 8 characters")
        salt = os.urandom(16)
        query("UPDATE users SET salt=?, hash=? WHERE email=?", (salt, hashpw(new, salt), user))
        for token, s in list(SESSIONS.items()):   # log out other devices
            if s[0] == user and token != self.sid():
                SESSIONS.pop(token, None)
        return {}

    def auth(self, d):
        email, pw = str(d["email"]).strip().lower(), str(d["password"])
        if self.path == "/api/signup":
            name = str(d["name"]).strip()[:60]
            if not name or "@" not in email or len(pw) < 8:
                raise ValueError("Enter your name, a valid email and a password of at least 8 characters")
            salt = os.urandom(16)
            try:
                query("INSERT INTO users VALUES(?,?,?,?)", (email, name, salt, hashpw(pw, salt)))
            except sqlite3.IntegrityError:
                raise ValueError("An account with this email already exists")
        else:
            count, until = FAILS.get(email, (0, 0))
            if until > time.time():
                return self.send(429, {"error": "Too many failed attempts. Try again in 5 minutes."})
            row = query("SELECT salt,hash FROM users WHERE email=?", (email,))
            if not row or not hmac.compare_digest(row[0][1], hashpw(pw, row[0][0])):
                count += 1
                FAILS[email] = (0, time.time() + 300) if count >= 5 else (count, 0)
                return self.send(401, {"error": "Wrong email or password"})
            FAILS.pop(email, None)
        token = secrets.token_urlsafe(32)
        SESSIONS[token] = (email, time.time() + TTL)
        self.send(200, {}, cookie=token)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"RiskLens is running: http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
