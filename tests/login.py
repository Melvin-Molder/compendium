"""Signing in: password, single sign-on, no login, and attempts to get around them. python tests/login.py. Own empty folder, made-up sign-in service, no AI."""
import base64, http.client, json, os, re, sys, tempfile, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
D = tempfile.mkdtemp()
os.environ.update(COMPENDIUM_DB=D + "/c.db", ST_DATA=D + "/none", OLLAMA_URL="http://127.0.0.1:9")
for k in ("LOGIN", "OIDC_ISSUER", "OIDC_CLIENT_ID", "OIDC_CLIENT_SECRET", "OIDC_USERS", "PUBLIC_URL"): os.environ.pop(k, None)
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import auth, ingest, server
ingest.opened().close()
bad = 0
def is_(what, got, want=True):
    global bad
    bad += got != want; print("ok  " if got == want else "BAD ", what, "" if got == want else f"{got!r}, not {want!r}")

# a sign-in service whose answers can be bent
bend, asked = {}, {}
class Idp(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, d, code=200):
        b = json.dumps(d).encode(); self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/userinfo": return self.out({"sub": bend.get("info_sub", "u1"), "email": "reader@example.com", "email_verified": True})
        self.out({"issuer": bend.get("says", IDP), "authorization_endpoint": IDP + "/authorize", "token_endpoint": bend.get("token_at", IDP + "/token"), "userinfo_endpoint": IDP + "/userinfo"})
    def do_POST(self):
        f = {k: x[0] for k, x in urllib.parse.parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode()).items()}
        asked.clear(); asked.update(f, basic=self.headers.get("Authorization"))
        proof = base64.urlsafe_b64encode(__import__("hashlib").sha256(f["code_verifier"].encode()).digest()).decode().rstrip("=")
        if proof != asked_for["code_challenge"]: return self.out({"error": "invalid_grant"}, 400)
        c = {"iss": IDP, "aud": "comp", "sub": "u1", "exp": time.time() + 300, "nonce": asked_for["nonce"], **bend.get("claims", {})}
        e = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
        self.out({"id_token": e({"alg": "RS256"}) + "." + e(c) + ".x", "access_token": "a"})
def serve(h):
    s = ThreadingHTTPServer(("127.0.0.1", 0), h); threading.Thread(target=s.serve_forever, daemon=True).start(); return s.server_address[1]
IDP, PORT = f"http://127.0.0.1:{serve(Idp)}", serve(server.H)
SITE = f"http://127.0.0.1:{PORT}"
def ask(m, p, d=None, jar=None, **h):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=20)
    if jar: h["Cookie"] = "; ".join(f"{k}={x}" for k, x in jar.items())
    if d is not None: h.setdefault("Content_Type", "application/json")
    c.request(m, p, d if isinstance(d, (str, bytes, type(None))) else json.dumps(d), {k.replace("_", "-"): x for k, x in h.items()})
    r = c.getresponse(); b = r.read(); sc = r.headers.get_all("Set-Cookie") or []; c.close()
    if jar is not None:
        for x in sc:
            k, v = x.split(";")[0].split("=", 1); jar.pop(k, None) if "Max-Age=0" in x else jar.__setitem__(k, v)
    return r.status, b.decode("utf8", "replace"), dict(r.headers), sc
code = lambda *a, **k: ask(*a, **k)[0]
login = lambda d, jar=None, **k: ask("POST", "/api/login", d, jar, **k)
def fresh(**conf):
    for f in ("login.json",):
        if os.path.exists(D + "/" + f): os.remove(D + "/" + f)
    with server.db() as c: c.execute("delete from login")
    auth._wrong.clear(); auth._flows.clear(); auth._about = (0, None); bend.clear()
    for k, x in {"OFF": False, "ISSUER": "", "CLIENT": "", "SECRET": "", "USERS": set(), "URL": "", "NAME": "Pocket ID", **conf}.items(): setattr(auth, k, x)

# every address the server knows, read from its own code, so a new one is tested too
src = open(server.__file__, encoding="utf8").read()
paths = sorted(set(re.findall(r'(?:u\.path|self\.path|self\.path\.split\("\?"\)\[0\]) == "([^"]+)"', src)) | {"/cover/x", "/faces/ilea-a-qwen.webp", "/nothing", "//api/state", "/login/", "/api/login/", "/LOGIN", "/api/state?/login", "/login/../api/state", "/%61pi/state", "/healthz/../api/people"})
closed = [p for p in paths if p not in auth.OPEN]
is_("addresses found in the code", len(closed) > 15)

fresh(); W = "a long enough one"
is_("new: everything closed", ({code("GET", p) for p in closed if p != "/"}, {code("POST", p, {}) for p in closed}, code("GET", "/")), ({401}, {401}, 302))
is_("new: page and health open", (code("GET", "/login"), code("GET", "/healthz"), json.loads(ask("GET", "/api/login")[1])["mode"]), (200, 200, "new"))
is_("short password refused", (login({"do": "password", "password": "short"})[0], auth.mode()), (403, "new"))
is_("form from another site refused", login('{"do":"none"}', Content_Type="text/plain")[0], 400)
jar = {}; r = login({"do": "password", "password": W}, jar)
is_("password set, signed in", (r[0], code("GET", "/api/state", jar=jar), code("GET", "/", jar=jar)), (200, 200, 200))
is_("cookie is shielded", all(x in r[3][0] for x in ("HttpOnly", "SameSite=Lax", "Path=/")) and "Secure" not in r[3][0])
is_("password not readable on disk or in the session table", W in open(D + "/login.json").read() or any(jar["compendium"] in tuple(map(str, x)) for x in server.db().execute("select * from login")), False)
if os.name == "posix": is_("file only for its owner", oct(os.stat(D + "/login.json").st_mode & 0o777), "0o600")
is_("others: everything closed", ({code("GET", p) for p in closed if p != "/"}, {code("POST", p, {}) for p in closed}), ({401}, {401}))
is_("made-up cookies", {code("GET", "/api/state", jar={"compendium": x}) for x in ("", "x", "x" * 43, auth.digest(jar["compendium"]), "' or 1=1 --" * 4, "x" * 5000)}, {401})
is_("can't be set again or turned off from outside", (login({"do": "password", "password": W + "2"})[0], login({"do": "none"})[0], login({"do": "none", "old": W})[0], auth.mode()), (403, 403, 403, "on"))
is_("odd requests", (login("[]")[0], login("{")[0] in (400, 500), login({"do": "in", "password": None})[0], login({"do": "in", "password": ["x"]})[0], code("POST", "/api/ask", "x", Content_Length="-5"), login("x" * 6000)[0]), (403, True, 403, 403, 400, 400))
auth._wrong.clear()
c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=5); c.request("POST", "/api/epub", b"GET /api/state HTTP/1.1\r\n\r\n", {"Content-Type": "application/epub+zip"}); r = c.getresponse(); r.read()
is_("what is sent along isn't taken as a next request", (r.status, r.getheader("Connection")), (401, "close")); c.close()
two = {}; is_("right password", (login({"do": "in", "password": W}, two)[0], code("GET", "/api/state", jar=two)), (200, 200))
is_("over https the cookie is only for https", "Secure" in login({"do": "in", "password": W}, X_Forwarded_Proto="https")[3][0])
is_("change needs the current one", (login({"do": "password", "password": W + "2", "old": "wrong"}, dict(two))[0], login({"do": "password", "password": W + "2", "old": W}, two)[0]), (403, 200))
is_("a change signs the others out", (code("GET", "/api/state", jar=two), code("GET", "/api/state", jar=jar), login({"do": "in", "password": W})[0]), (200, 401, 403))
keep = dict(two); is_("sign out", (login({"do": "out"}, two)[0], "compendium" in two, code("GET", "/api/state", jar=keep)), (200, False, 401))
auth._wrong.clear(); got = []
ts = [threading.Thread(target=lambda: got.append(login({"do": "in", "password": "wrong"})[1])) for _ in range(25)]; [t.start() for t in ts]; [t.join() for t in ts]
is_("guessing, 25 at once", (sum("right" in x for x in got), sum("Too many" in x for x in got), "Too many" in login({"do": "in", "password": W + "2"})[1]), (10, 15, True))
auth._wrong.clear(); jar = {}; login({"do": "in", "password": W + "2"}, jar)
with server.db() as c: c.execute("update login set seen=seen-?", (5 * 86400,))
is_("used after 5 days: more time", (any("Max-Age=7776000" in x for x in ask("GET", "/api/state", jar=jar)[3]), ask("GET", "/api/state", jar=jar)[3]), (True, []))
with server.db() as c: c.execute("update login set seen=seen-?", (91 * 86400,))
is_("over after 90 days", code("GET", "/api/state", jar=jar), 401)
login({"do": "in", "password": W + "2"}, jar); is_("turned off with the password", (login({"do": "none", "old": W + "2"}, jar)[0], code("GET", "/api/state")), (200, 200))
is_("and on again", (login({"do": "password", "password": W})[0], code("GET", "/api/state")), (200, 401))
open(D + "/login.json", "w").write("{"); is_("damaged file: closed", (code("GET", "/api/state"), code("GET", "/"), login({"do": "none"})[0]), (500, 500, 500)); auth.hello()
open(D + "/login.json", "w").write("{}"); is_("empty file: closed", code("GET", "/api/state"), 500)

fresh(OFF=True); is_("LOGIN=none: open at once, nothing to pick", ({code("GET", p) for p in ("/", "/api/state", "/healthz")}, json.loads(ask("GET", "/api/state")[1])["login"]["mode"], login({"do": "password", "password": W})[0], os.path.exists(D + "/login.json")), ({200}, "off", 403, False))

SSO = dict(ISSUER=IDP, CLIENT="comp", SECRET="s:e/c", URL=SITE, USERS={"u1"})
asked_for = {}
def go(jar, change=None, back=None, host=None):
    r = ask("GET", "/oidc/start", jar=jar, **({"Host": host} if host else {})); to = r[2]["Location"]
    asked_for.clear(); asked_for.update({k: x[0] for k, x in urllib.parse.parse_qs(urllib.parse.urlsplit(to).query).items()})
    q = {"code": "c", "state": asked_for.get("state", ""), **(change or {})}
    r = ask("GET", "/oidc/callback?" + urllib.parse.urlencode(q), jar=back if back is not None else jar)
    return r[2]["Location"], code("GET", "/api/state", jar=back if back is not None else jar)
fresh(**SSO); jar = {}
is_("single sign-on: closed first, nothing to claim", (code("GET", "/api/state"), auth.mode(), login({"do": "password", "password": W})[0], login({"do": "none"})[0]), (401, "on", 403, 403))
is_("signs in", go(jar), ("/", 200))
is_("asks the right way", (asked_for["redirect_uri"], asked_for["code_challenge_method"], asked["basic"], "client_secret" in asked), (SITE + "/oidc/callback", "S256", "Basic " + base64.b64encode(b"comp:s%3Ae%2Fc").decode(), False))
is_("same answer twice", ask("GET", f"/oidc/callback?code=c&state={asked_for['state']}", jar={"compendium_signin": asked_for["state"]})[2]["Location"], "/login?e=again")
auth.USERS = {"someone"}; is_("taken off the list: out at once", code("GET", "/api/state", jar=jar), 401)
for what, claims in {"another person": {"sub": "u2"}, "for another app": {"aud": "other"}, "several apps, not for us": {"aud": ["comp", "other"], "azp": "other"}, "from another service": {"iss": "https://evil.example"}, "replayed": {"nonce": "old"}, "no nonce": {"nonce": None}, "expired": {"exp": time.time() - 999}, "nobody": {"sub": ""}}.items():
    fresh(**SSO); bend["claims"] = claims; is_("refused: " + what, go({}), ("/login?e=who" if what == "another person" else "/login?e=failed", 401))
fresh(**SSO); is_("refused: someone else's answer in my browser", go({}, back={}), ("/login?e=again", 401))
fresh(**SSO); is_("refused: wrong state, stopped, no code", (go({}, {"state": "x"})[0], go({}, {"error": "access_denied"})[0], go({}, {"code": ""})[0]), ("/login?e=again", "/login?e=stopped", "/login?e=stopped"))
for what, b in {"calls itself something else": {"says": "https://evil.example"}, "token address without https": {"token_at": "http://evil.example/token"}}.items():
    fresh(**SSO); bend.update(b); r = ask("GET", "/oidc/start"); is_("service " + what, r[2]["Location"], "/login?e=failed")
mail = {**SSO, "USERS": {"Reader@example.com"}}
for what, claims, info, want in (("confirmed", {"email": "reader@example.com", "email_verified": True}, "u1", "/"), ("not confirmed", {"email": "reader@example.com"}, "u1", "/login?e=who"), ("asked for separately", {}, "u1", "/"), ("of another account", {}, "u9", "/login?e=who")):
    fresh(**mail); bend.update(claims=claims, info_sub=info); is_("by e-mail address: " + what, go({})[0], want)
fresh(**{**SSO, "USERS": {"*"}}); bend["claims"] = {"sub": "anyone"}; is_("* lets in everyone the service does", go({}), ("/", 200))
fresh(**{**SSO, "SECRET": ""}); is_("without a secret", (go({})[0], asked["client_id"], asked["basic"]), ("/", "comp", None))
fresh(**SSO); r = ask("GET", "/oidc/start", Host="192.168.1.5:8200"); is_("started at another address: to the right one first, once", (r[2]["Location"], ask("GET", "/oidc/start?again=1", Host="inside:8200")[2]["Location"].startswith(IDP)), (SITE + "/oidc/start?again=1", True))
for what, x in {"no one listed": {"USERS": set()}, "no address of its own": {"URL": ""}, "service without https": {"ISSUER": "http://192.0.2.1"}}.items():
    fresh(**{**SSO, **x}); is_("half set up, closed: " + what, (code("GET", "/api/state"), ask("GET", "/oidc/start")[2]["Location"], login({"do": "none"})[0], bool(json.loads(ask("GET", "/api/login")[1])["problem"])), (401, "/login?e=setup", 403, True))
fresh(**SSO); jar = {}; go(jar); is_("a password besides it", (login({"do": "password", "password": W}, jar)[0], code("GET", "/api/state", jar=jar), login({"do": "in", "password": W})[0], login({"do": "none", "old": W}, jar)[0]), (200, 200, 200, 403))
print("\nfailed:", bad); sys.exit(bool(bad))
