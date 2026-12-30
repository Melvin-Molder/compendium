"""Several jobs at the same time: the order that matters is kept, nothing is done twice. Made-up books, no AI is asked: python parallel.py <code dir>, with an empty data folder."""
import collections, json, sys, threading, time as real
sys.path.insert(0, sys.argv[1])
import server as s
ai, T, bad, FAST = s.ai, s.timeline, 0, 20
class Clock:        # the worker's waits go by 20 times as fast
    time = staticmethod(lambda: real.time() * FAST); sleep = staticmethod(lambda n: real.sleep(n / FAST))
def is_(what, got, want=True):
    global bad
    ok = got == want; bad += not ok; print("ok  " if ok else "BAD ", what, "" if ok else f"{got!r}, not {want!r}")
def put(**k):
    with s.db() as d: d.executemany("insert or replace into setting values(?,?)", [(a, json.dumps(b)) for a, b in k.items()])
s.ingest.opened().close(); s.ingest.run = lambda **k: scans.append(sum(now.values())); scans = []
with s.db() as d:
    for b in "123":
        d.execute("insert into book(id,title,series,pos,duration,stamp,source) values(?,?,?,?,?,?,?)", (b, "B" + b, "S", int(b), 1000, "v:x", "storyteller"))
        d.executemany("insert into chapter values(?,?,?,?,?)", [(b, i, f"Chapter {i}", i * 100, i * 100 + 100) for i in range(10)])
s.progress = lambda: ({b: {"currentTime": 1000, "lastUpdate": int(b), "isFinished": True} for b in "123"}, None)
s.settings(); ai.save_key("claude", "x"); ai.local_models = lambda: [{"id": "m", "gb": 1}]; ai.spare = lambda a: None

lock, now, log, wrong, top, trouble = threading.Lock(), collections.Counter(), [], [], [0], {}
def job(kind, store, model="claude-haiku-5-5"):
    def run(b, c=None, *rest, **kw):
        c = c if c is not None else b
        b, i = c["book"], c["idx"]
        with lock:
            now[kind] += 1; top[0] = max(top[0], sum(now.values()))
            if kind in ("people", "things") and now[kind] > 1: wrong.append(("two at once", kind, b, i))
        real.sleep(.01 + (i * 7 + int(b) * 3 + len(kind)) % 5 / 100)
        with lock: now[kind] -= 1
        x = trouble.get((kind, b, i))
        if x: raise trouble.pop((kind, b, i))
        have = {(r[0], r[1]): r[2] for r in s.db().execute("select book,chap,model from note")}
        if kind != "note" and have.get((b, i)) != s.ai.for_books().model: wrong.append(("without its summary", kind, b, i))
        with s.db() as d: d.execute(*store(b, i))
        with lock: log.append((kind, b, i))
    return run
N = "x:" + s.NOTE_VERSION
s.write_note = job("note", lambda b, i: ("insert or replace into note values(?,?,?,?,?)", (b, i, N, s.ai.for_books().model, "{}")))
s.write_bio = job("people", lambda b, i: ("insert or replace into biodone(book,chap,stamp,ai) values(?,?,?,?)", (b, i, f"{s.BIO_VERSION}:{N}", s.ai.for_books().model)))
s.write_things = job("things", lambda b, i: ("insert or replace into thingdone values(?,?,?)", (b, i, f"{s.THING_VERSION}:{N}")))
s.write_index = job("index", lambda b, i: ("insert or replace into momentdone values(?,?,?)", (b, i, T.VERSION)))
s.tidy.wanted = lambda *a: False
class D(s.datetime.datetime):
    @classmethod
    def now(c, tz=None): return c(2026, 1, 1, 2)
s.datetime = type("m", (), {"datetime": D}); s.time = Clock
def wait(n, secs=25):
    end = real.time() + secs
    while real.time() < end and (len(log) < n or sum(now.values())): real.sleep(.05)
def check(name):
    is_(name + ": everything done, nothing twice", (len(log), len(set(log))), (120, 120)); is_(name + ": rules kept", wrong, [])
    for k in ("people", "things"): x = [y[1:] for y in log if y[0] == k]; is_(f"{name}: {k} in story order", x, sorted(x))
def again(**k):
    with s.db() as d:
        for t in ("note", "biodone", "thingdone", "momentdone"): d.execute("delete from " + t)
    log.clear(); wrong.clear(); top[0] = 0; put(**k)

# notes a local AI made before: people wait until Claude has redone them
put(engine="none", prep="claude", claude_model="claude-haiku-5-5", next_when="ask")
with s.db() as d:
    d.executemany("insert into note values(?,?,?,?,?)", [("1", i, N, "m", "{}") for i in range(10)]); d.executemany("insert into wanted values(?,?)", [(b, 1) for b in "123"])
threading.Thread(target=s.worker, daemon=True).start()
wait(120); check("Claude"); is_("Claude: six at the same time", top[0], s.AT_ONCE); is_("books are only read in when nothing is running", set(scans), {0})
print("     took", len(log), "jobs, last", log[-1])
busy = ai.Down("too many"); busy.code = 429
trouble.update({("people", "1", 4): ValueError("nonsense"), ("note", "2", 3): busy, ("things", "3", 9): ai.Down("no credit")})
again(); wait(120, 40); check("with trouble on the way"); is_("nothing given up", s.failed, set())
again(prep="local"); wait(120, 40); check("local AI"); is_("local AI: one at a time", top[0], 1)
print("failed:", bad)
