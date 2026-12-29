"""Nothing from an unfinished chapter may leave the app, for a book without audio. Run inside the container: python spoil_plain.py <code dir> [book id]
Goes through every place in the book, forwards and then backwards, and looks at every page's data and at everything an AI would be sent."""
import json, re, sys, urllib.request
sys.path.insert(0, sys.argv[1])
import server as s
URL, d = "http://127.0.0.1:8200", s.db()
bid = sys.argv[2] if len(sys.argv) > 2 else d.execute("select id from book where source='epub'").fetchone()[0]
norm = lambda x: " " + re.sub(r"[\W_]+", " ", x.lower()).strip() + " "
get = lambda u: urllib.request.urlopen(URL + u, timeout=60).read().decode()
def post(u, b): return urllib.request.urlopen(urllib.request.Request(URL + u, json.dumps(b).encode(), {"Content-Type": "application/json"}), timeout=60).read()
ch = [dict(r) for r in d.execute("select * from chapter where book=? order by idx", (bid,))]
sent = [(r["chap"], norm(r["text"])) for r in d.execute("select chap,text from sent where book=? order by idx", (bid,))]
names = {}
for r in d.execute("select chap,text from sent where book=? order by idx", (bid,)):
    for w in re.findall(r"(?<=[a-z,;] )[A-Z][\wâ€™'-]{3,}", r["text"]):
        names.setdefault(re.sub("[’']s$", "", w), r["chap"])
    for w in re.findall(r"[\wâ€™'-]+", r["text"]):
        if w in names: names[w] = min(names[w], r["chap"])
words = [set(re.findall(r"[\wâ€™'-]+", " ".join(r["text"] for r in d.execute("select text from sent where book=? and chap=?", (bid, c["idx"]))))) for c in ch]
notes = {r["chap"]: norm(json.loads(r["json"])["summary"]) for r in d.execute("select chap,json from note where book=?", (bid,))}
made = [(r["chap"], norm(json.loads(r["json"])["bio"])) for t in ("bio", "thing") for r in d.execute(f"select chap,json from {t} where book=?", (bid,))]
QS = ["What happened recently?", "Who is " + max(names, key=names.get) + "?", "Why did they do that?", "Who is the main character?", *(f"Who or what is {n}?" for n in sorted(names, key=names.get)[::max(1, len(names) // 6)])]
bad = seen = shown = 0
def look(what, txt, k, asked=""):
    global bad, seen
    seen += 1
    t = norm(txt)
    for c, x in sent:
        if c >= k and len(x) > 25 and x in t and not any(e < k and x == y for e, y in sent): bad += 1; print("LATER TEXT", what, "place", k, "chapter", c)
    for c in ch:
        if c["idx"] >= k and s.epub.label(c["title"]) != c["title"] and len(norm(c["title"])) > 6 and norm(c["title"]) in t and norm(c["title"]) not in norm(asked) and not any(e < k and norm(c["title"]) in y for e, y in sent) and not any(norm(c["title"]) in v for e, v in notes.items() if e < k): bad += 1; print("LATER TITLE", what, "place", k, "chapter", c["idx"])
    for c, x in [*notes.items(), *made]:
        if c >= k and len(x) > 25 and x in t and not any(e < k and x == y for e, y in made): bad += 1; print("LATER NOTE", what, "place", k, "chapter", c)
    early = set().union(*words[:k]) if k else set()
    raw = set(re.findall(r"[\wâ€™'-]+", txt))
    for n in names:
        if n in raw and n not in early and n not in asked and names[n] >= k and n.lower() not in s.RULES.lower() and n.lower() not in {w.lower() for w in early} and n not in set(re.findall(r"[\wâ€™'-]+", " ".join(CODE))): bad += 1; print("LATER NAME", n, what, "place", k, "chapter", names[n])
CODE = [s.RULES, "Chapter Section Book Claude Sonnet Opus Haiku French Later Facts Now Recently Summary Profile Notes About Excerpts Question Parts The They Named", d.execute("select title||' '||series from book where id=?", (bid,)).fetchone()[0]]
n = len(ch)
places = [*range(n + 1), *range(n, -1, -1)] if n < 20 else [0, 1, 2, n // 3, n // 2, n - 1, n, n // 2, 3, 0]
for k in places:
    post("/api/place", {"book": bid, "done": k})
    st = json.loads(get("/api/state"))
    if len([c for c in st["chapters"] if c["book"] == bid]) != k: bad += 1; print("WRONG PLACE", k)
    for u in ("state", "place", "people", "story", "terms", "sheet", "search?q=who+was+it+that+said"): look(u, get("/api/" + u), k)
    got = {u: len(json.loads(get("/api/" + u))) for u in ("story",)}; shown += got["story"]
    # a place halfway a chapter, asked for by address, must fall back to the chapter before
    if k < n:
        for u in ("state", "people", "terms"): look(u + " halfway", get(f"/api/{u}?book={bid}&t={(ch[k]['t0'] + ch[k]['t1']) / 2}"), k)
    v = s.View(bid)
    for mode, q in [("last15", ""), ("catchup", ""), *((None, q) for q in QS)]:
        for big in (True, False):
            system, msgs, src, _ = s.build(v, q, mode, [], big)
            look(mode or q, system + "\n" + "\n".join(m["content"] for m in msgs) + json.dumps(src, ensure_ascii=False), k, q)
    for q in QS:        # the book's own lines: found without an AI, and under an answer that knows too much
        look(q + " searched", json.dumps(s.quotes.search(v, q, s.terms(v, q)[0]), ensure_ascii=False), k, q)
        ahead = " ".join(r["text"] for r in d.execute("select text from sent where book=? and chap=? order by idx limit 12", (bid, min(k, n - 1))))
        look(q + " backed", json.dumps(s.quotes.behind(v, q, ahead, s.build(v, q, None, [], True)[2]), ensure_ascii=False), k, q)
print(f"places {len(places)}, chapters {n}, texts checked {seen}, story entries shown {shown}, notes {len(notes)}, entries {len(made)}, moments {d.execute('select count(*) from moment where book=?', (bid,)).fetchone()[0]}; from unfinished chapters: {bad}")
sys.exit(bool(bad))
