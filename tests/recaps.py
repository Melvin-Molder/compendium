"""A recap ("The story so far") never changes someone already known, and may bring in someone new. No AI is asked.
python recaps.py <app folder> <a copy of compendium.db>: checks the rule itself, then every recap in the copy. Changes nothing in it."""
import json, os, shutil, sqlite3, sys, tempfile
d = tempfile.mkdtemp(); shutil.copy(sys.argv[2], d + "/compendium.db"); os.environ.update(COMPENDIUM_DB=d + "/compendium.db", LOGIN="none"); sys.path.insert(0, sys.argv[1])
import server as s
bad = 0
def ok(what, good, got=""):
    global bad
    bad += not good; print("ok  " if good else "BAD ", what, "" if good else got)
for t in ("The story so far…", "Previously in The Primal Hunter", "Previously On…", "Recap", "The Story So Far", "0. Recap"): ok(t, s.recap(t))
for t in ("1. A New Town", "14. Recapture", "The Story", "A Previously Unknown Guest", "", None): ok(f"not a recap: {t}", not s.recap(t))
db = s.db(); n = new = 0
for b in db.execute("select * from book").fetchall():
    for c in db.execute("select * from chapter where book=? order by idx", (b["id"],)).fetchall():
        rows = db.execute("select key from bio where book=? and chap=?", (b["id"], c["idx"])).fetchall() if s.recap(c["title"]) else []
        if rows:
            before, after = s.profiles(b, c["idx"] - 1), s.profiles(b, c["idx"])
            n += 1; new += len(set(after) - set(before)); ch = [k for k in before if before[k] != after.get(k)]
            ok(f"{b['series']} {b['pos']:g}: nobody known changed", not ch, len(ch))
print(n, "recaps with people,", new, "people first met in one. failed:", bad); shutil.rmtree(d, ignore_errors=True); sys.exit(bool(bad))
