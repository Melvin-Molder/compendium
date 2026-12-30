"""When the next book is prepared. Made-up books, no AI is asked: python next_when.py <code dir>, with an empty data folder."""
import datetime, json, sys
sys.path.insert(0, sys.argv[1])
import server as s
ai, T, bad = s.ai, s.timeline, 0
s.ingest.opened().close()
def is_(what, got, want):
    global bad
    ok = got == want; bad += not ok; print("ok  " if ok else "BAD ", what, "" if ok else f"{got!r}, not {want!r}")
def put(**k):
    with s.db() as d: d.executemany("insert or replace into setting values(?,?)", [(a, json.dumps(b)) for a, b in k.items()])
with s.db() as d:
    for b in "123":
        d.execute("insert into book(id,title,series,pos,duration,stamp,source) values(?,?,?,?,?,?,?)", (b, "B" + b, "S", int(b), 1000, "v:x", "storyteller"))
        d.executemany("insert into chapter values(?,?,?,?,?)", [(b, i, f"Chapter {i}", i * 100, i * 100 + 100) for i in range(10)])
place = {}
s.progress = lambda: (place, None)
def at(**k):
    place.clear(); place.update({b[1:]: {"currentTime": t, "lastUpdate": int(b[1:]), "isFinished": t >= 1000} for b, t in k.items()})
def clock(h):
    class D(datetime.datetime):
        @classmethod
        def now(c, tz=None): return c(2026, 1, 1, h)
    s.datetime = type("m", (), {"datetime": D})
def ids(): return "".join(b["id"] for b in s.prep_books(place))
def fill(b, model="claude-haiku-5-5", steps=4, upto=10):
    with s.db() as d:
        for i in range(upto):
            d.execute("insert or replace into note values(?,?,?,?,?)", (b, i, "x:" + s.NOTE_VERSION, model, "{}"))
            if steps > 1: d.execute("insert or replace into biodone(book,chap,stamp,ai) values(?,?,?,?)", (b, i, f"{s.BIO_VERSION}:x:{s.NOTE_VERSION}", model))
            if steps > 1: d.execute("insert or replace into editdone values(?,?,?)", (b, i, f"{s.EDIT_VERSION}:{s.BIO_VERSION}:x:{s.NOTE_VERSION}"))
            if steps > 2: d.execute("insert or replace into thingdone values(?,?,?)", (b, i, f"{s.THING_VERSION}:x:{s.NOTE_VERSION}"))
            if steps > 3: d.execute("insert or replace into momentdone values(?,?,?)", (b, i, T.VERSION))
def wipe():
    with s.db() as d:
        for t in ("note", "biodone", "thingdone", "momentdone", "editdone", "wanted"): d.execute("delete from " + t)
    s.failed.clear()
def nxt():
    c = s.next_chapter(); return c and (c["book"], c["idx"])
def step(x): return x and (x[0]["id"], x[1]["idx"])
s.settings()
ai.save_key("claude", "x"); ai.local_models = lambda: [{"id": "m", "gb": 1}]
put(engine="none", prep="claude", claude_model="claude-haiku-5-5"); clock(12)

is_("nothing started", (ids(), nxt(), s.ahead(place)), ("", None, None))
for mode, half, near, over in (("finish", "1", "1", "12"), ("start", "1", "1", "1"), ("left", "1", "12", "12"), ("ask", "", "", "")):
    put(next_when=mode, next_left=20); r = []
    for t in (500, 805, 1000): at(b1=t); r.append(ids())
    is_(mode + ": halfway, 20% left, finished", r, [half, near, over])
put(next_when="left", next_left=100); at(b1=5); is_("100% left: as soon as the one before is started", ids(), "12")
put(next_left=20); at(b1=700); is_("30% left is not yet 20%", ids(), "1")
put(next_when="start"); at(b1=1000, b2=1); is_("start: once it's started", ids(), "2")
at(b1=1000, b2=1000, b3=1000); is_("the last book of a series", ids(), "3")

put(next_when="left"); wipe(); at(b1=900); fill("1", steps=1)
is_("next book's chapters come after the current book's", nxt(), ("2", 0))
fill("2", steps=1); is_("then who's who, in story order", step(s.next_bio()), ("1", 0))
fill("1"); is_("and on into the next book", (step(s.next_bio()), step(s.next_bio("thingdone", s.THING_VERSION)), step(T.next_chapter())), (("2", 0),) * 3)
fill("2"); is_("nothing past the next book", (nxt(), s.next_bio(), T.next_chapter()), (None, None, None))

put(next_when="ask"); wipe(); at(b1=500)
is_("ask: not even finished chapters", (nxt(), s.next_bio(), T.next_chapter()), (None, None, None))
a = s.ahead(place); is_("ask: the button is for the current book first", (a["id"], a["state"], a["current"]), ("1", "no", True))
with s.db() as d: d.execute("insert into wanted values('1',1)")
is_("asked for: finished chapters, then the rest", nxt(), ("1", 3)); fill("1", upto=5, steps=1); is_("the rest", nxt(), ("1", 5))
is_("shown as being prepared", s.ahead(place)["state"] , "no"); is_("that is about the next book", s.ahead(place)["id"], "2")
fill("1"); is_("current ready: the button is for the next one", (s.ahead(place)["id"], s.ahead(place)["state"]), ("2", "no"))
with s.db() as d: d.execute("insert into wanted values('2',2)")
is_("asked for the next: it starts", (nxt(), s.ahead(place)["state"]), (("2", 0), "queued"))
fill("2"); is_("and is ready", (nxt(), s.ahead(place)["state"], s.ahead(place)["left"]), (None, "ready", 0))
s.failed.add(("moments", "2", 3))
with s.db() as d: d.execute("delete from momentdone where book='2' and chap=3")
is_("a failed part is reported", (s.ahead(place)["state"], s.ahead(place)["failed"]), ("ready", 1))
fill("2", model="m"); is_("notes from a local AI are done again by Claude", nxt(), ("2", 0))

put(prep="local", next_when="finish"); wipe(); at(b1=500); fill("1", model="m", upto=5)
is_("local: chapters ahead wait for the night", nxt(), None); clock(2); is_("local at night", nxt(), ("1", 5))
fill("1", model="m"); is_("local keeps to the setting too", nxt(), None); at(b1=1000); is_("local after finishing", nxt(), ("2", 0))
clock(12); is_("by day it waits", nxt(), None)
with s.db() as d: d.execute("insert into wanted values('2',2)")
is_("unless asked for", nxt(), ("2", 0)); clock(7); is_("never during the morning break", nxt(), None)
put(prep="none"); is_("no AI: no button", s.ahead(place), None)

# another series, finished before: free until asked for, then one book at a time
with s.db() as d:
    for b in "78":
        d.execute("insert into book(id,title,series,pos,duration,stamp,source) values(?,?,?,?,?,?,?)", (b, "B" + b, "Old", int(b), 1000, "v:x", "storyteller"))
        d.executemany("insert into chapter values(?,?,?,?,?)", [(b, i, f"Chapter {i}", i * 100, i * 100 + 100) for i in range(10)])
def seen(): at(b1=1000, b2=500); place.update({b: {"currentTime": 1000, "lastUpdate": 0, "isFinished": True} for b in "78"})
def want(*b):
    with s.db() as d: d.executemany("insert or replace into wanted values(?,1)", [(x,) for x in b])
clock(12); seen()
for mode in s.NEXT_WHEN:
    put(prep="claude", next_when=mode); wipe(); fill("1"); fill("2")
    is_(mode + ": a finished series costs nothing", (nxt(), s.next_bio(), T.next_chapter()), (None, None, None))
put(next_when="finish"); place["7"].update(currentTime=100, isFinished=False, before=True); a = s.ahead(place, "8")
is_("a book heard again still counts as finished", a["of"], 2); is_("and is known to the end from a later one", s.View("8").limits["7"], 1001)
a = s.ahead(place, "8"); is_("its button is for the first book", (a["id"], a["state"], a["of"], a["rest"]), ("7", "no", 2, ["7", "8"]))
is_("the current series keeps its own button", s.ahead(place, "2")["id"], "3")
want("7", "8"); is_("asked for: the first book first", nxt(), ("7", 0)); fill("7", steps=1)
is_("then its people, while the next book's summaries are made", (nxt(), step(s.next_bio())), (("8", 0), ("7", 0)))
put(prep="local"); fill("7", model="m", steps=1); fill("1", model="m"); fill("2", model="m"); clock(2)
is_("a local AI finishes the first book before the next", nxt(), None); put(prep="claude"); fill("7", steps=1); fill("1"); fill("2"); clock(12)
fill("7"); is_("then the next", (nxt(), s.ahead(place, "8")["id"], s.ahead(place, "8")["rest"]), (("8", 0), "8", []))
fill("8"); is_("all ready", (nxt(), s.ahead(place, "7")["state"]), (None, "ready"))
wipe(); want("7"); fill("1"); is_("the book being heard goes first", nxt()[0], "2")
print("failed:", bad); sys.exit(bool(bad))
