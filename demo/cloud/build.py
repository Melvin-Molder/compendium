"""Works out every page of the demo beforehand and writes them to site/, ready for Cloudflare. Run it where the app and the demo's database are:
APP=../../app COMPENDIUM_DB=demo.db SERIES_RULES=../series python build.py <folder to write>"""
import base64, hashlib, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import demo as d
app, out = d.app, sys.argv[1]
read = lambda f: open(os.path.join(HERE, f), encoding="utf8").read().replace("\r\n", "\n")
dump = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def write(path, text):
    os.makedirs(os.path.dirname(os.path.join(out, path)), exist_ok=True)
    with open(os.path.join(out, path), "w", encoding="utf8", newline="\n") as f:
        f.write(text)


who, names = [], [*sorted(d.SEEN), "question: an example", "question: own, lines found", "question: own, nothing found"]
for i, b in enumerate(d.BOOKS):
    o, last = 1 - i, len(b["ends"])
    for n in range(last + 1):
        pl = ((i, n), (o, 0))
        p = {w: json.loads(d.page(w, b["id"], pl)) for w in ("state", "place", "sheet", "people", "story", "terms")}
        who += [[i, n, w] for w in p["state"].pop("who") if w["book"] == b["id"]]
        p["state"].pop("examples")
        p["examples"] = [{k: x[k] for k in ("q", "a", "src", "lines", "model") if k in x} for x in d.EXAMPLES if x["book"] == b["series"] and x["done"] == n]
        write(f"d/{i}-{n}.json", dump(p))
        d.use(pl)
        v = app.View(b["id"])
        heard, low = app.vocab(v)
        rows = d.db().execute(f"select p.chap,p.t0,f.text from passage p join passage_fts f on f.rowid=p.id where p.book=? and {v.sql} order by p.s0", [b["id"], *v.args]).fetchall()
        if any(r["chap"] >= n for r in rows):
            sys.exit(f"a later chapter in {b['title']} at {n}")
        write(f"d/{i}-{n}-text.json", dump({"b": v.pos[b["id"]], "p": [list(r) for r in rows], "names": heard, "low": low}))
        names.append(f"place: {b['series']}, {n} of {last}")
write("d/books.json", dump({"books": [{"id": b["id"], "series": b["series"], "chapters": len(b["ends"])} for b in d.BOOKS], "start": d.OUTSET, "who": who}))

near = read("search.js").replace("__STOP__", dump(sorted(app.STOP))).replace("__FILLER__", dump(sorted(app.FILLER))) + read("near.js")
html = d.build().replace("\r\n", "\n").replace("<head>", f"<head>\n<script>{near}</script>", 1)
if near not in html:
    sys.exit("no <head> to put the search in")
pages = {"d/app.html": html, "d/login.html": d.read("web/login.html"), "privacy.html": d.read("web/privacy.html"), "totals.html": d.read("web/totals.html")}
for k, h in pages.items():
    write(k, h.replace("\r\n", "\n"))
csp = {k: d.policy(h.replace("\r\n", "\n")) for k, h in pages.items()}
write("icon.svg", open(os.path.join(app.HERE, "icon.svg"), encoding="utf8").read())
write("robots.txt", "User-agent: *\nDisallow: /\n")
write("manifest.json", dump({"name": "Compendium demo", "short_name": "Compendium", "icons": [{"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml"}]}))
# everything goes through guard.js: with a shorter list here, an odd spelling like /%64/books.json got past it
write("_routes.json", dump({"version": 1, "include": ["/*"], "exclude": []}))
guard = read("guard.js")
line = "const POLICY = {}, NAMES = [];"
if line not in guard:
    sys.exit("guard.js has changed")
write("_worker.js", guard.replace(line, f"const POLICY = {dump({'app': csp['d/app.html'], 'login': csp['d/login.html'], 'privacy': csp['privacy.html'], 'totals': csp['totals.html'], 'icon.svg': "default-src 'none'; style-src 'unsafe-inline'"})}, NAMES = {dump(names)};"))
print("built", sum(len(f) for _, _, f in os.walk(out)), "files")
