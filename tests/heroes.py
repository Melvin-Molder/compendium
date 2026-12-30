"""Which book the character switcher opens for each series. Made-up books, no AI is asked: python heroes.py <code dir>, with an empty data folder."""
import sys
sys.path.insert(0, sys.argv[1])
import server as s
bad = 0
s.ingest.opened().close()
s.sheet.HERO = {"A": ("Ann Lee", "Ann"), "B": ("Bob Ray", "Bob")}
with s.db() as d:
    for n in "ABC":
        for i in range(1, 5):
            d.execute("insert into book(id,title,series,pos,duration,stamp,source) values(?,?,?,?,?,?,?)", (f"{n}{i}", f"{n}{i}", n, i, 1000, "v:x", "storyteller"))
def is_(what, place, want):
    global bad
    p = {k: {"currentTime": t, "lastUpdate": at, "isFinished": t >= 1000, "before": bool(b)} for k, (t, at, *b) in place.items()}
    s.progress = lambda: (p, None)
    got = [(h["book"], h["live"]) for h in s.heroes(s.View())]
    bad += got != want; print("ok  " if got == want else "BAD ", what, "" if got == want else f"{got}, not {want}")
is_("one series started", {"A2": (300, 5)}, [("A2", True)])
is_("the other one is halfway", {"A2": (300, 9), "B1": (1000, 3), "B2": (400, 5)}, [("A2", True), ("B2", False)])
is_("the other one is finished", {"A2": (300, 9), **{f"B{i}": (1000, 5 - i) for i in (1, 2, 3, 4)}}, [("A2", True), ("B4", False)])
is_("finished, then partway again in an early book", {"A2": (300, 9), "B1": (1000, 1), "B2": (200, 8, 1), "B3": (1000, 3), "B4": (1000, 4)}, [("A2", True), ("B4", False)])
is_("a book opened far ahead doesn't jump a gap", {"A2": (300, 9), "B1": (1000, 5), "B2": (300, 1), "B4": (1000, 2)}, [("A2", True), ("B1", False)])
is_("listening to the other one", {"A2": (300, 5), "B1": (100, 9)}, [("B1", True), ("A2", False)])
is_("listening to a series without a sheet", {"A2": (300, 5), "C1": (100, 9)}, [("A2", False)])
print("failed:", bad)
