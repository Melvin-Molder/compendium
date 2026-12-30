"""A changed series file makes the sheet again without importing the book: python tests/renew.py. Made-up text, own empty folder, no AI."""
import json, os, sys, tempfile
D = tempfile.mkdtemp(); os.makedirs(D + "/series")
os.environ.update(COMPENDIUM_DB=D + "/c.db", ST_DATA=D + "/none")
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
R = {"series": "The Night Baker", "hero": "Ann Lee", "first": "Ann", "reader": "messages", "groups": [{"id": "s", "name": "Skills"}],
     "messages": [{"is": "skill", "group": "s", "line": "Your {name} skill is now level {level}"}]}
def write(r, n="baker"):
    with open(f"{D}/series/{n}.json", "w") as f: f.write(r if isinstance(r, str) else json.dumps(r))
write(R); write("{ not json", "bad"); write({**R, "series": "X", "mesages": []}, "typo")
import ingest, series, sheet
bad = 0
def is_(what, got, want):
    global bad
    bad += got != want; print("ok  " if got == want else "BAD ", what, "" if got == want else f"{got!r}, not {want!r}")
is_("own folder is read, bad files are left out", ("night baker series" in series.ALL, "X" in series.ALL, "The Wandering Inn" in series.ALL), (True, False, True))
is_("names are loose in the sheet too", (sheet.HERO.get("Night Baker"), sheet.SHE.get("The Night Baker"), sheet.HERO.get("Cooking")), (("Ann Lee", "Ann"), ("they", "them"), None))
c = ingest.opened()
c.execute("insert into book(id,title,series,pos,duration,stamp,source) values('b','b','Night Baker',1,100,'x','epub')")
cols = [r[1] for r in c.execute("pragma table_info(sent)")]
for i, t in enumerate(["She slept.", "Your Baking skill is now level 2!", "Your oven has grown to level 5!"]):
    v = {"book": "b", "idx": i, "para": i, "chap": 0, "t0": i, "rel": float(i), "text": t}
    c.execute(f"insert into sent({','.join(k for k in v if k in cols)}) values({','.join('?' for k in v if k in cols)})", [v[k] for k in v if k in cols])
c.commit(); log = []
n = lambda: c.execute("select count(*) from event").fetchone()[0]
ingest.renew(c, log.append); is_("made the first time", (n(), len(log)), (1, 1))
ingest.renew(c, log.append); is_("nothing to do the second time", (n(), len(log)), (1, 1))
R["messages"].append({"is": "skill", "group": "s", "line": "Your {name} has grown to level {level}"}); write(R)
series.ALL.update(series.load(lambda m: None)); ingest.renew(c, log.append); is_("made again after a change", (n(), len(log)), (2, 2))
is_("the book itself is untouched", c.execute("select count(*) from sent").fetchone()[0], 3)
c.close(); print("failed:", bad); sys.exit(bool(bad))
