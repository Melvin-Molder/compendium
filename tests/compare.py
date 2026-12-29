"""Fingerprints of everything the app shows and sends for the books already there, to compare two versions. python compare.py <code dir> <out.json> [part/parts]"""
import hashlib, json, random, sys, time
sys.path.insert(0, sys.argv[1])
import server as s
if hasattr(s.ingest, "opened"): s.ingest.opened().close()
part, parts = map(int, (sys.argv[3] if len(sys.argv) > 3 else "0/1").split("/"))
random.seed(7); out, bs = {}, s.books()
fp = lambda x: hashlib.sha256(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()[:16]
QS = ["What happened recently?", "How does healing work?", "Who did she meet last?", "What level is she?", "Why did she leave?"]
p, w = s.progress(); out["warning"] = w; out["progress"] = {k: [round(m["currentTime"], 3), m.get("isFinished"), m.get("lastUpdate")] for k, m in p.items()}
out["heard"] = {b["id"]: s.heard(b, p) for b in bs}
cur = s.prep_book(p); out["prep_book"] = cur and cur["id"]
c = s.next_chapter(); out["next_chapter"] = c and [c["book"], c["idx"]]
for k, f in (("bio", s.next_bio), ("thing", lambda: s.next_bio("thingdone", s.THING_VERSION)), ("moment", s.timeline.next_chapter)):
    x = f(); out["next_" + k] = x and [x[0]["id"], x[1]["idx"]]
spots = [(None, None)] + [(b["id"], None) for b in bs] + [(b["id"], random.uniform(0, b["duration"])) for b in bs for _ in range(3)]
for n, (b, t) in enumerate(spots):
    if n % parts != part: continue
    v = s.View(b, t); o = {"cut": v.cut, "chap": v.chap, "live": [v.live["id"], v.live_t], "chapters": fp(v.chapters()), "limits": fp(v.limits), "sheet": fp(s.get_sheet(v)), "people": fp(s.people(v)),
        "story": fp([(c["c"], x) for c, x in v.notes()]), "things": fp(v.bios("thing")), "vocab": fp(sorted(s.vocab(v)[0].items())), "search": fp(s.pack(v, s.search(v, ["healing", "magic"], 12), 12))}
    for q in ("last15", "catchup", *QS):
        for big in (True, False):
            r = s.build(v, *(("", q) if q in ("last15", "catchup") else (q, None)), [], big); o[f"{q} {big}"] = fp(r)
    out[f"{b} {t}"] = o
json.dump(out, open(sys.argv[2], "w"))
print(sys.argv[1], part, len(out), "warning:", w, flush=True)
