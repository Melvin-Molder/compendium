"""Compendium: spoiler-safe companion for audiobooks. Standard library only.

Spoiler rule: every query goes through limits(), and text beyond the listener's
position never leaves the database, so neither the page nor the AI can see it."""
import concurrent.futures, datetime, difflib, itertools, json, os, queue, re, sqlite3, sys, tempfile, threading, time, traceback, urllib.parse, urllib.request
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import ai, auth, epub, ingest, quotes, sheet, tidy, timeline, told, trial

for m in (ai, auth, quotes, tidy, timeline, told, trial):
    m.core = sys.modules[__name__]

HERE = os.path.dirname(os.path.abspath(__file__))
DB = ingest.DB
ABS = os.environ.get("ABS_URL", "").rstrip("/")      # optional
ST_USER = os.environ.get("STORYTELLER_USER", "")      # may stay empty when only one person uses Storyteller
ABS_KEY = os.environ.get("ABS_API_KEY", "")
LOCAL = os.environ.get("LOCAL_MODEL", "qwen3.6:35b")
MARGIN = 3.0          # seconds held back, covers rounding between audio files
# engine answers questions, prep prepares books: "local", "claude", "other" or "none" (ai.py)
DEFAULTS = {"engine": "", "prep": "", "claude_model": "claude-sonnet-5-6", "local_model": "", "other_url": "", "other_model": "", "earlier_read": False, "think": False, "ai_skills": True,
            "next_when": "finish", "next_left": 20}
# When the next book of a series is prepared: when it is started, when the one before it is finished, when next_left percent of that one is left, or only on request
NEXT_WHEN = ("start", "finish", "left", "ask")
NOTE_VERSION = "1"
BIO_VERSION = "1"
THING_VERSION = "2"
EDIT_VERSION = "1"
# Background notes: a cheap model writes every chapter, the model picked in Settings edits the people every EDIT_EVERY chapters
# (blind test 2026-12-28: about a third of the cost, better profiles). Books listed here were already written by the picked model alone.
WRITER = "claude-haiku-5-5"
EDIT_EVERY = 5
CLASSIC = {"ceb7fb90-8195-4240-ad5f-9cd65e985aea", "b4ab3e48-ecbe-4359-beb3-ef4fa276aa5c"}      # Azarinth Healer, books 1 and 3: made with the first prompts and left as they are

local = threading.local()


def db():
    if not getattr(local, "c", None):
        local.c = sqlite3.connect(DB, timeout=60)
        local.c.row_factory = sqlite3.Row
    return local.c


def settings():
    s = dict(DEFAULTS)
    for r in db().execute("select k,v from setting"):
        if r["k"] in DEFAULTS:
            s[r["k"]] = json.loads(r["v"])
    # never set: a local AI if there is one. Claude and other servers can cost money, so those are only used once picked
    if not s["local_model"]:
        have = [m["id"] for m in ai.local_models()]
        s["local_model"] = LOCAL if LOCAL in have or not have else have[0]
    s["engine"] = s["engine"] or ("local" if ai.local_models() else "none")
    s["prep"] = s["prep"] or s["engine"]        # before 2026-12-29 one setting did both
    return s


# ---------------------------------------------------------------- position

_cache = {}


def cached(name, ttl, fn):
    v = _cache.get(name)
    if v and time.time() - v[0] < ttl:
        return v[1]
    r = fn()
    _cache[name] = (time.time(), r)
    return r


def abs_get(path):
    q = urllib.request.Request(ABS + path, headers={"Authorization": "Bearer " + ABS_KEY})
    return json.load(urllib.request.urlopen(q, timeout=8))


def abs_items():
    """book id -> ABS item id, matched on series number and exact length."""
    out = {}
    books = db().execute("select * from book where source<>'epub'").fetchall()
    for lib in abs_get("/api/libraries")["libraries"]:
        if lib["mediaType"] != "book":
            continue
        for it in abs_get(f"/api/libraries/{lib['id']}/items?limit=0&minified=1")["results"]:
            m = it["media"]
            for b in books:
                if m.get("duration") and abs(m["duration"] - b["duration"]) < 5 and b["series"].lower() in (m["metadata"].get("title", "") + m["metadata"].get("seriesName", "")).lower():
                    out[b["id"]] = it["id"]
    return out


def storyteller(p):
    """Adds newer positions straight from Storyteller, which otherwise arrive through BookBridge up to 5 minutes late.
    Only positions that name a narrated sentence count; BookBridge's own copies don't, so they never override Audiobookshelf."""
    st = sqlite3.connect(f"file:{ingest.ST}/storyteller.db?mode=ro", uri=True, timeout=5)
    try:
        rows = st.execute("select p.book_uuid,p.timestamp,p.locator from position p join user u on u.id=p.user_id where u.username=? or (?='' and (select count(distinct user_id) from position)=1)", (ST_USER, ST_USER)).fetchall()
    finally:
        st.close()
    out, bs = dict(p), {b["id"]: b for b in books()}
    for bid, at, loc in rows:
        b, m, loc = bs.get(bid), p.get(bid) or {}, json.loads(loc)
        frag = next(iter((loc.get("locations") or {}).get("fragments") or []), None)
        if not b or not frag or at <= (m.get("lastUpdate") or 0):
            continue
        if m.get("isFinished") and (loc["locations"].get("totalProgression") or 0) >= 0.999:
            continue        # marked as read to the end, with the sentence of an earlier place still in it
        r = db().execute("select t0 from mark where book=? and href=? and frag=?", (bid, urllib.parse.unquote(loc.get("href", "")).split("#")[0].rsplit("/", 1)[-1], frag)).fetchone()
        if r and not (m.get("isFinished") and r["t0"] > 0.95 * b["duration"]):
            out[bid] = {**m, "currentTime": r["t0"], "lastUpdate": at, "isFinished": False, "before": bool(m.get("isFinished"))}
    return out


def sources():
    return [n for n, on in (("Audiobookshelf", ABS), ("Storyteller", os.path.exists(f"{ingest.ST}/storyteller.db"))) if on]


def places():
    """Books without audio: the place is the number of chapters the user says are finished."""
    return {r["book"]: {"currentTime": r["t"] or 0.0, "lastUpdate": r["at"], "isFinished": r["done"] >= r["n"]} for r in db().execute(
        """select p.*, (select t1 from chapter c where c.book=p.book and c.idx=p.done-1) t, (select count(*) from chapter c where c.book=p.book) n
        from place p join book b on b.id=p.book where b.source='epub'""")}


def progress():
    """book id -> how far and when, from every source, and a warning if one didn't answer."""
    p, warning = listened()
    return {**p, **places()}, warning


def listened():
    on = sources()

    def load():
        p = {}
        if ABS:
            ids = cached("items", 3600, abs_items)
            me = {m["libraryItemId"]: m for m in abs_get("/api/me")["mediaProgress"] if not m.get("episodeId")}
            p = {b: me[i] for b, i in ids.items() if i in me}
        if "Storyteller" in on:
            try:
                return storyteller(p)
            except Exception as e:      # Audiobookshelf alone still works, just later
                if not ABS:
                    raise
                print("storyteller:", repr(e)[:200], flush=True)
        return p
    try:
        p = cached("progress", 10, load)
        _cache["good"] = p
        return p, None
    except Exception as e:
        return _cache.get("good", {}), "%s didn't answer (%s)" % (on[0] if on else "Storyteller", type(e).__name__)


def books():
    return [dict(r) for r in db().execute("select id,title,series,pos,duration,source from book order by series,pos")]


def heard(b, p, earlier=False):
    if earlier:
        return b["duration"] + 1
    m = p.get(b["id"])
    if not m:
        return 0.0
    if b["source"] == "epub":       # exact: no margin, and nearly at the end isn't the end
        return b["duration"] + 1 if m["isFinished"] else m["currentTime"]
    if m.get("isFinished") or (m.get("currentTime") or 0) >= 0.985 * b["duration"]:
        return b["duration"] + 1
    return max(0.0, (m.get("currentTime") or 0) - MARGIN)


def known(b, p, earlier=False):
    """Heard to the end, now or once before: a place partway a book that was finished earlier is a second time through."""
    return heard(b, p, earlier) >= b["duration"] or bool((p.get(b["id"]) or {}).get("before"))


class View:
    """What the listener may see: one limit per book, nothing for later books."""

    def __init__(self, book=None, t=None):
        bs = books()
        if not bs:
            raise LookupError("There are no books yet.")
        p, self.warning = progress()
        started = [b for b in bs if b["id"] in p]
        self.live = max(started, key=lambda b: p[b["id"]].get("lastUpdate") or 0, default=bs[0] if bs else None)
        self.book = next((b for b in bs if b["id"] == book), self.live)
        self.series = [b for b in bs if b["series"] == self.book["series"]]
        self.live_t = heard(self.book, p)
        self.plain = self.book["source"] == "epub"      # no audio times: only finished chapters exist, on an estimated clock (epub.py)
        self.manual = t is not None
        cut = float(t) if self.manual else self.live_t
        if self.plain:      # back to the end of the last finished chapter, so "the last pages" are pages that were read
            cut = db().execute("select max(t1) from chapter where book=? and t1<=?", (self.book["id"], cut)).fetchone()[0] or 0.0
        skip = settings()["earlier_read"]
        self.limits = {}
        for b in self.series:
            if b["pos"] < self.book["pos"]:
                self.limits[b["id"]] = heard(b, p, skip or known(b, p))
            elif b["id"] == self.book["id"]:
                self.limits[b["id"]] = cut
        self.cut = min(cut, self.book["duration"])
        self.pos = {b["id"]: b["pos"] for b in self.series}
        self.sql = "(" + " or ".join("(book=? and rel<=?)" for _ in self.limits) + ")"
        self.args = [x for kv in self.limits.items() for x in kv]
        r = db().execute("select max(chap) from sent where book=? and rel<=?", (self.book["id"], cut)).fetchone()
        self.chap = r[0]

    def q(self, tail, args=(), cols="*", table="sent", extra=""):
        return db().execute(f"select {cols} from {table} where {self.sql} {extra} {tail}", [*self.args, *args]).fetchall()

    def chapters(self):
        """Titles of chapters already started; later titles can be spoilers."""
        if hasattr(self, "_ch"):
            return self._ch
        out = self._ch = []
        for b in self.series:
            if b["id"] in self.limits:
                lim = self.limits[b["id"]]
                for r in db().execute("select * from chapter where book=? and (? or exists(select 1 from sent s where s.book=chapter.book and s.chap=chapter.idx and s.rel<=?)) order by idx", (b["id"], lim > b["duration"], lim)):
                    out.append({"b": b["pos"], "c": r["idx"], "title": r["title"], "t0": r["t0"], "done": r["t1"] <= self.limits[b["id"]], "book": b["id"]})
        return out

    def notes(self):
        out = []
        for ch in self.chapters():
            if ch["done"]:
                r = db().execute("select json from note where book=? and chap=?", (ch["book"], ch["c"])).fetchone()
                if r:
                    out.append((ch, json.loads(r["json"])))
        return out

    def bios(self, table="bio"):
        """Each person's (or thing's) running entry as of the last finished chapter."""
        out = {}
        for ch in self.chapters():
            if ch["done"]:
                for r in db().execute(f"select key,json from {table} where book=? and chap=?", (ch["book"], ch["c"])):
                    if r["key"] in out and recap(ch["title"]):
                        continue
                    b, old = json.loads(r["json"]), out.get(r["key"])
                    twins = [out.pop(k) for k in b.get("same", []) if k in out and k != r["key"]]    # turned out to be one person
                    b["log"] = sorted((l for o in [old, *twins] if o for l in o["log"]), key=lambda l: l["at"]) + [{"at": [ch["b"], ch["c"], round(ch["t0"])], "did": b.pop("did"), "here": b.pop("here")}]
                    b["ch"] = ch
                    out[r["key"]] = b
                if table == "bio":
                    apply_edits(out, ch["book"], ch["c"])
        return out

    def stamp(self):
        exact = {b["id"] for b in self.series if b["source"] == "epub"}
        return (tuple((b, t if b in exact else int(t // 20)) for b, t in self.limits.items()), self.book["id"], int(self.cut // 20), db().execute("select count(*) from note").fetchone()[0])


def recap(title):
    """"The story so far", "Previously on ...": a short retelling of earlier books. It may bring in someone new, but it never changes what is known from the books themselves."""
    return bool(re.match(r"\W*(?:\d+\W+)?(?:the )?(?:story so far|previously\b|recap\b)", title or "", re.I))


def apply_edits(out, book, chap):
    """The editor's changes after this chapter: better wording, two entries that are one person, entries that aren't people."""
    for r in db().execute("select key,json from edit where book=? and chap=?", (book, chap)):
        e, x = json.loads(r["json"]), out.get(r["key"])
        if not x:
            continue
        if e.get("drop"):
            out.pop(r["key"])
            continue
        twins = [out.pop(k) for k in e.get("same", []) if k in out and k != r["key"]]
        x.update(name=e["name"], who=e["who"], bio=e["bio"], aka=list(dict.fromkeys([e["name"], *x["aka"], *(a for t in twins for a in t["aka"])]))[:10])
        if twins and "log" in x:
            x["log"] = sorted((l for o in [x, *twins] for l in o["log"]), key=lambda l: l["at"])


def text_between(v, t_from, words=None):
    rows = v.q("order by idx", (v.book["id"], t_from), extra="and book=? and t0>=?")
    s = ingest.join([(r["para"], r["text"]) for r in rows], 0, 1)
    if words:
        w = s.split(" ")
        s = " ".join(w[-words:])
    return s


# ---------------------------------------------------------------- views

def heroes(v):
    """Whose sheet can be looked at: one for each series, at the place that was reached in it. The book being listened to comes first."""
    bs, (p, _), out = books(), progress(), []
    for name in dict.fromkeys([v.live["series"], *(b["series"] for b in bs)]):
        if name not in sheet.HERO:
            continue
        own = [b for b in bs if b["series"] == name]
        b = v.live if name == v.live["series"] else max((x for x in own if x["id"] in p), key=lambda x: p[x["id"]].get("lastUpdate") or 0, default=None)
        if not b:
            continue        # not started: nothing to show
        if name != v.live["series"] and known(b, p):    # finished, or a second time through: on to the last one finished without a gap
            for x in own:
                if x["pos"] > b["pos"]:
                    if not known(x, p):
                        break
                    b = x
        out.append({"name": sheet.HERO[name][0], "series": name, "book": b["id"], "pos": b["pos"], "t": heard(b, p, known(b, p) and name != v.live["series"]), "live": name == v.live["series"]})
    return out


def cover(bid):
    """The book's cover in Storyteller: the square one of the audiobook, else the ebook's."""
    try:
        st = sqlite3.connect(f"file:{ingest.ST}/storyteller.db?mode=ro", uri=True, timeout=5)
        try:
            r = st.execute("select asset_dir from book where uuid=?", (bid,)).fetchone()
        finally:
            st.close()
        for kind in ("audiobook cover", "ebook cover") if r and r[0] else ():
            d = os.path.join(ingest.ST, "assets", r[0], kind)
            for f in sorted(os.listdir(d)) if os.path.isdir(d) else ():
                if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                    return os.path.join(d, f)
    except (sqlite3.Error, OSError):
        pass


def get_sheet(v):
    ev = []
    for b in v.series:
        if b["id"] in v.limits:
            for r in db().execute("select chap,rel,kind,json from event where book=? and rel<=? order by idx,rowid", (b["id"], v.limits[b["id"]])):
                ev.append(([b["pos"], r["chap"], round(r["rel"])], r["kind"], json.loads(r["json"])))
    return {**sheet.fold(ev, v.book["series"]), "pron": sheet.SHE.get(v.book["series"], ("they", "them")), "face": next((x["growth"][-1]["file"] for n, x in faces(v).items() if n.split()[0].lower() == sheet.HERO[v.book["series"]][1].lower() and x["growth"]), None),
            "cover": f"/cover/{v.book['id']}" if cover(v.book["id"]) else None}


def add_told(v, sh):
    """What a skill does, put together by an AI from the story, for skills the book itself never explains (or only gives a motto, "mottos" in the series file).
    A description from the book always wins. Every point has its place, so nothing shows that hasn't been read yet. Only for the page: answers don't use it."""
    if not settings()["ai_skills"]:
        return sh
    rows = {r["skill"]: json.loads(r["json"]) for r in db().execute("select skill,json from told where series=?", (v.book["series"],))}
    cut = {v.pos[b]: rel for b, rel in v.limits.items()}
    for x in sh.get("skills", []):
        d = rows.get(x["name"])
        if not d or x["desc"] and not sh.get("mottos"):
            continue
        p = [q for q in d["points"] if q["upto"] <= cut.get(q["at"][0], -1)]
        if p:       # the written summary uses all points, so before the last of them only the points themselves
            x["told"] = {"text": d["text"] if len(p) == len(d["points"]) else " ".join(q["say"] for q in p), "points": [{k: q[k] for k in ("say", "at", "quote")} for q in p]}
    return sh


STOP = set("""a an and are as at be been but by did do does for from had has have he her hers him his how i if in into is it its me my of on or our she so
than that the their them then there these they this those to was we were what when where which who whom whose why will with would you your about again tell remind
just now guy girl man woman person character know remember explain mean happened happen happens story book chapter thing things going doing get got really like can could""".split())


_words = threading.Lock()       # one count at a time: requests for the same page would all do the same work


def vocab(v):
    """Proper names heard so far, with counts (capitalised away from a sentence start)."""
    def count(book, limit):
        names, low = Counter(), Counter()
        for r in db().execute("select text from sent where book=? and rel<=?", (book, limit)):
            t = r["text"]
            for m in re.finditer(r"(?<=[a-z,;] )[A-Z][\w’'-]{2,}", t):
                names[re.sub(r"[’']s$", "", m[0])] += 1
            low.update(re.findall(r"[a-z]{3,}", t))
        return names, low

    def load():
        names, low = Counter(), Counter()
        for b in v.series:
            if b["id"] in v.limits:
                lim, k = v.limits[b["id"]], ("words", b["id"], b["duration"])
                n, l = cached(k, 86400, lambda: count(b["id"], lim)) if lim > b["duration"] else count(b["id"], lim)      # a whole book is counted once
                names.update(n)
                low.update(l)
        return {n: c for n, c in names.items() if c >= 2 and low[n.lower()] < c}, low
    k = ("vocab",) + v.stamp()[:3]
    with _words:
        if k not in _cache:
            for old in [x for x in _cache if isinstance(x, tuple) and x[0] == "vocab"][:-3]:
                _cache.pop(old, None)
        return cached(k, 3600, load)


def sound(w):
    w = re.sub(r"[^a-z]", "", w.lower())
    for a, b in (("ph", "f"), ("ck", "k"), ("c", "k"), ("q", "k"), ("z", "s"), ("x", "ks"), ("y", "i"), ("gh", "g"), ("th", "t"), ("wh", "w"), ("j", "g"), ("v", "f"), ("d", "t"), ("b", "p")):
        w = w.replace(a, b)
    return (w[:1] if w[:1] not in "aeiou" else "a") + re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouh]", "", w[1:]))


def terms(v, q):
    """Search words, with misheard or misspelled names corrected."""
    names, low = vocab(v)
    byl = {n.lower(): n for n in names}
    out, fixed = [], {}
    for w in re.findall(r"[\w’'-]+", q):
        w = re.sub(r"[’']s$", "", w)
        l = w.lower()
        if l in STOP or len(l) < 3:
            continue
        if l not in byl and low[l] < 2 and byl:
            # only near-certain fixes: a wrong swap would describe the wrong person
            def score(n):
                r = difflib.SequenceMatcher(None, l, n).ratio()
                return r + 0.2 if sound(n) == sound(l) and r >= 0.55 else r if r >= 0.8 else 0
            best = max(byl, key=lambda n: score(n) + min(names[byl[n]], 50) / 1000)
            if score(best) >= 0.75:
                fixed[w] = byl[best]
                w = byl[best]
        out.append(w)
    return list(dict.fromkeys(out)), fixed


def search(v, words, n):
    if not words:
        return []
    m = " OR ".join('"%s"' % w.replace('"', "") for w in words)
    return db().execute(f"""select p.*, f.text, bm25(passage_fts) score from passage_fts f join passage p on p.id=f.rowid
        where passage_fts match ? and {v.sql} order by score limit ?""", [m, *v.args, n]).fetchall()


RECENT = re.compile(r"\b(recent|recently|lately|latest|last|just|now|currently|nowadays|today|newest)\b", re.I)
FILLER = set("right recent recently lately latest last just now currently nowadays today newest use used uses using happen happened happens happening doing done".split())


def newest(v, words, n):
    """The latest passages with these words: all of them together first, then any of them."""
    out = {}
    for glue in (" AND ", " OR ") if len(words) > 1 else (" OR ",):
        m = glue.join('"%s"' % w.replace('"', "") for w in words)
        for r in db().execute(f"""select p.*, f.text from passage_fts f join passage p on p.id=f.rowid join (select id bid, pos bpos from book) on bid=p.book
                where passage_fts match ? and {v.sql} order by bpos desc, p.s0 desc limit ?""", [m, *v.args, n]) if words else ():
            if len(out) < n:
                out.setdefault(r["id"], r)
    return list(out.values())


def mention(v, name, order):
    r = v.q(f"order by pos_ {order}, idx {order} limit 1", (name,), cols="*, (select pos from book where id=book) pos_", extra="and instr(text, ?)>0")
    return r[0] if r else None


def passage_of(v, s):
    return db().execute(f"select p.*, f.text from passage p join passage_fts f on f.rowid=p.id where p.book=? and s0<=? and s1>=? and {v.sql}", [s["book"], s["idx"], s["idx"], *v.args]).fetchone()


def pack(v, rows, limit):
    seen, out = set(), []
    for r in rows:
        if r and r["id"] not in seen:
            seen.add(r["id"])
            out.append(r)
    out = sorted(out[:limit], key=lambda r: (v.pos[r["book"]], r["s0"]))
    return [{"n": i + 1, "b": v.pos[r["book"]], "c": r["chap"], "t": round(r["t0"]), "text": r["text"]} for i, r in enumerate(out)]


def faces(v):
    """Portraits drawn only from finished chapters: "from" is the last chapter a picture uses."""
    try:
        with open(os.path.join(HERE, "faces", "faces.json"), encoding="utf8") as f:
            f = json.load(f).get(v.book["series"], {})
    except OSError:
        return {}
    done = {(c["b"], c["c"]) for c in v.chapters() if c["done"]}
    ok = lambda x: tuple(x.get("from", ())) in done
    return {n: {"face": x["file"] if x.get("file") and ok(x) else None,
                "growth": [{"file": g["file"], "at": [*g["from"], 0], "label": g["label"]} for g in x.get("growth", []) if ok(g) and os.path.exists(os.path.join(HERE, "faces", g["file"] + ".webp"))]} for n, x in f.items()}


def people(v):
    out, face = [], faces(v)
    for b in v.bios().values():
        seen = [l for l in b["log"] if l["here"]]
        out.append({"name": b["name"], "aka": [x for x in b["aka"] if x != b["name"]], "who": b["who"], "bio": b["bio"], "log": b["log"], "seen": (seen or b["log"])[-1]["at"], "met": bool(seen), "n": len(seen), **next((face[n] for n in [b["name"], *b["aka"], b["name"].split()[0]] if n in face), {})})
    out.sort(key=lambda e: (not e["met"], -e["seen"][0], -e["seen"][1], -e["n"]))
    # names spoken in the chapter in progress that no note covers yet
    known = " ".join(n for e in out for n in [e["name"], *e["aka"]]).lower().split()
    fresh = []
    if v.chap is not None and not (v.plain and any(c["book"] == v.book["id"] and c["c"] == v.chap for c, _ in v.notes())):
        txt = " ".join(r["text"] for r in v.q("order by idx", (v.book["id"], v.chap), extra="and book=? and chap=?"))
        names, _ = vocab(v)
        sk = " ".join(json.dumps(x["name"]) for x in get_sheet(v)["skills"]) if v.book["series"] in sheet.HERO else ""
        c = Counter(re.findall(r"[A-Z][\w-]{2,}", txt))
        fresh = [{"name": n, "count": k, "known": n.lower() in known} for n, k in c.most_common(80) if n in names and k >= 2 and n not in sk][:14]
    return {"people": out, "fresh": fresh}


def place(v):
    """What the place picker needs. Titles of unfinished chapters are cut down to "Chapter 12", or a count if they have no number."""
    rows = db().execute("select idx,title,t1 from chapter where book=? order by idx", (v.book["id"],)).fetchall() if v.plain else []
    done = sum(r["t1"] <= v.limits[v.book["id"]] for r in rows)
    return {"book": v.book["id"], "done": done, "chapters": [r["title"] if r["idx"] < done else epub.label(r["title"]) or f"Section {r['idx'] + 1}" for r in rows]}


# ---------------------------------------------------------------- AI

RULES = """You are a companion for someone listening to the audiobook series "{series}". They have reached {where}.
Below is everything you may use: numbered excerpts and notes from the part they have already heard.
- Answer only from this material. If you know this series from elsewhere, do not use that knowledge and do not hint at it.
- The excerpts and parts of the book are the book's own words. Profiles, notes and summaries were written by an AI and can be wrong. Look in the book's words first, and where the two disagree, go by the book's words and leave the other version out.
- If the material does not answer the question, say: "That hasn't come up yet, or I couldn't find it." Never suggest that something will be revealed later.
- Speak naturally about the story. Never mention excerpts, notes or provided text.
- Be brief: 2 to 5 plain sentences, no headings. Start with the answer itself.
- Put the number of the item a fact came from in square brackets after it, like [3]. Use only numbers shown below."""


NO_AUDIO = ("listening to the audiobook series", "reading the series"), ("They have reached {where}.", "They have finished {where}."), ("they have already heard", "they have already read"), \
    ('"That hasn\'t come up yet, or I couldn\'t find it."', '"That isn\'t in the chapters you\'ve finished, or I couldn\'t find it."')


def where(v):
    if v.plain and v.chap is None:
        return f"no chapter of book {v.book['pos']:g} yet"
    ch = next((c for c in v.chapters() if c["book"] == v.book["id"] and c["c"] == v.chap), None)
    return f"book {v.book['pos']:g}, chapter \"{ch['title'] if ch else 'start'}\""


def facts(v, about=()):
    """What a person sitting next to the listener would know: where they are, who "she" is, who is around. Heard parts only."""
    hm = lambda t: f"{int(t // 3600)} h {int(t % 3600 // 60)} min"
    ch = [c for c in v.chapters() if c["book"] == v.book["id"]]
    o = [(f"The reader has finished chapter \"{ch[-1]['title']}\" of book {v.book['pos']:g}. They may be partway through the next chapter, but nothing from it is given here." if ch else f"The reader has not finished a chapter of book {v.book['pos']:g} yet.")
         if v.plain else f"The listener is {hm(v.cut)} into book {v.book['pos']:g}" + (f", {max(1, round((v.cut - ch[-1]['t0']) / 60))} min into chapter \"{ch[-1]['title']}\", which they are still in" if ch and not ch[-1]["done"] else "") + "."]
    if len(ch) > 1:
        o.append("Chapters just before it, oldest first: " + ", ".join(f'"{c["title"]}"' for c in ch[-4:-1]) + ".")
    old = [f"{b['pos']:g}" for b in v.series if b["pos"] < v.book["pos"] and v.limits.get(b["id"], 0) >= b["duration"] * (1 if b["source"] == "epub" else .98)]
    if old:
        o.append(f"They have finished book {' and '.join(old)}.")
    hero = sheet.HERO.get(v.book["series"])
    if hero:
        she, her = sheet.SHE.get(v.book["series"], ("they", "them"))
        o.append(f"The main character is {hero[0]}. \"{she.title()}\", \"{her}\" or \"the main character\" means {hero[1]}, unless the question names someone else." if not about else f"The main character is {hero[0]}.")
        sh = get_sheet(v)
        if sh["classes"]:
            o.append(f"{hero[1]}'s {'levels' if sh.get('style') else 'classes'} at this point: " + ", ".join(f"{c['name']} level {c['lvl']}" for c in sh["classes"]) + ".")
    if about:
        o.append(f"The question before this one was about {' and '.join(about)}, so \"he\", \"she\" or \"they\" in this question means {' or '.join(about)}, not {hero[1] if hero else 'the main character'}.")
    late = text_between(v, v.cut - 1200)
    near = {}
    for b in v.bios().values():
        n, a = max(((len(re.findall(r"\b" + re.escape(a) + r"\b", late)), a) for a in {*b["aka"], b["name"], *([b["name"].split()[0]] if b["name"][:1].isupper() else [])} if a[:1].isupper()), default=(0, ""))
        if n > 1 and not (hero and hero[1] in b["name"].split()):
            last = max((l["at"] for l in b["log"]), default=[0])
            if a not in near or last > near[a][0]:      # two people with one name: the one seen last
                near[a] = (last, n, f"{b['name']}: {b['who'].rstrip('.')}")
    if near:
        o.append(("Named most in the last pages" if v.plain else "Named most in the last 20 minutes") + ", though not all are there in person: " + "; ".join(x for _, _, x in sorted(near.values(), key=lambda x: -x[1])[:6]) + ".")
    o.append(("\"Now\" means the end of the last chapter they finished." if v.plain else "\"Now\" means the very last lines they heard.") + " \"Recently\" means the latest chapters. \"I\" and \"me\" mean the " + ("reader" if v.plain else "listener") + ", not a character.")
    return "Facts to help you understand the question. You may use them, without a number:\n" + "\n".join("- " + x for x in o)


def build(v, q, mode, history, big):
    fixed, src, parts = {}, [], []
    notes = v.notes()
    if mode == "last15" and v.plain:
        q = "Retell what happened in this chapter, in order, in 4 to 7 sentences."
        mine = [c for c in v.chapters() if c["book"] == v.book["id"]]
        k = len(mine) - 1
        while k > 0 and v.cut - mine[k]["t0"] < 120:        # a page or two: take the chapter before it along
            k -= 1
        parts.append("The last chapter they finished:\n" + text_between(v, mine[k]["t0"], 6000) if mine else "")
    elif mode == "last15":
        q = "Retell what happened in this most recent stretch, in order, in 4 to 7 sentences."
        parts.append("The last 15 minutes:\n" + text_between(v, v.cut - 900))
    elif mode == "catchup":
        q = "Catch me up: retell the recent story in order, in 5 to 9 sentences, ending exactly where I stopped."
        parts.append("Recent chapters:\n" + "\n".join(f"- {c['title']}: {n['summary']}" for c, n in notes[-4:]))
        cur = next((c for c in v.chapters() if c["book"] == v.book["id"] and c["c"] == v.chap), None)
        if cur and not cur["done"]:
            parts.append(f"Chapter in progress, {cur['title']}:\n" + text_between(v, cur["t0"], 2600))
    else:
        prev = " ".join(h["q"] for h in history[-1:])
        words, fixed = terms(v, q)
        ctx, _ = terms(v, prev) if prev else ([], {})
        names, _ = vocab(v)
        hero = sheet.HERO.get(v.book["series"], ("", ""))[1]
        focus = [w for w in words if w in names or w.title() in names]
        focus = [w if w in names else w.title() for w in focus]
        if not focus:
            words += [w for w in ctx if w not in words]
            focus = [w for w in ctx if w in names]
        words = [w for w in words if w.lower() not in FILLER]
        narrow = [w for w in words if w.lower() != hero.lower()] or words
        fresh = bool(RECENT.search(q))
        points = timeline.pick(v, q, narrow, [f for f in focus if f != hero], fresh, 36 if big else 16)
        most = (10 if big else 4) if len(points) > 4 else 24 if big else 12
        rows = []
        for f in [f for f in focus if f != hero][:2]:
            for o in ("asc", "desc"):
                s = mention(v, f, o)
                rows.append(passage_of(v, s) if s else None)
        rows += newest(v, narrow, most * 2 // 3 if fresh else most // 4) + search(v, narrow, most)
        src = pack(v, rows, most)
        name = {(c["b"], c["c"]): c["title"] for c in v.chapters()}
        excerpts = "Excerpts, oldest first:\n" + "\n\n".join(f"[{s['n']}] (book {s['b']:g}, chapter {name.get((s['b'], s['c']), s['c'] + 1)})\n{s['text']}" for s in src)

        def cite(c, text):
            src.append({"n": len(src) + 1, "b": c["b"], "c": c["c"], "t": round(c["t0"]), "text": text, "note": True})
            return f"[{len(src)}] {c['title']}: {text}"
        bios = list(v.bios().values())
        for f in focus[:2]:
            if f == hero:
                continue
            who = [b for b in bios if any(f.lower() == x.lower() or f.lower() in x.lower().split() for x in b["aka"])]
            for b in sorted(who, key=lambda b: -len(b["log"]))[:2]:
                parts.append(f"Profile of {b['name']}:\n" + cite(b["ch"], f"{b['who'].rstrip('.')}. {b['bio']}"))
            log = [(c, p) for c, n in notes for p in n.get("characters", []) if f.lower() in p["name"].lower().split() or f.lower() == p["name"].lower()]
            log = log if big or len(log) < 9 else log[:2] + log[-6:]
            if log:
                parts.append(f"Notes on {f}:\n" + "\n".join(cite(c, f"{p['who'].rstrip('.')}. {p['did']}") for c, p in log))
        low = " " + re.sub(r"[^\w’'-]+", " ", (q + " " + " ".join(fixed.values())).lower()) + " "
        for x in [x for x in v.bios("thing").values() if any(f" {n.lower()} " in low for n in x["aka"])][:4]:
            parts.append(f"About {x['name']}:\n" + cite(x["ch"], f"{x['who'].rstrip('.')}. {x['bio']}"))
        if v.book["series"] in sheet.HERO:
            sh, ql = get_sheet(v), q.lower()
            hit = [s for s in sh["skills"] + sh["gone"] if s["name"].lower() in ql]
            if hit or re.search(r"\b(skill|class|level|stat|abilit|power|magic|resist)", ql):
                parts.append(sheet_text(sh, hit))
        parts.append("Summary of the latest chapters:\n" + "\n".join(cite(c, n["summary"]) for c, n in notes[-(12 if big else 6):]) if notes else "")
        if points:
            parts.append("Parts of the book that fit the question best, oldest first. Later ones can change what earlier ones say:\n\n" + "\n\n".join(
                f"[{len(src)}] (book {m['b']:g}, chapter {m['title']})\n{src[-1]['text']}" for m in points if not src.append({"n": len(src) + 1, "b": m["b"], "c": m["chap"], "t": round(m["t0"]), "text": timeline.words_of(v, m)})))
        parts.append(("The last pages they read:\n" if v.plain else "The last few minutes they heard:\n") + text_between(v, v.cut - 600, 900 if big else 260))
        parts.insert(0, excerpts)
    msgs = []
    for h in history[-2:]:
        msgs += [{"role": "user", "content": h["q"]}, {"role": "assistant", "content": h["a"][:900]}]
    about = []
    if history and not mode:
        names, hero = vocab(v)[0], sheet.HERO.get(v.book["series"], ("", ""))
        named = lambda t: [w for w in terms(v, t)[0] if w in names and w not in hero[0].split()]
        for t in (q, *(h["q"] for h in reversed(history[-2:]))):     # the last one named, unless that's the main character
            about = named(t)[:2]
            if about or hero[1] and hero[1].lower() in t.lower():
                break
        about = [] if named(q) else about
    say = q + (" (" + ", ".join(f"{a} means {b}" for a, b in fixed.items()) + ")" if fixed else "")
    msgs.append({"role": "user", "content": "\n\n".join(p for p in [*parts, facts(v, about)] if p) + "\n\nQuestion: " + say})
    return (tuned(RULES, *NO_AUDIO) if v.plain else RULES).format(series=v.book["series"], where=where(v)), msgs, src, fixed


def lv(l):
    return (f"{l[0]}{'st' if l[0]==1 else 'nd' if l[0]==2 else 'rd'} tier " if l[0] > 1 else "") + f"level {l[1]}"


def sheet_text(sh, hit):
    ranks = bool(sh.get("style"))
    how = lambda s: (s["rarity"] or "no rarity").lower() if ranks else lv(s["lvl"])
    o = [f"{sh['name']}'s character sheet:"]
    o += [f"- {c.get('label') or 'Class ' + str(c['slot'])}: {c['name']}, level {c['lvl']}" for c in sh["classes"]]
    o.append("- Stats: " + ", ".join(f"{k} {x['value']}" for k, x in sh["stats"].items()))
    o += [f"- {k}: {x}" for k, x in sh.get("facts", {}).items()]
    if hit:
        o += [f"- {s['name']} ({s['type'] or 'General'}, {how(s)}): {s['desc'][-1]['text'] if s['desc'] else ''}" for s in hit]
    else:
        kinds = [("Class skills", 1), ("Profession skills", 2), ("Race skills", 3), ("Titles, blessing and bloodline", 0)] if sh.get("style") == "ranks" else [*((n, k) for k, n in sh["groups"]), ("Titles", 0)] if ranks else [("Skills", None)]
        o += [f"- {t}: " + ", ".join(s["name"] + (f" ({how(s)})" if not ranks or s["rarity"] else "") for s in sh["skills"] if k is None or s["slot"] == k) for t, k in kinds if not sh.get("groups") or any(s["slot"] == k for s in sh["skills"])]
    return "\n".join(o)


# ---------------------------------------------------------------- background notes

NOTE_SCHEMA = {"type": "object", "required": ["summary", "characters"], "properties": {
    "summary": {"type": "string", "maxLength": 900},
    "characters": {"type": "array", "maxItems": 14, "items": {"type": "object", "required": ["name", "who", "did"], "properties": {
        "name": {"type": "string", "maxLength": 60}, "who": {"type": "string", "maxLength": 160}, "did": {"type": "string", "maxLength": 260}}}}}}
NOTE_PROMPT = """Here is one chapter of "{series}". Write notes using only this chapter's text.
- summary: what happens, in order, 3 to 6 sentences, past tense, concrete.
- characters: each named person or creature who acts, speaks or is discussed (not places, skills, classes or monster species). name = exactly as written in the text. who = what this chapter shows about who they are, under 15 words, no guessing. did = what they did or what happened to them here, 1 sentence.

Chapter "{title}":

"""
NOTE_PROMPT_2 = NOTE_PROMPT.replace("no guessing.", "no guessing. Leave out monsters, and strangers the text never names. If an onlooker describes someone without knowing who it is, work out who they are and use their real name.", 1)
prep = {"state": "idle", "what": ""}


failed = set()     # chapters that didn't work out since the last restart


def writers(a, book):
    """Claude models to try for one chapter, best value first. The picked model steps in if the cheap one keeps sending broken replies."""
    return [a.model] if not a.claude or book in CLASSIC else [WRITER, WRITER, a.model]


tries = Counter()


def work(a, what, schema, predict, text, claude=None, alone=False):
    """One chapter's job as JSON, and the model that did it. Claude first if it's picked (claude: its own way of asking), else or after that the
    AI that takes a schema (not with alone: then {}). A job that keeps getting broken replies is given up as {} after three tries, so it can't hold up the rest or cost money for ever."""
    paid = False        # Claude did answer, but not with anything usable
    if a.claude:
        try:
            return claude()
        except Exception as e:
            paid = not isinstance(e, ai.Down)
            print("claude", what, repr(e)[:200], flush=True)
            if not ai.spare(a) and isinstance(e, ai.Down):
                raise
            if alone:
                return {}, a.model
    b = ai.spare(a)
    try:
        if not b:
            raise ValueError("no usable reply")
        return b.json(text, schema, predict, ai.waiting), b.model
    except (ValueError, KeyError, TypeError, ai.Down) as e:
        if isinstance(e, ai.Down) and not paid:
            raise           # nobody could be reached: that costs nothing, so later again
        tries[what] += 1
        if tries[what] < 3:
            raise ValueError(str(e))        # only this chapter waits, not all the others
        print("gave up:", what, repr(e)[:200], flush=True)
        return {}, a.model


def ask_json(text, models, effort="low", most=24000):
    broken = False
    for i, m in enumerate(models):
        try:
            out = "".join(ai.claude(m, [{"role": "user", "content": text}], predict=most, effort=effort, whole=True))
            return json.loads(out[out.index("{"):out.rindex("}") + 1]), m
        except Exception as e:
            print("claude", m, repr(e)[:200], flush=True)
            broken = broken or not isinstance(e, ai.Down)
            if i == len(models) - 1:
                raise ValueError(str(e)) if broken else e       # one broken reply that was paid for makes it a try that counts


def chapter_text(book, chap):
    return ingest.join([(r["para"], r["text"]) for r in db().execute("select para,text from sent where book=? and chap=? order by idx", (book, chap))], 0, 1)


def tuned(prompt, *changes):
    for a, b in changes:
        assert a in prompt, a
        prompt = prompt.replace(a, b, 1)
    return prompt


def claude_note(a, c, txt):
    w = writers(a, c["book"])
    n, by = ask_json((NOTE_PROMPT if len(w) == 1 else NOTE_PROMPT_2).format(series=c["series"], title=c["title"]) + txt +
                     '\n\nReply with only a JSON object: {"summary": string, "characters": [{"name": string, "who": string, "did": string}]}', w)
    return {"summary": str(n["summary"]), "characters": [{k: str(x.get(k, "")) for k in ("name", "who", "did")} for x in n["characters"] if x.get("name")]}, by


def prep_books(p):
    """The books to prepare, in order: the one being heard, the next in its series once the user's setting says so, and any the user asked for."""
    bs, s, out = books(), settings(), []
    asked = {r["book"] for r in db().execute("select book from wanted")}
    b = current(bs, p)
    while b and s["next_when"] != "ask":
        out.append(b)
        over = heard(b, p) > b["duration"]
        if not (over and s["next_when"] != "start" or s["next_when"] == "left" and len(out) == 1 and 100 * (b["duration"] - heard(b, p)) <= s["next_left"] * b["duration"]):
            break
        b = after(bs, b)
    return out + [b for b in bs if b["id"] in asked and b not in out]


def current(bs, p):
    return next((b for b in bs if b["id"] == max(p, key=lambda b: p[b].get("lastUpdate") or 0, default=None)), None)


def after(bs, b):
    return next((x for x in bs if x["series"] == b["series"] and x["pos"] > b["pos"]), None)


def prep_series(p):
    """For each series with a book to prepare: those books and the finished ones before them, oldest first. Who's who is written in that order."""
    todo, bs, skip, ask = prep_books(p), books(), settings()["earlier_read"], settings()["next_when"] == "ask"
    for name in dict.fromkeys(b["series"] for b in todo):
        last = max(b["pos"] for b in todo if b["series"] == name)
        yield [b for b in bs if b["series"] == name and b["pos"] <= last and (b in todo or not ask and known(b, p, skip))]


def readiness(b):
    """How far a book's preparation is, in chapter jobs: done, left and given up."""
    paid, n = ai.for_books().claude, {"done": 0, "left": 0, "failed": 0}
    for c in db().execute("""select c.idx, n.model, n.stamp nstamp, n.stamp=substr(b.stamp,instr(b.stamp,':')+1)||':'||? fresh, p.stamp people, t.stamp things, m.stamp moments
            from chapter c join book b on b.id=c.book left join note n on n.book=c.book and n.chap=c.idx left join biodone p on p.book=c.book and p.chap=c.idx
            left join thingdone t on t.book=c.book and t.chap=c.idx left join momentdone m on m.book=c.book and m.chap=c.idx where c.book=?""", (NOTE_VERSION, b["id"])):
        note = bool(c["fresh"] and (not paid or c["model"].startswith("claude")))
        for ok, key in ((note, (b["id"], c["idx"])), (note and c["people"] == f"{BIO_VERSION}:{c['nstamp']}", None),
                        (note and c["things"] == f"{THING_VERSION}:{c['nstamp']}", None), (note and c["moments"] == timeline.VERSION, ("moments", b["id"], c["idx"]))):
            n["done" if ok else "failed" if key in failed else "left"] += 1
    return n


def due(p):
    """The books that may be worked on. A series finished before Compendium knew it costs nothing until the user asks for it."""
    return list({b["id"]: b for bs in prep_series(p) for b in bs}.values())


def ahead(p, shown=None):
    """The book the "prepare it now" button is about: the current one if nothing is preparing it, else the next in its series.
    When the page shows another series, the first of its finished books that isn't ready, with how many there are."""
    bs = books()
    b = current(bs, p)
    if not b or not ai.for_books():
        return None
    s = next((x for x in bs if x["id"] == shown), b)
    if s["series"] != b["series"]:
        wanted, skip = {x["id"] for x in prep_books(p)}, settings()["earlier_read"]
        read = [(x, readiness(x)) for x in bs if x["series"] == s["series"] and (x is s or known(x, p, skip and x["pos"] < s["pos"]))]
        todo = [(x, n) for x, n in read if n["left"]] or [(x, n) for x, n in read if n["failed"]]
        x, n = todo[0] if todo else read[-1]
        return {"id": x["id"], "pos": x["pos"], "series": x["series"], "current": False, **n, "state": "ready" if not n["left"] else "queued" if x["id"] in wanted else "no",
                "of": len(read), "rest": [y["id"] for y, m in todo if y["id"] not in wanted or m["failed"]]}
    queued, out = {x["id"] for x in prep_books(p)}, None
    for x in (b, after(bs, b)):
        if x:
            n = readiness(x)
            out = {"id": x["id"], "pos": x["pos"], "series": x["series"], "current": x is b, **n, "state": "ready" if not n["left"] else "queued" if x["id"] in queued else "no"}
            if out["state"] == "no" or n["failed"]:
                break
    return out


def next_chapter():
    return next(iter(note_queue()), None)


def note_queue():
    """The chapters without a summary that may be worked on, most urgent first.
    Local AI: heard chapters any time, chapters ahead only at night, unless the user asked for the book.
    Claude and other servers (can cost money): heard chapters, then the rest of the books whose turn it is (prep_books).
    Claude also replaces local notes. View.notes() hides a note until its chapter is finished."""
    a = ai.for_books()
    if not a:
        return []
    paid = a.claude
    h = datetime.datetime.now()
    mins = h.hour * 60 + h.minute
    if a.local and 6 * 60 + 40 <= mins < 8 * 60 + 40:      # the morning briefing owns the GPU
        return []
    p, warn = progress()
    todo = db().execute("""select c.*, b.pos, b.series, b.title btitle from chapter c join book b on b.id=c.book
        left join note n on n.book=c.book and n.chap=c.idx and n.stamp=substr(b.stamp,instr(b.stamp,':')+1)||':""" + NOTE_VERSION + """'
        where n.book is null or (? and n.model not like 'claude%') order by b.series, b.pos, c.idx""", (paid,)).fetchall()
    may = {b["id"]: b for b in due(p)}
    todo = [c for c in todo if (c["book"], c["idx"]) not in failed and c["book"] in may]
    turn, cur = [b["id"] for b in prep_books(p)], current(books(), p) or {}
    if a.local and mins >= 6 * 60:
        turn = [r["book"] for r in db().execute("select book from wanted order by at")]
    here = [c for c in todo if c["series"] == cur.get("series")]
    now = [c for c in here if c["t1"] <= heard(may[c["book"]], p)]
    out = [c for c in reversed(now) if c["book"] == cur["id"]] + [c for c in reversed(now) if c["book"] != cur["id"]]
    out += [c for b in turn for c in here if c["book"] == b and c not in now]
    # other series, asked for. One job at a time: one book at a time, so the first is ready before the next is begun
    other = [b for b in may.values() if b["series"] != cur.get("series")]
    if not paid:
        other = [b for b in other if readiness(b)["left"]][:1]
    return out + [c for b in other for c in todo if c["book"] == b["id"] and (b["id"] in turn or c["t1"] <= heard(b, p))]


BIO_SCHEMA = {"type": "object", "required": ["people"], "properties": {"people": {"type": "array", "maxItems": 16, "items": {
    "type": "object", "required": ["id", "from", "name", "aka", "here", "who", "bio"], "properties": {
        "id": {"type": ["integer", "null"]}, "same": {"type": "array", "items": {"type": "integer"}}, "from": {"type": "array", "items": {"type": "string"}}, "name": {"type": "string", "maxLength": 60},
        "aka": {"type": "array", "maxItems": 6, "items": {"type": "string"}}, "here": {"type": "boolean"},
        "who": {"type": "string", "maxLength": 200}, "bio": {"type": "string", "maxLength": 900}}}}}}
BIO_PROMPT = """You keep the "who's who" for someone listening to the series "{series}". They forget names and want to be reminded who a person is and why they matter.
Update it with the chapter "{title}", which they have just finished. Use only the material below. If you know this series from elsewhere, do not use that, and never hint at what comes later.

Return one entry for each person in the chapter's character notes:
- id: the number of the same person under "Known so far", or null for someone new. Match nicknames, full names and false names when the material makes it clear. Never list the same person twice.
- same: numbers of any other entries under "Known so far" that the material now shows to be this same person, usually []. Two people can share a first name, so only when it is clear.
- from: the name or names used for them in the character notes, copied exactly.
- name: the name they are best known by. aka: every name used for them so far, including that one.
- here: true if they are present in this chapter, false if they are only remembered or talked about.
- who: one line, under 20 words, that would make a forgetful listener say "oh, that one". Their role in the story and tie to {hero}, or the most memorable thing they did. Not clothes or hair, unless that is all there is.
- bio: 2 to 5 sentences covering their whole story so far: how they came in, what they did with or to {hero}, how it was left between them, and where they are now if known. Plain past tense.
A brief mention adds little: keep the old who and bio and change only what is new. Never let a passing thought replace what someone is known for. Someone new and minor gets one short sentence.

Known so far:
{known}

What happened in this chapter: {summary}

Character notes for this chapter:
{chars}

Reply with only a JSON object: {{"people": [{{"id": number or null, "same": [number], "from": [string], "name": string, "aka": [string], "here": boolean, "who": string, "bio": string}}]}}"""


BIO_PROMPT_2 = tuned(BIO_PROMPT,
    ("Never list the same person twice.", 'Never list the same person twice: check surnames, titles ("Mr. X") and first names against everyone known. Leave out monsters and anyone without a name. A label strangers use for {hero} is {hero}.'),
    ("Plain past tense.", 'Plain past tense. It is read as one story, so never write "in this chapter", "now" or "recently". When it gets long, drop the least important detail instead of adding.'),
    ("Reply with only a JSON object", "Full text of the chapter, to check facts against (the notes above can be wrong):\n{text}\n\nReply with only a JSON object"))


def next_bio(done="biodone", version=BIO_VERSION, wait=()):
    """The first chapter, in story order, whose people haven't been worked into the profiles, and what checks them if that's the next step."""
    return next((x for x in (bio_step(bs, done, version, wait) for bs in prep_series(progress()[0])) if x), None)


def bio_step(bs, done, version, wait=()):
    a = ai.for_books()
    for b in bs:
        b = {**b, "last": db().execute("select max(idx) from chapter where book=?", (b["id"],)).fetchone()[0]}
        for c in db().execute(f"""select c.*, n.json, n.stamp nstamp, d.stamp dstamp{", d.ai by_" if done == "biodone" else ""} from chapter c left join note n on n.book=c.book and n.chap=c.idx
                left join {done} d on d.book=c.book and d.chap=c.idx where c.book=? order by c.idx""", (b["id"],)):
            if not c["nstamp"] or (c["book"], c["idx"]) in wait:
                return None
            if c["dstamp"] != f"{version}:{c['nstamp']}":
                return b, c, None
            if done == "biodone" and (len(writers(a, b["id"])) > 1 or tidy.wanted(a, c["by_"])) and (c["idx"] % EDIT_EVERY == EDIT_EVERY - 1 or c["idx"] == b["last"]) and ("edit", b["id"], c["idx"]) not in failed:
                e = db().execute("select stamp from editdone where book=? and chap=?", (b["id"], c["idx"])).fetchone()
                if not e or e["stamp"] != f"{EDIT_VERSION}:{c['dstamp']}":
                    return b, c, tidy.write if tidy.wanted(a, c["by_"]) else write_edit
    return None


def profiles(b, chap):
    """Everyone known by the end of a chapter (all earlier books included), with the place each was last changed."""
    out = {}
    for r in db().execute("""select c.book, c.idx, c.title, k.pos from chapter c join book k on k.id=c.book where k.series=? and (k.pos<? or (k.pos=? and c.idx<=?))
            order by k.pos, c.idx""", (b["series"], b["pos"], b["pos"], chap)).fetchall():
        for x in db().execute("select key,json from bio where book=? and chap=?", (r["book"], r["idx"])).fetchall():
            if x["key"] in out and recap(r["title"]):
                continue
            out[x["key"]] = {**json.loads(x["json"]), "last": (r["pos"], r["idx"])}
            for k in out[x["key"]].get("same", []):
                if k != x["key"]:
                    out.pop(k, None)
        apply_edits(out, r["book"], r["idx"])
    return out


EDIT_PROMPT = """You are the editor of a who's who for someone listening to "{series}". A quick assistant wrote the entries below. Fix them. Use only the material here, never outside knowledge of the series, and never hint at what comes later.
Return ONLY entries that need a change:
- same person listed twice: keep one id, put the others in "same", and write the merged entry. Two people can share a first name, so only when it is clear.
- not a person, or a stranger with no name, or just a label for someone else: "drop": true
- wrong, clumsy, or missing what matters most: rewrite who and bio
who: one line under 20 words that makes a forgetful listener say "oh, that one": role and tie to {hero}. bio: 2 to 5 sentences, their whole story so far, plain past tense, never "in this chapter". Leave good entries alone.

Entries:
{entries}

Everyone else already known:
{others}

Text of the last chapters:
{text}

Reply with only a JSON object: {{"people": [{{"id": number, "same": [number], "drop": boolean, "name": string, "who": string, "bio": string}}]}}"""


def save_edits(b, c, rows):
    with db() as d:
        d.execute("delete from edit where book=? and chap=?", (b["id"], c["idx"]))
        d.executemany("insert or replace into edit values(?,?,?,?)", [(b["id"], c["idx"], k, json.dumps(x, ensure_ascii=False)) for k, x in rows])
        d.execute("insert or replace into editdone values(?,?,?)", (b["id"], c["idx"], f"{EDIT_VERSION}:{c['dstamp']}"))


def write_edit(b, c):
    t, first = time.time(), c["idx"] - c["idx"] % EDIT_EVERY
    al = profiles(b, c["idx"])
    mine = [k for k, x in al.items() if x["last"] >= (b["pos"], first)]
    keys, rows = mine + [k for k in al if k not in mine], []
    if mine:
        line = lambda i, k: f"{i}. {al[k]['name']} (also {', '.join(a for a in al[k]['aka'] if a != al[k]['name']) or 'none'}): {al[k]['who']}"
        out, by = ask_json(EDIT_PROMPT.format(series=b["series"], hero=sheet.HERO.get(b["series"], ("the main character",))[0],
            entries="\n".join(line(i, k) + f" | {al[k]['bio']}" for i, k in enumerate(mine)),
            others="\n".join(line(i, k) for i, k in enumerate(keys) if i >= len(mine)) or "(nobody)",
            text="\n\n".join(chapter_text(b["id"], i) for i in range(first, c["idx"] + 1))), [ai.for_books().model] * 2)
        ok = lambda i: isinstance(i, int) and 0 <= i < len(keys)
        gone = set()
        for x in out["people"]:
            if not ok(x.get("id")) or keys[x["id"]] in gone:
                continue
            k = keys[x["id"]]
            if x.get("drop"):
                if x["id"] < len(mine):     # only what it has just read about
                    rows.append((k, {"drop": True}))
                    gone.add(k)
            elif x.get("name") and x.get("who") and x.get("bio"):
                same = [keys[i] for i in x.get("same") or [] if ok(i) and keys[i] != k and keys[i] not in gone]
                gone.update([k, *same])
                rows.append((k, {"name": x["name"], "who": x["who"], "bio": x["bio"], "same": same}))
    save_edits(b, c, rows)
    print(f"edit book {b['pos']:g} ch {c['idx']} {len(rows)} of {len(mine)} changed, {sum('drop' in x for _, x in rows)} dropped, {sum(len(x.get('same', [])) for _, x in rows)} merged {time.time()-t:.0f}s", flush=True)


def write_bio(b, c):
    t, note, by = time.time(), json.loads(c["json"]), None
    chars, rows = note.get("characters", []), []
    if chars:
        old = profiles(b, c["idx"] - 1)
        keys = list(old)
        if recap(c["title"]):       # who is already known stays as they are
            names = {n.lower() for o in old.values() for n in o["aka"]}
            chars = [x for x in chars if x["name"].lower() not in names]
    if chars:
        words = {w for x in chars for w in x["name"].lower().split()}
        known = "\n".join(f"{i}. {o['name']}" + (f" (also {', '.join(a for a in o['aka'] if a != o['name'])})" if len(o["aka"]) > 1 else "") + f": {o['who']}" +
                          (f" | {o['bio']}" if words & {w for a in o["aka"] for w in a.lower().split()} else "") for i, o in enumerate(old.values())) or "(nobody yet)"
        a = ai.for_books()
        w = writers(a, b["id"])
        ask = (BIO_PROMPT if len(w) == 1 else BIO_PROMPT_2).format(text=chapter_text(b["id"], c["idx"]) if len(w) > 1 else "", series=b["series"], title=c["title"], hero=sheet.HERO.get(b["series"], ("the main character",))[0], known=known, summary=note["summary"],
                                                            chars="\n".join(f"- {x['name']}: {x['who']} {x['did']}" for x in chars))
        out, by = work(a, f"people {b['id']} {c['idx']}", BIO_SCHEMA, 3500, ask, lambda: ask_json(ask, w, "low" if len(w) == 1 else "medium"))
        out = out.get("people", [])
        did, used = {x["name"]: x["did"] for x in chars}, {}
        for x in out:
            src = [n for n in x.get("from") or [] if n in did]
            if not src:
                continue
            i = x.get("id")
            k = keys[i] if isinstance(i, int) and 0 <= i < len(keys) else x["name"].lower()
            if not (isinstance(i, int) and 0 <= i < len(keys)) and k in old:
                k += f" {b['pos']:g}.{c['idx']}"        # a different person with the same name
            if k in old and recap(c["title"]):
                continue
            aka = list(dict.fromkeys([x["name"], *src, *(x.get("aka") or []), *old.get(k, {}).get("aka", [])]))
            row = used.get(k)
            if row:
                row["did"] += " " + " ".join(did[n] for n in src)
                continue
            used[k] = {"name": x["name"], "aka": aka[:8], "here": bool(x.get("here")), "who": x["who"], "bio": x["bio"], "did": " ".join(did[n] for n in src),
                       "same": [keys[j] for j in x.get("same") or [] if isinstance(j, int) and 0 <= j < len(keys) and keys[j] != k]}
        rows = [(b["id"], c["idx"], k, json.dumps(r, ensure_ascii=False)) for k, r in used.items()]
    with db() as d:
        d.execute("delete from bio where book=? and chap=?", (b["id"], c["idx"]))
        d.executemany("insert into bio values(?,?,?,?)", rows)
        d.execute("insert or replace into biodone(book,chap,stamp,ai) values(?,?,?,?)", (b["id"], c["idx"], f"{BIO_VERSION}:{c['nstamp']}", by or ai.for_books().model))
    print(f"people book {b['pos']:g} ch {c['idx']} {len(rows)} of {len(chars)} {time.time()-t:.0f}s", flush=True)


THING_SCHEMA = {"type": "object", "required": ["things"], "properties": {"things": {"type": "array", "maxItems": 14, "items": {
    "type": "object", "required": ["id", "name", "aka", "kind", "who", "bio", "here"], "properties": {
        "id": {"type": ["integer", "null"]}, "name": {"type": "string", "maxLength": 60}, "aka": {"type": "array", "maxItems": 6, "items": {"type": "string"}},
        "kind": {"type": "string", "enum": ["place", "group", "creature", "item", "magic", "other"]}, "who": {"type": "string", "maxLength": 200},
        "bio": {"type": "string", "maxLength": 700}, "here": {"type": "string", "maxLength": 260}}}}}}
THING_PROMPT = """You keep the glossary for someone listening to the series "{series}". They come across a word and want to know "what is that again?"
Update it with the chapter "{title}", which they have just finished. Use only the material below. If you know this series from elsewhere, do not use that, and never hint at what comes later.

List the things from this chapter that belong in a glossary: places, groups and orders, peoples and creature species, named items, books, games, foods, gods, events, and terms of this world and its magic that a listener could forget.
Leave out: people (they have their own list), the main character's own skills, classes and stats, real-world animals and objects, places without a name of their own, book titles that are only listed, and ordinary words that mean what they always mean.
Only list something new, or something already known that this chapter really adds to. Skip things that are merely mentioned again. An empty list is fine.
- id: its number under "Known so far", or null if new.
- name: the usual name, spelled exactly as in the text, singular where natural. aka: other names for the very same thing, spelled exactly as in the text. Every one of these gets a link wherever it appears in the book, so never give a word that could also mean something else: for "Chamber of Awakening" not "chamber", for an order called Azarinth not "Order". Usually [].
- kind: place, group, creature, item, magic or other.
- who: what it is, one line under 20 words, for example "Card game played at the camp" or "Mining town north of the river". No guessing.
- bio: 1 to 4 sentences with everything useful known so far, keeping what was known before. If the book has not explained it, say so.
- here: one sentence on what this chapter shows about it.

Known so far:
{known}

People, not to be listed: {people}

Chapter text:
{text}

Reply with only a JSON object: {{"things": [{{"id": number or null, "name": string, "aka": [string], "kind": string, "who": string, "bio": string, "here": string}}]}}"""


THING_PROMPT_2 = tuned(THING_PROMPT, ("book titles that are only listed,", "book titles that are only listed, ordinary gear such as boots, lamps or canteens, suns and moons, plain rooms and buildings,"))


def write_things(b, c):
    t = time.time()
    txt = ingest.join([(r["para"], r["text"]) for r in db().execute("select para,text from sent where book=? and chap=? order by idx", (b["id"], c["idx"]))], 0, 1)
    low, old, rows = txt.lower(), {}, []
    if len(txt) > 300:
        for r in db().execute("""select o.key, o.json, h.title from thing o join book k on k.id=o.book left join chapter h on h.book=o.book and h.idx=o.chap where k.series=? and (k.pos<? or (k.pos=? and o.chap<?))
                order by k.pos, o.chap""", (b["series"], b["pos"], b["pos"], c["idx"])):
            if not (r["key"] in old and recap(r["title"])):
                old[r["key"]] = json.loads(r["json"])
        keys = list(old)
        known = "\n".join(f"{i}. {o['name']}: {o['who']}" + (f" | {o['bio']}" if any(n.lower() in low for n in o["aka"]) else "") for i, o in enumerate(old.values())) or "(nothing yet)"
        ppl = ", ".join(x["name"] for x in json.loads(c["json"]).get("characters", []))
        a = ai.for_books()
        w = writers(a, b["id"])
        ask = (THING_PROMPT if len(w) == 1 else THING_PROMPT_2).format(series=b["series"], title=c["title"], known=known, people=ppl or "(none)", text=" ".join(txt.split(" ")[:14000]))
        out = work(a, f"things {b['id']} {c['idx']}", THING_SCHEMA, 3000, ask, lambda: ask_json(ask, w))[0].get("things", [])
        used = {}
        for x in out:
            i = x.get("id")
            is_old = isinstance(i, int) and 0 <= i < len(keys)
            k = keys[i] if is_old else x["name"].lower()
            aka = [n for n in dict.fromkeys([x["name"], *(x.get("aka") or [])]) if n.lower() in low and (n == x["name"] or n != n.lower() or " " in n)]
            if not aka or k in used or k in old and recap(c["title"]):        # never show a word the text doesn't contain
                continue
            before = old.get(k, {}).get("aka", [])
            used[k] = {"name": old[k]["name"] if k in old else aka[0], "aka": list(dict.fromkeys([*before, *aka]))[:8], "kind": x.get("kind") or "other", "who": x["who"], "bio": x["bio"], "did": x["here"], "here": True}
        rows = [(b["id"], c["idx"], k, json.dumps(r, ensure_ascii=False)) for k, r in used.items()]
    with db() as d:
        d.execute("delete from thing where book=? and chap=?", (b["id"], c["idx"]))
        d.executemany("insert into thing values(?,?,?,?)", rows)
        d.execute("insert or replace into thingdone values(?,?,?)", (b["id"], c["idx"], f"{THING_VERSION}:{c['nstamp']}"))
    print(f"things book {b['pos']:g} ch {c['idx']} {len(rows)} {time.time()-t:.0f}s", flush=True)


def write_note(c):
    rows = db().execute("select para,text from sent where book=? and chap=? order by idx", (c["book"], c["idx"])).fetchall()
    stamp = db().execute("select stamp from book where id=?", (c["book"],)).fetchone()[0].split(":", 1)[1]
    txt = ingest.join([(r["para"], r["text"]) for r in rows], 0, 1)
    words, t, a = txt.split(" "), time.time(), ai.for_books()
    if not a:
        return
    by = a.model
    if len(words) < 60:
        note = {"summary": txt, "characters": []}
    else:
        note, by = work(a, f"note {c['book']} {c['idx']}", NOTE_SCHEMA, 1600, NOTE_PROMPT.format(series=c["series"], title=c["title"]) + " ".join(words[:14000]), lambda: claude_note(a, c, txt),
                        alone=bool(db().execute("select 1 from note where book=? and chap=?", (c["book"], c["idx"])).fetchone()))
    if not note:        # given up; if there was a note already, that one stays
        failed.add((c["book"], c["idx"]))
        return
    low = txt.lower()
    note["characters"] = [x for x in note["characters"] if x["name"].lower() in low]
    with db() as d:
        d.execute("insert or replace into note values(?,?,?,?,?)", (c["book"], c["idx"], f"{stamp}:{NOTE_VERSION}", by, json.dumps(note, ensure_ascii=False)))
    print(f"note book {c['pos']:g} ch {c['idx']} {len(words)} words {by} {time.time()-t:.0f}s", flush=True)


def check_people(b, c, how):
    try:
        how(b, c)
    except (InterruptedError, ai.Down):
        raise
    except Exception as e:      # carry on with the unedited entries, try again after a restart
        print("edit:", repr(e)[:200], flush=True)
        failed.add(("edit", b["id"], c["idx"]))


def write_index(b, c):
    try:
        timeline.write(b, c, shared=True)
    except InterruptedError:
        raise
    except Exception as e:
        if isinstance(e, ai.Down) and (getattr(e, "code", 0) != 400 or re.search("credit|usage limit", str(e))):
            raise               # nothing wrong with this chapter: later
        print("timeline:", repr(e)[:300], flush=True)       # leave it out, try again after a restart
        failed.add(("moments", b["id"], c["idx"]))


AT_ONCE = max(1, int(os.environ.get("AT_ONCE") or 6))      # jobs at the same time, only with Claude: a local AI or other server gets one


def jobs(busy=()):
    """Everything that can be done right now, most urgent first, as (key, what, function, arguments).
    Summaries need only their own chapter, the index also the summaries before it: many at a time. People build on the chapter before, so they go
    one by one, and so do places and things, but next to each other. busy: the keys being worked on. A chapter waits for its own summary."""
    a = ai.for_books()
    if not a:
        return
    notes = note_queue()
    wait = {(c["book"], c["idx"]) for c in notes} | {k[1:] for k in busy if k[0] == "note"}
    n = datetime.datetime.now()
    rest = not a.local or not 400 <= n.hour * 60 + n.minute < 520

    def chains():
        for key, args in (("people", ()), ("things", ("thingdone", THING_VERSION))):
            x = next_bio(*args, wait=wait) if (key,) not in busy else None
            if x:
                where = f"book {x[0]['pos']:g}, chapter {x[1]['idx'] + 1}"
                if x[2]:
                    yield (key,), "checking people, " + where, check_people, x
                else:
                    yield (key,), ("people, " if key == "people" else "places and things, ") + where, write_bio if key == "people" else write_things, x[:2]

    def summaries():
        for c in notes:
            if ("note", c["book"], c["idx"]) not in busy:
                yield ("note", c["book"], c["idx"]), f"book {c['pos']:g}, chapter {c['idx'] + 1}", write_note, (c,)

    if a.claude:                # the ones that go one by one take longest, so they never wait for a free place
        yield from chains()
        yield from summaries()
    else:
        yield from summaries()
        if notes or not rest:
            return
        yield from chains()
    for b, c in timeline.chapters(wait):
        if ("moments", b["id"], c["idx"]) not in busy:
            yield ("moments", b["id"], c["idx"]), f"index, book {b['pos']:g}, chapter {c['idx'] + 1}", write_index, (b, c)


def worker():
    pool, busy, later = concurrent.futures.ThreadPoolExecutor(max_workers=AT_ONCE), {}, {}
    last_scan, stop, room = 0, 0, AT_ONCE
    while True:
        try:
            for k, (f, _) in list(busy.items()):
                if not f.done():
                    continue
                del busy[k]
                e = f.exception()
                if e is None:
                    room = min(AT_ONCE, room + 1)
                elif isinstance(e, InterruptedError):
                    stop = time.time() + 3
                else:
                    print("worker:", repr(e), flush=True)
                    if isinstance(e, ai.Down):          # no credit, too busy, not there: that goes for every job
                        stop = time.time() + 60
                        room = 2 if getattr(e, "code", 0) in (429, 529) else room
                    else:
                        later[k] = time.time() + 60
                    prep.update(state="waiting", what=str(e)[:120])
            now, scan = time.time(), time.time() - last_scan > 1800
            if scan and not busy:       # never while something is being written about a book that may change
                ingest.run(log=lambda m: print(m, flush=True))
                last_scan, scan = time.time(), False
                _cache.pop("items", None)
            a = ai.for_books()
            most = min(room, AT_ONCE) if a and a.claude else 1
            if a and not scan and now >= stop and len(busy) < most and (a.claude or not ai.waiting()):
                held = {*busy, *(k for k, t in later.items() if t > now)}
                for key, what, how, args in itertools.islice(jobs(held), most - len(busy)):
                    busy[key] = pool.submit(how, *args), what
            if busy:
                first = next(iter(busy.values()))[1]
                prep.update(state="working", what=first + (f" and {len(busy) - 1} more" if len(busy) > 1 else ""))
                concurrent.futures.wait([f for f, _ in busy.values()], 5, concurrent.futures.FIRST_COMPLETED)
                continue
            if now >= stop and not any(t > now for t in later.values()):
                prep.update(state="idle", what="")
                later.clear()
                time.sleep(20)
            else:
                time.sleep(3)
        except Exception as e:
            print("worker:", repr(e), flush=True)
            prep.update(state="waiting", what=str(e)[:120])
            time.sleep(60)


# ---------------------------------------------------------------- web

def choices():
    """What the Settings page needs."""
    return {"settings": {**settings(), "has_key": bool(ai.key("claude")), "other_key": bool(ai.key("other"))}, "claude": ai.CLAUDE, "local": ai.local_models(),
            "other": ai.other_models(), "ready": [e for e in ai.ENGINES if ai.ready(e)], "login": auth.state(), "ollama": ai.OLLAMA, "trials": trial.results(), "told": told.state}


class Server(ThreadingHTTPServer):
    request_queue_size = 128        # Python's own 5 drops visitors when many requests come at once


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 120
    fresh = None        # a session that was given more time: its cookie too

    def log_message(self, *a):
        pass

    def send(self, code, body, kind="application/json", keep=0, extra=()):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", f"private, max-age={keep}" if keep else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "same-origin")
        for k, x in extra:
            self.send_header(k, x)
        if self.fresh:
            self.send_header("Set-Cookie", auth.bake(self, auth.COOKIE, self.fresh, auth.DAYS * 86400))
            self.fresh = None
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        a = {k: x[0] for k, x in urllib.parse.parse_qs(u.query).items()}
        try:
            if not auth.allowed(self, u.path):
                return self.send(302, b"", extra=[("Location", "/login")]) if u.path == "/" else self.send(401, {"error": "Sign in first."})
            if u.path == "/login":
                return self.send(200, open(os.path.join(HERE, "login.html"), "rb").read(), "text/html")
            if u.path == "/api/login":
                return self.send(200, auth.state(self))
            if u.path.startswith("/oidc/"):
                to, cookies = auth.get(self, u.path, a)
                return self.send(302, b"", extra=[("Location", to), *(("Set-Cookie", c) for c in cookies)])
            if u.path == "/":
                return self.send(200, open(os.path.join(HERE, "index.html"), "rb").read(), "text/html")
            if u.path == "/manifest.json":
                return self.send(200, {"name": "Compendium", "short_name": "Compendium", "display": "standalone", "start_url": "/", "background_color": "#11161c", "theme_color": "#11161c",
                                       "icons": [{"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml"}]})
            if u.path == "/icon.svg":
                return self.send(200, open(os.path.join(HERE, "icon.svg"), "rb").read(), "image/svg+xml")
            if re.fullmatch(r"/faces/[a-z]+-([abc]-(klein|qwen)|\d\d)(-s)?\.webp", u.path) and os.path.exists(HERE + u.path):
                return self.send(200, open(HERE + u.path, "rb").read(), "image/webp")
            if u.path.startswith("/cover/"):
                f = cover(u.path[7:])
                if not f:
                    return self.send(404, {"error": "no cover"})
                return self.send(200, open(f, "rb").read(), {"png": "image/png", "webp": "image/webp"}.get(f.lower().rsplit(".", 1)[1], "image/jpeg"), 86400)
            if u.path == "/api/trial":
                return self.send(200, trial.state())
            if u.path == "/healthz":
                return self.send(200, {"ok": bool(db().execute("select count(*) from book").fetchone())})
            if not u.path.startswith("/api/"):
                return self.send(404, {"error": "not found"})
            if u.path == "/api/state" and not books():
                return self.send(200, {"book": None, "books": [], "chapters": [], "sources": sources(), "prep": {**prep, "done": 0, "total": 0}, **choices()})
            v = View(a.get("book"), a.get("t"))
            if u.path == "/api/ahead":
                return self.send(200, ahead(progress()[0], a.get("book")) or {})
            if u.path == "/api/place":
                return self.send(200, place(v))
            if u.path == "/api/state":
                done, tot = 0, 0
                for ch in v.chapters():
                    if ch["done"]:
                        tot += 1
                        done += bool(db().execute("select 1 from note where book=? and chap=?", (ch["book"], ch["c"])).fetchone())
                return self.send(200, {"book": v.book, "books": books(), "cut": v.cut, "live": {"book": v.live["id"], "t": v.live_t}, "manual": v.manual, "chap": v.chap,
                                       "chapters": v.chapters(), "warning": v.warning, "sources": sources(), "sheet": v.book["series"] in sheet.HERO, "who": heroes(v),
                                       "prep": {**prep, "done": done, "total": tot, "asked": any(b["id"] == v.book["id"] for b in due(progress()[0]))}, **choices()})
            if u.path == "/api/sheet":
                return self.send(200, add_told(v, get_sheet(v)) if v.book["series"] in sheet.HERO else {})
            if u.path == "/api/people":
                return self.send(200, people(v))
            if u.path == "/api/terms":
                th = [{k: x[k] for k in ("name", "aka", "kind", "who", "bio", "log")} for x in v.bios("thing").values()]
                known = {w.lower() for x in [*th, *v.bios().values()] for n in x["aka"] for w in [n, *n.split()]}
                hero = " ".join(sheet.HERO.get(v.book["series"], ())).lower().split()
                if v.book["series"] in sheet.HERO:      # words from skill, class and stat names aren't worth a link of their own
                    sh = get_sheet(v)
                    known |= {w.lower() for n in [*sh["stats"], *(y for x in sh["skills"] + sh["gone"] + sh["classes"] + sh["options"] for y in [x["name"], *x.get("was", [])])] for w in n.split()}
                skip = lambda n: re.search(r"[’']", n) or any(f in known or f in hero for f in (n.lower(), n.lower().rstrip("s")))
                return self.send(200, {"things": th, "hero": hero, "names": sorted(n for n in vocab(v)[0] if not skip(n))})
            if u.path == "/api/story":
                return self.send(200, [{"at": [c["b"], c["c"], round(c["t0"])], "summary": n["summary"]} for c, n in v.notes()])
            if u.path == "/api/search":
                w, fixed = terms(v, a.get("q", ""))
                return self.send(200, {"fixed": fixed, "hits": pack(v, search(v, w, 12), 12)})
            self.send(404, {"error": "not found"})
        except BrokenPipeError:
            pass
        except Exception as e:
            traceback.print_exc()
            self.send(500, {"error": str(e)})

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n < 0 or not auth.allowed(self, self.path):
                self.close_connection = True        # what was sent along isn't read
                return self.send(401 if n >= 0 else 400, {"error": "Sign in first." if n >= 0 else "bad request"}, extra=[("Connection", "close")])
            if self.path == "/api/login":
                return self.login(n)
            if self.path.split("?")[0] == "/api/epub":
                return self.epub(n)
            if n > 200_000 or "application/json" not in (self.headers.get("Content-Type") or ""):
                return self.send(400, {"error": "bad request"})
            d = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/api/settings":
                return self.save(d)
            if self.path == "/api/trial":
                return self.send(200, trial.start(d.get("engine")))
            if self.path == "/api/place":
                b = next((b for b in books() if b["id"] == d.get("book") and b["source"] == "epub"), None)
                if not b or type(d.get("done")) is not int:
                    return self.send(400, {"error": "Only books without audio have a place to set."})
                n = db().execute("select count(*) from chapter where book=?", (b["id"],)).fetchone()[0]
                with db() as c:
                    c.execute("insert or replace into place values(?,?,?)", (b["id"], max(0, min(n, d["done"])), int(time.time() * 1000)))
                return self.send(200, {"ok": True})
            if self.path == "/api/remove":
                return self.send(200, {"ok": True}) if ingest.remove_epub(str(d.get("book"))) else self.send(400, {"error": "Only books you added yourself can be removed."})
            if self.path == "/api/prepare":
                x = ahead(progress()[0], d.get("shown"))
                if not x or x["id"] != d.get("book"):      # only the book the page shows, so a click can't start a whole series
                    return self.send(400, {"error": "That book can't be prepared right now. Reload the page and try again."})
                with db() as c:
                    ids = [x["id"], *(x.get("rest") or [] if d.get("all") is True else [])]
                    c.executemany("insert or replace into wanted values(?,?)", [(i, int(time.time())) for i in ids])
                failed.difference_update([k for k in list(failed) if set(ids) & set(k)])      # another try for what didn't work out
                return self.send(200, ahead(progress()[0], d.get("shown")))
            if self.path == "/api/warm":
                threading.Thread(target=ai.warm, daemon=True).start()
                return self.send(200, {"ok": True})
            if self.path == "/api/ask":
                return self.ask(d)
            self.send(404, {"error": "not found"})
        except BrokenPipeError:
            pass
        except Exception as e:
            traceback.print_exc()
            self.send(500, {"error": str(e)})

    def login(self, n):
        self.close_connection = True
        if not 0 < n <= 5000 or "application/json" not in (self.headers.get("Content-Type") or ""):      # this type can't be sent by a form on another site
            return self.send(400, {"error": "bad request"})
        try:
            d = json.loads(self.rfile.read(n))
            r, c = auth.post(self, d if isinstance(d, dict) else {})
            self.send(200, r, extra=[("Set-Cookie", c)] if c else [])
        except auth.No as e:
            self.send(403, {"error": str(e)})

    def epub(self, n):
        """An EPUB as the request body. look=1 only says what it is; otherwise it is imported."""
        self.close_connection = True        # whatever happens, the rest of the body isn't read as a next request
        if self.headers.get("Content-Type") != "application/epub+zip" or not 0 < n <= 500_000_000:      # this type can't be sent by a form on another site
            return self.send(400, {"error": "Choose an EPUB file, 500 MB at most."})
        a = {k: x[0] for k, x in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}
        with tempfile.NamedTemporaryFile(suffix=".epub", dir=os.path.dirname(DB)) as f:
            while n > 0:
                x = self.rfile.read(min(n, 1 << 20))
                if not x:
                    return
                f.write(x)
                n -= len(x)
            f.flush()
            try:
                if a.get("look"):
                    return self.send(200, {**epub.about(f.name), "chapters": len(epub.read(f.name)[1])})
                pos = float(a["pos"]) if a.get("pos") else None
                if pos is not None and not 0 <= pos < 10000:
                    raise epub.NotReadable("The number in the series must be 0 or more.")
                return self.send(200, {"book": ingest.add_epub(f.name, a.get("title", "")[:200], a.get("series", "")[:200], pos)})
            except epub.NotReadable as e:
                return self.send(400, {"error": str(e)})
            except ValueError as e:
                print("epub:", repr(e)[:200], flush=True)
                return self.send(400, {"error": "This EPUB couldn't be read."})

    def save(self, d):
        """Settings, all or some. Nothing is saved if one of them is wrong."""
        new = {k: d[k] for k in DEFAULTS if k in d and type(d[k]) is type(DEFAULTS[k])}
        ok = {"engine": ai.ENGINES, "prep": ai.ENGINES, "claude_model": ai.CLAUDE, "local_model": [m["id"] for m in ai.local_models()], "next_when": NEXT_WHEN, "next_left": range(1, 101)}
        if any(k in new and new[k] not in l for k, l in ok.items()):
            return self.send(400, {"error": "That choice isn't available right now."})
        try:
            if "other_url" in new:
                new["other_url"] = ai.clean_url(new["other_url"][:500])
        except ValueError as e:
            return self.send(400, {"error": str(e)})
        keys = {e: d[k].strip() for e, k in (("claude", "key"), ("other", "other_key")) if isinstance(d.get(k), str) and d[k].strip()}
        if any(not re.fullmatch(r"[!-~]{1,500}", k) for k in keys.values()):
            return self.send(400, {"error": "That key has characters in it that a key can't have."})
        if new.get("other_url", settings()["other_url"]) != settings()["other_url"]:
            keys.setdefault("other", "")        # a saved key only ever goes to the server it was entered for
        for e, k in keys.items():
            ai.save_key(e, k)
        with db() as c:
            if new.get("next_when") == "ask" and settings()["next_when"] != "ask":      # a book that is already being prepared is finished
                c.executemany("insert or ignore into wanted values(?,?)", [(b["id"], int(time.time())) for b in prep_books(progress()[0])])
            c.executemany("insert or replace into setting values(?,?)", [(k, json.dumps(x)) for k, x in new.items()])
        self.send(200, choices())

    def ask(self, d):
        v = View(d.get("book"), d.get("t"))
        a = ai.for_questions(d.get("engine"))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

        def out(o):
            self.wfile.write(b"data: " + json.dumps(o, ensure_ascii=False).encode() + b"\n\n")
            self.wfile.flush()
        try:
            hist = [h for h in d.get("history", []) if isinstance(h, dict) and h.get("q") and h.get("a")]
            q, mode = str(d.get("q", ""))[:1000], d.get("mode")
            if not a:
                words, fixed = terms(v, q)
                src, found = quotes.search(v, q, words)
                out({"sources": src, "fixed": fixed, "engine": "none", "model": ""})
                return out({"lines": found, "done": True})
            system, msgs, src, fixed = build(v, q, mode, hist, a.claude)
            out({"sources": src, "fixed": fixed, "engine": a.engine, "model": a.model})
            if a.claude and not ai.key("claude"):
                raise RuntimeError("Add your Claude API key in Settings first.")
            said = ""
            with ai.first(a):
                for t in patient(a.say(msgs, system, think=d.get("think") is True or settings()["think"])):
                    said += t or ""
                    out({"t": t} if t else {"wait": True})
            if not mode:
                out({"lines": quotes.behind(v, q, said, src)})
            out({"done": True})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            print("ask:", repr(e), flush=True)
            out({"error": str(e)})


def patient(words, every=10):
    """Pass the words on as they come, and None every few seconds of silence, so no proxy or phone gives up during a cold start."""
    q = queue.Queue()

    def pull():
        try:
            for w in words:
                q.put(("t", w))
            q.put(("end", None))
        except Exception as e:
            q.put(("err", e))
    threading.Thread(target=pull, daemon=True).start()
    while True:
        try:
            k, x = q.get(timeout=every)
        except queue.Empty:
            yield None
            continue
        if k == "err":
            raise x
        if k == "end":
            return
        yield x


if __name__ == "__main__":
    if not os.access(os.path.dirname(DB), os.W_OK | os.X_OK):
        time.sleep(5)       # it is started again at once: keep the log readable
        sys.exit(f"Compendium can't write to its data folder. On the machine it runs on, in the folder with compose.yml: sudo chown -R {os.getuid()}:{os.getgid()} data")
    ingest.run(log=lambda m: print(m, flush=True))
    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=told.worker, daemon=True).start()
    import gemini
    gemini.start(sys.modules[__name__])
    auth.hello()
    Server(("0.0.0.0", 8200), H).serve_forever()
