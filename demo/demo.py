"""Makes the pages of the public demo out of the app's own code: two books, no AI, read-only. cloud/build.py writes them all to files, one set per place, and those are what goes online."""
import base64, hashlib, json, os, re, sqlite3, sys, threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("APP", "/app"))
import server as app

read = lambda f: open(os.path.join(HERE, f), encoding="utf8").read()

# ---------------------------------------------------------------- the app, tied down

me = threading.local()          # .places: the place the pages are made for


def db():
    if not getattr(me, "db", None):
        me.db = sqlite3.connect(f"file:{app.DB}?mode=ro&immutable=1", uri=True)
        me.db.row_factory = sqlite3.Row
        me.db.execute("pragma query_only=1")
    return me.db


app.db = db
app.places = lambda: me.places
app.listened = lambda: ({}, None)
app.due = lambda p: []
FIXED = {**app.DEFAULTS, "engine": "none", "prep": "none", "has_key": False, "other_key": False}
app.settings = lambda: dict(FIXED)
app.choices = lambda: {"settings": FIXED, "claude": {}, "local": [], "other": [], "ready": ["none"], "login": {"mode": "off"}, "ollama": "", "trials": {}}

me.places = {}
BOOKS = []                      # id, series, end of each chapter; the order gives a book its letter in the cookie
for b in db().execute("select id,series,title from book where source='epub' order by series"):
    BOOKS.append({"id": b["id"], "series": b["series"], "title": b["title"], "ends": [r["t1"] for r in db().execute("select t1 from chapter where book=? order by idx", (b["id"],))]})
BY = {b["id"]: i for i, b in enumerate(BOOKS)}
START = json.loads(read("start.json"))          # series -> chapters finished, the first one is shown first
EXAMPLES = json.loads(read("examples.json"))    # [{book, done, q, a, src, lines, model}], made beforehand
OUTSET = [(next(i for i, b in enumerate(BOOKS) if b["series"] == s), n) for s, n in START.items()]


def use(pl):
    me.places = {BOOKS[i]["id"]: {"currentTime": BOOKS[i]["ends"][n - 1] if n else 0.0, "lastUpdate": 10 - k, "isFinished": n >= len(BOOKS[i]["ends"])} for k, (i, n) in enumerate(pl)}


# ---------------------------------------------------------------- the pages

def page(what, book, pl):
    use(pl)
    v = app.View(book)
    if what == "state":
        ch = v.chapters()
        r = {"book": v.book, "books": app.books(), "cut": v.cut, "live": {"book": v.live["id"], "t": v.live_t}, "manual": False, "chap": v.chap, "chapters": ch, "warning": None, "sources": [],
             "sheet": v.book["series"] in app.sheet.HERO, "who": app.heroes(v), "prep": {"done": 0, "total": 0, "asked": True}, **app.choices(),
             "examples": [x["q"] for x in EXAMPLES if x["book"] == v.book["series"] and x["done"] == dict(pl)[BY[v.book["id"]]]]}
    elif what == "place":
        r = app.place(v)
    elif what == "sheet":
        r = app.get_sheet(v) if v.book["series"] in app.sheet.HERO else {}
    elif what == "people":
        r = app.people(v)
    elif what == "story":
        r = [{"at": [c["b"], c["c"], round(c["t0"])], "summary": n["summary"]} for c, n in v.notes()]
    elif what == "terms":
        r = {"things": [{n: x[n] for n in ("name", "aka", "kind", "who", "bio", "log")} for x in v.bios("thing").values()], "hero": " ".join(app.sheet.HERO.get(v.book["series"], ())).lower().split(), "names": []}
    return json.dumps(r, ensure_ascii=False).encode()


SEEN = {*(f"tab: {t}" for t in ("sheet", "ask", "people", "story")), "opened: a person", "opened: a skill or stat", "opened: a name in the text", "went to: GitHub", "went to: privacy"}


def build():
    """The app's own page with the demo's additions, and the only scripts a browser may run on it."""
    html = open(os.path.join(app.HERE, "index.html"), encoding="utf8").read()
    html = html.replace("</head>", f"<style>{read('web/demo.css')}</style>\n</head>", 1).replace("</body>", f"<script>{read('web/demo.js')}</script>\n</body>", 1)
    return html


def policy(html):
    own = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'" for s in re.findall(r"<script>(.*?)</script>", html, re.S))
    return f"default-src 'none'; script-src {own or chr(39) + 'none' + chr(39)}; style-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
