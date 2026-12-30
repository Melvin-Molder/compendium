"""Who may open the site: a password, an OpenID Connect service (Pocket ID, Authentik, Keycloak...), both, or no login at all. Standard library only.

Anything set up wrong keeps the site closed, never open. Forgot the password: delete login.json in the data folder, or start with LOGIN=none."""
import base64, hashlib, hmac, json, os, secrets, threading, time, urllib.parse, urllib.request

env = lambda k: os.environ.get(k, "").strip()
OFF = env("LOGIN").lower() == "none"
ISSUER, CLIENT, SECRET = env("OIDC_ISSUER"), env("OIDC_CLIENT_ID"), env("OIDC_CLIENT_SECRET")
USERS = {x.strip() for x in env("OIDC_USERS").split(",") if x.strip()}
NAME = env("OIDC_NAME") or "single sign-on"
URL = env("PUBLIC_URL").rstrip("/")
OPEN = {"/healthz", "/manifest.json", "/icon.svg", "/login", "/api/login", "/oidc/start", "/oidc/callback"}      # reachable without signing in
DAYS, COOKIE, FLOW = 90, "compendium", "compendium_signin"
SHORTEST = 10
core = None         # server.py
_lock, _hashing = threading.Lock(), threading.Lock()
_flows, _wrong = {}, {}


class No(Exception):
    """Refused; the text is for the visitor."""


# ---------------------------------------------------------------- what is set up

def safe(u):
    p = urllib.parse.urlsplit(u or "")
    return p.scheme == "https" and bool(p.hostname) or p.scheme == "http" and p.hostname in ("127.0.0.1", "localhost", "::1")


def problem():
    """What is wrong with the single sign-on settings, if anything."""
    if not CLIENT:
        return ""
    if not safe(ISSUER):
        return "OIDC_ISSUER must be an https address."
    if urllib.parse.urlsplit(URL).scheme not in ("http", "https") or not urllib.parse.urlsplit(URL).hostname:
        return "PUBLIC_URL is missing: the address you open Compendium at."
    return "" if USERS else "OIDC_USERS is missing: who may sign in."


def path():
    return os.path.join(os.path.dirname(core.DB), "login.json")


def saved():
    """What was picked on the page: {}, {"none": true} or {"password": ...}. A damaged file is an error, so the site stays closed."""
    try:
        with open(path()) as f:
            d = json.load(f)
    except FileNotFoundError:
        return {}
    except ValueError:
        d = None
    if not isinstance(d, dict) or not (d.get("none") is True or isinstance(d.get("password"), str)):
        raise ValueError("login.json in the data folder is damaged")
    return d


def save(d):
    tmp = path() + ".new"
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(d, f)
    os.replace(tmp, path())


def mode():
    """off: no login. new: nothing picked yet. on: sign in first."""
    if OFF:
        return "off"
    d = saved()
    if d.get("password") or CLIENT:
        return "on"
    return "off" if d.get("none") else "new"


def state(h=None):
    d = {} if OFF else saved()
    return {"mode": mode(), "fixed": OFF, "password": bool(d.get("password")), "oidc": NAME if CLIENT and not OFF else "", "problem": "" if OFF else problem(),
            "shortest": SHORTEST, **({"how": (session(h) or {}).get("how", "")} if h else {})}


# ---------------------------------------------------------------- sessions

digest = lambda t: hashlib.sha256(t.encode()).hexdigest()


def cookie(h, name):
    for part in (h.headers.get("Cookie") or "").split(";"):
        k, _, x = part.strip().partition("=")
        if k == name:
            return x
    return ""


def session(h):
    """The visitor's session, if it still counts."""
    t = cookie(h, COOKIE)
    if not 20 < len(t) < 100:
        return None
    r = core.db().execute("select * from login where id=?", (digest(t),)).fetchone()
    now = time.time()
    if not r or r["seen"] < now - DAYS * 86400:
        return None
    if not (CLIENT and not problem() and may(r["sub"], r["email"]) if r["how"] == "oidc" else saved().get("password")):
        return None
    if r["seen"] < now - 86400:         # still in use: another 90 days
        with core.db() as c:
            c.execute("update login set seen=? where id=?", (int(now), r["id"]))
        h.fresh = t
    return dict(r)


def allowed(h, p):
    return p in OPEN or mode() == "off" or (mode() == "on" and bool(session(h)))


def https(h):
    if (h.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower() == "https":
        return True
    return URL.startswith("https://") and (h.headers.get("Host") or "").lower() == urllib.parse.urlsplit(URL).netloc.lower()


def bake(h, name, value, age):
    return f"{name}={value}; Path=/; Max-Age={age}; HttpOnly; SameSite=Lax" + ("; Secure" if https(h) else "")


def begin(h, how, sub="", email=""):
    """A new session; gives the cookie for it."""
    t, now = secrets.token_urlsafe(32), int(time.time())
    with core.db() as c:
        c.execute("delete from login where seen<? or id=?", (now - DAYS * 86400, digest(cookie(h, COOKIE))))
        c.execute("insert into login values(?,?,?,?,?,?)", (digest(t), how, sub, email, now, now))
    return bake(h, COOKIE, t, DAYS * 86400)


# ---------------------------------------------------------------- password

def scrypt(p, salt):
    with _hashing:          # one at a time: each takes 16 MB
        return hashlib.scrypt(p.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def hashed(p):
    if not isinstance(p, str) or len(p) < SHORTEST or len(p) > 500:
        raise No(f"The password needs at least {SHORTEST} characters.")
    salt = secrets.token_bytes(16)
    return salt.hex() + ":" + scrypt(p, salt).hex()


def check(h, p):
    """Raises No unless p is the password. After 10 wrong ones in 15 minutes from one address, nothing more is tried for a while."""
    who, now = h.client_address[0], time.time()
    with _lock:
        for k in [k for k, x in _wrong.items() if x[-1] < now - 900]:
            del _wrong[k]
        tries = _wrong[who] = [t for t in _wrong.get(who, []) if t > now - 900] + [now]     # counted before trying, so many at once don't slip through
        if len(tries) > 10:
            tries.pop()
            raise No("Too many wrong passwords. Try again in 15 minutes.")
    salt, _, want = (saved().get("password") or ":").partition(":")
    if not want or not isinstance(p, str) or len(p) > 500 or not hmac.compare_digest(scrypt(p, bytes.fromhex(salt)).hex(), want):
        raise No("That password isn’t right.")
    with _lock:
        _wrong.pop(who, None)


def post(h, d):
    """Everything the page can do about signing in. Gives (answer, cookie or None)."""
    do, m = d.get("do"), mode()
    if do == "in" and m == "on":
        check(h, d.get("password"))
        return {"ok": True}, begin(h, "password")
    if do == "out":
        with core.db() as c:
            c.execute("delete from login where id=?", (digest(cookie(h, COOKIE)),))
        return {"ok": True}, bake(h, COOKIE, "", 0)
    if do not in ("password", "none"):
        raise No("Reload the page and try again.")
    if OFF or do == "none" and CLIENT:
        raise No("This is set where Compendium is started (compose file).")
    if m == "on":
        s = session(h)
        if not s:
            raise No("Sign in first.")
        if saved().get("password"):
            check(h, d.get("old"))
    new = {"none": True} if do == "none" else {"password": hashed(d.get("password"))}
    with _lock:
        if mode() != m:         # two people picking at the same moment: the first one counts
            raise No("Someone else just set this. Reload the page.")
        save(new)
    with core.db() as c:        # a new password signs everyone else out
        c.execute("delete from login where how='password'")
    if do == "none":
        return {"ok": True}, None
    return {"ok": True}, begin(h, "password") if m != "on" or s["how"] == "password" else None


# ---------------------------------------------------------------- single sign-on

class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


web = urllib.request.build_opener(Stay)
_about = (0, None)


def fetch(url, data=None, headers=()):
    if not safe(url):
        raise ValueError("not an https address: " + str(url)[:200])
    with web.open(urllib.request.Request(url, data and urllib.parse.urlencode(data).encode(), {"Accept": "application/json", "User-Agent": "compendium", **dict(headers)}), timeout=10) as r:
        d = json.loads(r.read(1_000_000))
    if not isinstance(d, dict):
        raise ValueError("unexpected answer")
    return d


def about():
    """The addresses of the sign-in service, from its own description."""
    global _about
    if time.time() - _about[0] > 3600:
        d = fetch(ISSUER.rstrip("/") + "/.well-known/openid-configuration")
        if str(d.get("issuer", "")).rstrip("/") != ISSUER.rstrip("/"):
            raise ValueError("the service calls itself " + repr(d.get("issuer"))[:200])
        if not safe(d.get("authorization_endpoint")) or not safe(d.get("token_endpoint")):
            raise ValueError("the service gives addresses without https")
        _about = (time.time(), d)
    return _about[1]


def may(sub, email):
    """OIDC_USERS holds user ids and e-mail addresses, or * for everyone the service lets through."""
    return "*" in USERS or sub in USERS or bool(email) and email.lower() in {x.lower() for x in USERS if "@" in x}


def start(h, again):
    """Where to send the visitor to sign in, and the cookie that ties the answer to this browser."""
    if OFF or not CLIENT or problem():
        raise No("setup")
    if not again and (h.headers.get("Host") or "").lower() != urllib.parse.urlsplit(URL).netloc.lower():
        return URL + "/oidc/start?again=1", None       # the answer comes back to PUBLIC_URL, so the cookie has to be made there
    d = about()
    st, nonce, proof = (secrets.token_urlsafe(32) for _ in range(3))
    with _lock:
        now = time.time()
        for k in [k for k, x in _flows.items() if x[0] < now - 600]:
            del _flows[k]
        while len(_flows) >= 500:
            del _flows[next(iter(_flows))]
        _flows[st] = (now, nonce, proof)
    q = {"response_type": "code", "client_id": CLIENT, "redirect_uri": URL + "/oidc/callback", "scope": "openid profile email", "state": st, "nonce": nonce,
         "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(proof.encode()).digest()).decode().rstrip("="), "code_challenge_method": "S256"}
    to = d["authorization_endpoint"]
    return to + ("&" if "?" in to else "?") + urllib.parse.urlencode(q), bake(h, FLOW, st, 600)


def finish(h, a):
    """The visitor is back with a code. Gives the session cookie."""
    st = a.get("state", "")
    with _lock:
        f = _flows.pop(st, None) if st and hmac.compare_digest(st.encode(), cookie(h, FLOW).encode()) else None
    if OFF or not CLIENT or problem():
        raise No("setup")
    if not f or f[0] < time.time() - 600:
        raise No("again")
    if a.get("error") or not a.get("code"):
        print("login: the sign-in service said", repr(a.get("error", "nothing"))[:200], flush=True)
        raise No("stopped")
    d = about()
    form, head = {"grant_type": "authorization_code", "code": a["code"], "redirect_uri": URL + "/oidc/callback", "code_verifier": f[2]}, {}
    if SECRET and "client_secret_basic" in (d.get("token_endpoint_auth_methods_supported") or ["client_secret_basic"]):
        q = lambda x: urllib.parse.quote(x, safe="")
        head["Authorization"] = "Basic " + base64.b64encode(f"{q(CLIENT)}:{q(SECRET)}".encode()).decode()
    else:
        form.update({"client_id": CLIENT, **({"client_secret": SECRET} if SECRET else {})})
    t = fetch(d["token_endpoint"], form, head)
    # The token comes straight from the service over https, which stands in for checking its signature (OpenID Connect Core 3.1.3.7)
    p = t["id_token"].split(".")[1]
    c, now = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4))), time.time()
    aud = c.get("aud") if isinstance(c.get("aud"), list) else [c.get("aud")]
    if c.get("iss") != d["issuer"] or CLIENT not in aud or c.get("azp", CLIENT) != CLIENT or not hmac.compare_digest(str(c.get("nonce")).encode(), f[1].encode()) \
            or not isinstance(c.get("exp"), (int, float)) or c["exp"] < now - 60 or not isinstance(c.get("sub"), str) or not c["sub"]:
        raise ValueError("the token isn't for this sign-in")
    if "email" not in c and t.get("access_token") and d.get("userinfo_endpoint") and not may(c["sub"], ""):
        u = fetch(d["userinfo_endpoint"], headers={"Authorization": "Bearer " + str(t["access_token"])})
        if u.get("sub") == c["sub"]:
            c = {**c, "email": u.get("email"), "email_verified": u.get("email_verified")}
    email = c["email"] if isinstance(c.get("email"), str) and c.get("email_verified") is True else ""     # an address nobody checked could be anyone's
    if not may(c["sub"], email):
        print("login: refused, not in OIDC_USERS:", repr(c["sub"])[:200], "" if email else "(no confirmed e-mail address)", flush=True)
        raise No("who")
    return begin(h, "oidc", c["sub"], email)


def get(h, p, a):
    """The two addresses of single sign-on: (where to go next, cookies)."""
    try:
        if p == "/oidc/start":
            to, c = start(h, a.get("again"))
            return to, [c] if c else []
        return "/", [finish(h, a), bake(h, FLOW, "", 0)]
    except No as e:
        return "/login?e=" + str(e), []
    except Exception as e:
        print("login: single sign-on failed:", repr(e)[:300], flush=True)
        return "/login?e=failed", []


def hello():
    """For the log at the start."""
    if env("LOGIN") and not OFF:
        print("login: LOGIN can only be none; ignored", flush=True)
    if problem() and not OFF:
        print("login: single sign-on doesn't work yet.", problem(), flush=True)
    try:
        print("login:", {"off": "nobody has to sign in", "new": "not picked yet, open the page to choose", "on": "on"}[mode()], flush=True)
    except ValueError as e:
        print("login: the site stays closed,", e, flush=True)
