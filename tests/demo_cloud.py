"""Attacks the public demo and looks for spoilers in every prepared page.
python demo_cloud.py <address> <folder site/> [password] [totals key file]"""
import concurrent.futures as cf, glob, http.client, json, os, re, sys, time, urllib.parse
u, site, word = urllib.parse.urlsplit(sys.argv[1]), sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "no-spoilers"
bad = 0
MINE = "|".join(["sk-ant", "@gmail", *filter(None, os.environ.get("NOT_IN_IT", "").split(","))])     # words that must not be in any file, such as your own domain
def ok(what, good, got=""):
    global bad
    bad += not good; print("ok  " if good else "BAD ", what, "" if good else str(got)[:400], flush=True)
def ask(path, d=None, cookie="", method=None, raw=None, **h):
    c = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.hostname, u.port, timeout=30)
    b = raw if raw is not None else json.dumps(d) if d is not None else None
    if b is not None: ("Content_Type" in h) or h.setdefault("Content-Type", "application/json")
    try:
        c.request(method or ("POST" if b is not None else "GET"), path, b, {"User-Agent": "test python", **({"Cookie": cookie} if cookie else {}), **{k.replace("_", "-"): x for k, x in h.items()}})
        r = c.getresponse(); return r.status, r.read().decode("utf8", "replace"), r
    except (OSError, http.client.HTTPException) as e: return 0, repr(e), None
    finally: c.close()
many = lambda f, xs: list(cf.ThreadPoolExecutor(16).map(f, xs))

# the prepared pages: nothing from after the place they are for
books = json.load(open(f"{site}/d/books.json", encoding="utf8")); late = []; seen = 0
for i, b in enumerate(books["books"]):
    load = lambda n, x="": json.load(open(f"{site}/d/{i}-{n}{x}.json", encoding="utf8"))
    end = load(b["chapters"]); titles = [c["title"] for c in end["state"]["chapters"]]; people = {p["name"]: min(l["at"][1] for l in p["log"]) for p in end["people"]["people"] if p["log"]}
    whole = load(b["chapters"], "-text")["p"]
    for n in range(b["chapters"] + 1):
        seen += 1; p = load(n); t = load(n, "-text"); text = json.dumps(p, ensure_ascii=False)
        if len(p["state"]["chapters"]) != n: late.append((i, n, "chapters"))
        late += [(i, n, x) for x in titles[n:] if len(x) > 12 and x in text]
        late += [(i, n, "story", x["at"]) for x in p["story"] if x["at"][1] >= n]
        late += [(i, n, x["name"]) for x in p["people"]["people"] if people.get(x["name"], 0) >= n or any(l["at"][1] >= n for l in x["log"])]
        late += [(i, n, "text")] * (t["p"] != [x for x in whole if x[0] < n])
        late += [(i, n, "word", w) for w in t["low"] if w not in " ".join(x[2] for x in t["p"])][:3]
        late += [(i, n, x["q"], s["c"]) for x in p["examples"] for s in x["src"] if s["c"] >= n]
ok(f"nothing later is in any of the {seen} prepared places", not late, late[:6])
every = "".join(open(f, encoding="utf8").read() for f in glob.glob(f"{site}/**/*", recursive=True) if os.path.isfile(f))
ok("no key, address of yours or other site in any file", not re.search(MINE, every), re.findall(MINE, every)[:3])

def sign_in():
    r = ask("/api/login", {"name": "guest", "password": word}); return r[2].getheader("Set-Cookie") if r[0] == 200 else ""
full = sign_in(); me = full.split(";")[0]
ok("the guest login works", me.startswith("guest="), full); ok("its cookie can't be read by scripts or sent in the open", all(x in full for x in ("HttpOnly", "Secure", "SameSite=Lax")), full)
shut = ["/d/books.json", "/d/0-7.json", "/d/0-7-text.json", "/d/app", "/d/app.html", "/d/login", "/d/login.html", "/d/", "/d/0-7", "/api/state", "/api/seen", "/%64/books.json", "/d/%62ooks.json", "//d/books.json", "/d//books.json", "/D/books.json", "/x/../d/books.json", "/_worker.js", "/_routes.json", "/_headers", "/wrangler.toml", "/.dev.vars", "/d/books.json?x=/login", "/d/books.json/", "/login/../d/books.json"]
got = many(lambda p: (p, ask(p)), shut); ok("nothing without signing in", ask("/")[0] == 302 and all(r[0] in (301, 302, 307, 308, 400, 401, 404) and '"id"' not in r[1] and "epub-" not in r[1] for _, r in got), [(p, r[0], r[1][:60]) for p, r in got if r[0] not in (401, 404)])
end, mac = me[6:].split(".")
got = many(lambda c: ask("/d/books.json", cookie=c)[0], ["guest=1", f"guest={int(end)+1}.{mac}", f"guest={end}.", f"guest=9999999999.{mac}", f"guest={end}.{mac[:-1]}{'0' if mac[-1] != '0' else '1'}", f"guest={end}.{'0'*64}", "guest=.", f"xguest={end}.{mac}", f"guest=1000000000.{mac}", "a=" + "x" * 5000]); ok("a made-up sign-in is refused", set(got) <= {400, 401}, got)
got = many(lambda d: ask("/api/login", d)[0], [{"name": "guest", "password": ""}, {"name": "admin", "password": word}, {}, [], None or [1], {"name": ["guest"], "password": {"a": 1}}, {"name": "guest\n" + word, "password": ""}, {"name": None, "password": True}, {"__proto__": {"name": "guest"}}]); ok("wrong passwords are refused", set(got) <= {400, 403}, got)
gone = ["/api/settings", "/api/epub", "/api/remove", "/api/prepare", "/api/trial", "/api/ask", "/api/place", "/api/login/x", "/d/2-1.json", "/d/0-999.json", "/d/0-17.json", "/d/..%2f_worker.js", "/d/../../etc/passwd", "/faces/a.webp", "/counts.json", "/.git/config", "/.env", "/mcp", "/%00", "/wp-login.php", "/d/books.json%00", "/d/constructor.json"]
got = many(lambda p: (p, ask(p, cookie=me)[0], ask(p, {}, me)[0]), gone); ok("nothing else exists", all({a, b} <= {400, 404, 405} for _, a, b in got), [g for g in got if not {g[1], g[2]} <= {400, 404, 405}])
got = many(lambda m: ask("/d/books.json", cookie=me, method=m)[0], ["PUT", "DELETE", "PATCH", "OPTIONS", "TRACE", "XYZ"]); ok("other methods don't exist", all(x in (0, 400, 405, 501) for x in got), got)
got = many(lambda x: ask("/api/seen", raw=x, cookie=me)[0], ["{", "null", "[]", "[" * 400, "x" * 600, "x" * 200000, '"a"', ""]); ok("odd or big input gets a plain no", set(got) <= {0, 400, 413}, got)
ok("another site can't send for a visitor", ask("/api/seen", {"what": "tab: ask"}, me, Sec_Fetch_Site="cross-site")[0] == 400 and ask("/api/seen", raw='{"what":"tab: ask"}', cookie=me, Content_Type="text/plain")[0] == 400)
got = many(lambda a: ask("/api/totals", **({"Authorization": a} if a else {}))[0], ["", "Bearer ", "Bearer undefined", "Bearer null", "Bearer x", "x" * 3000]) + [ask("/api/totals", cookie=me)[0]]; ok("the totals need their own key", set(got) <= {400, 403}, got)
for name, path in (("page", "/"), ("login", "/login"), ("privacy", "/privacy"), ("totals", "/totals")):
    s, t, r = ask(path, cookie=me); p = (r and r.getheader("Content-Security-Policy")) or ""
    ok(f"{name}: only its own scripts may run", s == 200 and "script-src '" in p and "unsafe" not in p.split("style-src")[0] and "frame-ancestors 'none'" in p and "connect-src 'self'" in p and r.getheader("X-Content-Type-Options") == "nosniff" and "noindex" in (r.getheader("X-Robots-Tag") or ""), (s, p[:200]))
t0 = time.time(); times = []
def visitor(k):
    b = k % 2; n = k % (books["books"][b]["chapters"] + 1); c = sign_in().split(";")[0]; good = bool(c)
    for p in ("/", "/d/books.json", f"/d/{b}-{n}.json", f"/d/{b}-{n}-text.json"):
        t = time.time(); r = ask(p, cookie=c); times.append(time.time() - t)
        good &= r[0] == 200 and (not p.endswith(f"-{n}.json") or len(json.loads(r[1])["state"]["chapters"]) == n)
    return good
with cf.ThreadPoolExecutor(100) as ex: got = list(ex.map(visitor, range(100)))
times.sort(); ok(f"100 visitors at once each get their own place (in {time.time()-t0:.0f}s, half of the answers within {times[len(times)//2]:.2f}s, slowest {times[-1]:.1f}s)", all(got), got.count(False))
print("failed:", bad); sys.exit(bool(bad))
