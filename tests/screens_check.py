"""Every status screen in the books against the sheet: python screens_check.py <app folder> <folder with paragraphs> <series>
The screens are read here a second time, line by line and with other rules than app/screens.py, and compared with the sheet
at that moment. Just before each screen shows how well the messages in between were followed.
A paragraph file is {"series", "pos", "paras": [[idx, chap, rel, text], ...]} for one book, outside this repository."""
import glob, json, os, re, sys
sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import screens
folder, series = sys.argv[2:4]
cfg = screens.SERIES[series]
books = sorted((json.load(open(f, encoding="utf8")) for f in glob.glob(folder + "/*.json") if re.sub(r"\W+", "_", series) + "__" in f), key=lambda b: b["pos"])
flat = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
same = {flat(n): flat(g[0]) for g in cfg["same"] for n in g}
canon = lambda n: same.get(flat(n), flat(n))
SECT = {"skills": "S", "active skills": "S", "passive skills": "P", "constructs": "C", "tokens": None, "dao": "D"}


def raw(P, i):
    """The numbers and names printed from line i on"""
    o, sec = {}, None
    for t in P[i + 1:i + 60]:
        t = t.strip().strip("[]") if not t.startswith("[…") else t
        if len(t) > 90 and not re.match(r"(Limited )?Titles|Dao|Strength|Endurance|Traits", t):
            break
        m = re.match(r"(Level|Strength|Dexterity|Constitution|Endurance|Vitality|Intelligence|Wisdom|Luck|Mana)(?: \(Stage[^)]*\))?:? ?([\d,]+)", t)
        if m and (m[1] != "Mana" or "Constitution" in o):
            o[m[1]] = int(m[2].replace(",", "")); continue
        h = re.match(r"([A-Za-z ]+?) ?(?:\(\d+/\d+\))?:", t)
        if h and h[1].lower() in SECT:
            sec = SECT[h[1].lower()]
            if sec == "D":
                for x in t.split(":", 1)[1].split(","):
                    n, st = re.match(r"\s*(.+?) [–-] (\w+)", x).groups(); o["D " + canon(n)] = st
            continue
        if re.match(r"Traits", t):
            for x in t.split(":", 1)[1].split(","): o["T " + canon(re.sub(r" \(.*| \d/\d", "", x))] = 1
            continue
        m = re.match(r"(Limited )?Titles:? ?(.*)", t)
        if m:
            for x in filter(lambda x: x.strip(" -"), re.sub(r"\[(…|\.\.\.)\]", "", m[2]).split(",")): o["N " + canon(x)] = 1
            continue
        m = re.match(r"(?:Primary )?Class[:\[]+ ?(.+)", t)
        if m:
            o["class"] = flat(re.sub(r"\(.*\)|^\[?[A-F]-\w+\]", "", m[1])); continue
        m = re.match(r"(.+?) ?(?:\(([^)]*)\))? ?[-–] Level (\d+)$", t)
        if m and sec == "S":
            o["S " + canon(m[1])] = int(m[3]); continue
        m = re.match(r"(.+?) \(([\w ]+)\)", t)
        if m and sec in ("P", "C"):
            o[sec + " " + canon(m[1])] = m[2].lower() if sec == "P" else 1
        if ":" not in t and re.search(r"[.!?”]$", t):
            break
    return o


def mine(sh):
    c = next((c for c in sh["classes"] if c.get("form", "") == sh["form"]), None)
    o = {k: v["value"] for k, v in sh["stats"].items()}
    if c:
        o["Level"], o["class"] = c["lvl"], flat(c["name"])
    for s in sh["skills"]:
        n = canon(s["name"].split(" (")[0])
        if s["slot"] == 0: o["N " + canon(s["name"])] = 1
        elif s["levels"]: o["S " + n] = s["lvl"][1]
        elif cfg.get("forms"): o[("D " if s["slot"] == 2 else "K ") + n] = s["rarity"]
        else: o[" PCT"[s["slot"] - 1] + " " + n] = s["rarity"].lower().split(", stage")[0] if s["slot"] == 2 else 1
    return o


ev, bad, seen, lines, pre, pre_ok, prev = [], 0, 0, 0, 0, 0, {}
lost = {}
for b in books:
    P = [p[3] for p in b["paras"]]
    got = [([b["pos"], e[1], e[2]], e[3], e[4], e[0]) for e in screens.parse(b["paras"], series)]
    starts = [i for i, t in enumerate(P) if re.match(r"\[?Name: " + cfg["name"], t)]
    got_screens = [k for k, e in enumerate(got) if e[1] == "screen"]
    if len(starts) != len(got_screens): print(f"!! book {b['pos']:g}: {len(starts)} screens, {len(got_screens)} read")
    for i, k in zip(starts, got_screens):
        r, before, now = raw(P, i), mine(screens.fold(ev + [e[:3] for e in got[:k]], series)), mine(screens.fold(ev + [e[:3] for e in got[:k + 1]], series))
        seen += 1; lines += len(r)
        wrong = {x: (v, now.get(x)) for x, v in r.items() if now.get(x) != v and not (x == "class" and v in ("unavailable", "") and now.get(x) == "noclassyet")}
        kinds = {x[0] for x in r if x[1:2] == " "}
        extra = [x for x in now if x[1:2] == " " and x[0] in kinds and x not in r and not (x[0] == "N" and any(re.search(r"\[(…|\.\.\.)\]", t) for t in P[i:i + 14]))]
        if wrong or extra: bad += 1; print(f"book {b['pos']:g} para {i}: printed/sheet {wrong} extra {extra}")
        for x, v in r.items():
            if x == "Level" or x[:2] in ("S ", "D "):
                if before and (x in before or x[1:2] == " "):
                    pre += 1; pre_ok += before.get(x) == v
                    if before.get(x) != v: lost.setdefault(f"{b['pos']:g}@{i}", []).append(f"{x} {before.get(x)}->{v}")
    ev += [e[:3] for e in got]
print(f"{series}: {seen} screens, {lines} lines compared, {bad} screens with a difference")
print(f"just before a screen: {pre_ok} of {pre} levels and stages already right")
if "-v" in sys.argv: print("\n".join(f"  {k}: {', '.join(v)}" for k, v in lost.items()))
sh = screens.fold(ev, series)
print("end:", [(c["label"], c["name"], c["lvl"], c["was"]) for c in sh["classes"]], sh["facts"], "| kills", len(sh["kills"]))
print("no text:", sum(not s["desc"] for s in sh["skills"]), "of", len(sh["skills"]))
if "-v" in sys.argv:
    for s in sh["skills"]: print("  ", s["slot"], s["type"], "|", s["name"], "|", s["rarity"], "| was", s["was"], "| text" if s["desc"] else "|", len(s["desc"]))
