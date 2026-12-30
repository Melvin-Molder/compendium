"""Character sheet for books that print the whole status screen every so often: "Name: ..., Level: ..., Strength: ...,
Skills: ...". One set of rules for all of them; what differs per series is plain data in SERIES.
Same two steps as sheet.py: parse() finds timed events, fold() uses only those heard so far.
A screen is one event, timed at its last line, so nothing of it shows before all of it has been heard."""
import re
import longscreens

SERIES = {
    "Hell Difficulty Tutorial": {
        "name": "Nathaniel Gwyn", "first": "Nathaniel", "pron": ("he", "him"),
        "stats": ["Mana", "Constitution", "Strength", "Dexterity"],
        "facts": ["Title", "Subclass", "Floor", "Mana stage", "Skill Points", "Stat Points", "Shards"],
        "sections": {"skills": 1, "active skills": 1, "passive skills": 2, "constructs": 3, "traits": 4},
        "groups": {1: "Active skills", 2: "Passive skills", 3: "Constructs", 4: "Traits"},
        "kinds": {1: "Active skill", 2: "Passive skill", 3: "Construct", 4: "Trait"},
        "history": "Level",
        # one thing under names that changed over time (or a misprint), oldest first
        "same": [["Armanent", "Armament"], ["Kinetic Mana Heart", "Thermokinetic Mana Heart"]],
    },
    "Defiance of the Fall": {
        "name": "Zachary Atwood", "first": "Zac", "pron": ("he", "him"),
        "stats": ["Strength", "Dexterity", "Endurance", "Vitality", "Intelligence", "Wisdom", "Luck"],
        "facts": ["Race", "Alignment", "Core", "Free Points", "Nexus Coins"],
        "sections": {"dao": 2, "titles": 0, "limited titles": 0},
        "groups": {2: "Dao", 1: "Skills"},
        "kinds": {0: "Title", 1: "Skill", 2: "Dao"},
        "history": "Stage",
        "forms": True,          # a class and level of its own for each race he can take on
        "not_titles": r"Gate of |Core$",
        "same": [["Demon Slayer", "Demon Slayer I"], ["Monarch-Select", "Monarch Select", "Sovereign-Select"], ["Cosmic Introduction", "Cosmic Entity"],
                 ["Arcadia’s Judgement", "Arcadia’s Judgment"]],
    },
    "Welcome to the Multiverse": {
        "name": "Silas Renner", "first": "Silas", "pron": ("he", "him"), "long": True,      # one item per line under headings: longscreens.py
        "stats": longscreens.STATS.split("|"), "history": "Rarity",
        "extra": {"Creator of Fate": "Fey System class"},        # levels next to class and occupation
        "same": [["Darje Lineage Evolution", "Darje Lineage"], ["Terra-kinesis", "Terrakinesis"], ["My Friend Sing My Praises", "My Friends Sing My Praises"]],
    },
}
RARE = r"(?:(?:lower|low|mid|upper|high|unique) )?(?:common|uncommon|rare|epic|arcane|legendary)"
STAGE = "Early|Middle|High|Late|Peak"
DASH = r" ?[-–] ?"
ATTR = r"(?:stats?|attributes?|Strength|Dexterity|Endurance|Vitality|Intelligence|Wisdom|Luck)"


def key(n):
    return re.sub(r"[^a-z0-9]", "", n.lower())


def num(s):
    return int(re.sub(r"\D", "", s))


def cap(s):
    return " ".join(w[:1].upper() + w[1:] for w in s.split())


def item(t):
    """'Focus (Dual Focus) - Level 12' or 'Phoenix Embrace (mid epic)' -> name, level, mark"""
    t = t.strip(" []")
    m = re.match(r"(.+?)" + DASH + r"Level (\d+)$", t)
    if m:
        return m[1].strip(), int(m[2]), None
    m = re.match(r"(.+?) \((" + RARE + r"|Construct|Passive)\)(?: (\d/\d))?$", t, re.I)
    if m:
        mark = cap(m[2]) if re.match(RARE, m[2], re.I) else ""
        return m[1], None, ", ".join(x for x in (mark, m[3] and "stage " + m[3]) if x)
    m = re.match(r"(.+?) (\d/\d)$", t)
    if m:
        return m[1], None, "Stage " + m[2]
    m = re.match(r"(.+?)" + DASH + "(" + STAGE + r")$", t)
    return (m[1].strip(), None, m[2]) if m else (t, None, "")


def screen(T, i, cfg):
    """Reads the status screen that starts at line i -> (its last line, what it says)"""
    d = {"level": None, "cls": None, "grade": None, "race": None, "stats": {}, "facts": {}, "lists": {}, "cut": False, "limited": []}
    sec, last, j = None, i, i + 1
    while j < min(i + 70, len(T)):
        t = re.sub(r"\[([^\[\]]*\[[^\[\]]*\])\]$", r"\1", T[j].strip())
        t = t[1:-1] if re.fullmatch(r"\[[^\[\]]+:[^\[\]]*\]", t) else t
        m = re.match(r"([A-Za-z][A-Za-z -]*?) ?(?:\((?:\d+/\d+|Stage [^)]*)\))?\[?(?::|-$|(?<=Limited Titles)|(?<=Level)|(?<=Free Points)(?= )) ?(.*)$", t)
        k, v = (m[1], m[2].strip()) if m else (None, None)
        low = (k or "").lower().replace("sub-class", "subclass")
        if low == "level" and re.fullmatch(r"\d+", v):
            d["level"], sec = int(v), None
        elif low in ("class", "primary class"):
            x = re.match(r"\[?([A-Z]+-\w+)\] ?(.+)$", v) or re.match(r"(.+?) \((" + RARE + r")\)$", v, re.I)
            none = v in ("—", "–", "-", "", "Unavailable")
            d["cls"], d["grade"] = ("", None) if none else (v, None) if not x else (x[2], x[1]) if "-" in x[1] and low == "class" else (x[1], cap(x[2]))
        elif low == "race":
            x = re.match(r"(?:\[(\w+)\] )?(\w+)", v)
            d["race"], d["facts"]["Race"] = x[2], (v.split("] ")[-1] + (f", {x[1]} grade" if x[1] else "")).replace(" - ", " – ")
        elif k in cfg["stats"] and re.match(r"\d", v):
            d["stats"][k], sec = num(re.match(r"[\d,]+", v)[0]), None
            x = re.search(r"\(Stage (\d/\d)" + DASH + r"(.+?)\): [\d,]+ \+ ([\d,]+)", t)
            if x:
                d["facts"]["Mana stage"] = f"{x[2]}, stage {x[1]}, +{int(num(x[3])):,}"
        elif low in cfg["sections"]:
            sec = low
            l = d["lists"].setdefault(str(cfg["sections"][low]), [])
            if v:
                if re.match(r"\[(…|\.\.\.)\]", v):
                    d["cut"], v = True, v.split("]", 1)[1]
                got = [item(x) for x in v.split(", ") if x.strip(" -")]
                l += got
                if low == "limited titles":
                    d["limited"] = [x[0] for x in got]
        elif low in ("tokens", "upgrade token", "difficulty change token"):
            sec = "tokens"
        elif cap(low) in cfg["facts"] or k in cfg["facts"]:
            x = re.match(r"\[(.+?)\] ?(.*)$", v)
            d["facts"][cap(low)] = v if not x else x[1] if not x[2] else f"{x[2]} ({x[1]}" + (" grade)" if low in ("core", "nexus coins") else ")")
            sec = None
        elif low in ("difficulty", "time left until forced return", "free stats", "mana"):
            if low == "free stats":
                d["facts"]["Free Points"] = v
        elif sec == "tokens" and len(t) < 70 and not re.search(r"[.!?”]$", t):
            pass
        elif sec and not cfg.get("forms") and (item(t)[1] is not None or re.search(r"\((?:" + RARE + r"|Construct|Passive)\)(?: \d/\d)?$", t, re.I)):
            d["lists"][str(cfg["sections"][sec])].append(item(t))
        else:
            break
        last, j = j, j + 1
    return last, d


def parse(paras, series):
    """paras: [(idx, chap, rel, text)] of one book -> [(idx, chap, rel, kind, data)]"""
    if SERIES[series].get("long"):
        return longscreens.parse(paras, SERIES[series])
    cfg, T, ev, skip = SERIES[series], [p[3] for p in paras], [], -1

    def add(i, kind, **d):
        ev.append((paras[i][0], paras[i][1], paras[i][2], kind, d))

    for i, t in enumerate(T):
        if i <= skip:
            continue
        m = re.match(r"\[?Name: ([^\]]+)", t)
        if m:
            skip, d = screen(T, i, cfg)
            if m[1].strip() == cfg["name"] and (d["stats"] or d["level"] is not None or len(d["facts"]) + len(d["lists"]) > 1):
                add(skip, "screen", **d)
            continue
        if cfg.get("forms"):
            u = t.strip(" []") if t.startswith("[") and t.rstrip().endswith("]") else t
            m = re.match(r"(?:\[?([A-Z])\] )?(.{3,60}?)\.?" + DASH + r"Proficiency: (?:(" + STAGE + r")\.|-\.)? ?(.+)$", u) or \
                re.match(r"()([A-Z][^.“”:\[]{2,60}?) \((" + STAGE + r")\): (.+)$", u)
            if m:
                dao = re.search(ATTR + r" ?\+ ?\d", m[4]) and "Proficiency" not in u
                add(i, "line", slot=2 if dao else 1, name=m[2], mark=m[3] or "", grade=m[1], text=re.sub(r"\.? ?Upgradeable\.?$", "", m[4]).strip())
                continue
            m = re.match(r"([A-Z][^:“”?]{2,60}?)(?: [\[(](Limited)[\])])?: ([^“”?]+)$", u)
            if m and re.search(ATTR + r" ?\+ ?\d|\+\d+%|\b\d+% ?" + ATTR, m[3], re.I) and not re.search(r"\(\d[\d,]*/[\d,]+\)", m[3]):
                full = t.startswith("[") and "Reward:" in t and not re.search(cfg["not_titles"], m[1])
                add(i, "title", name=m[1].strip(), text=m[3].strip(), limited=bool(m[2]), gain=full)
            continue
        m = re.match(r"\[Level (\d+) > Level (\d+)\]", t)
        if m:
            add(i, "up", a=int(m[1]), b=int(m[2]))
            continue
        m = re.match(r"\[(.+?)" + DASH + r"Level (\d+) > (.+?)" + DASH + r"Level (\d+)\]", t)
        if m:
            new = int(m[2]) == 0 and any(re.search(r"acquired|new skill", u) for u in T[max(0, i - 3):i])
            add(i, "skill", name=m[3], a=int(m[2]), b=int(m[4]), new=new, was=m[1] if key(m[1].split(" (")[0]) != key(m[3].split(" (")[0]) else None)
            continue
        m = re.search(r"combin(?:ed|ing) \[([^\]]+)\] (?:and|with) \[([^\]]+)\]", t)
        if m and re.match(r"Congratulations", t):
            add(i, "merge", a=[m[1], m[2]])
            continue
        m = re.match(r"You have acquired \[(.+?)" + DASH + r"Level (\d+)\]", t)
        if m:
            add(i, "skill", name=m[1], a=0, b=int(m[2]), new=True)
            continue
        m = re.match(r"\[You have defeated (?:an? |the )?(.+?)(?:,| ?[-–]) Level ([\d,?]+)\]", t, re.I)
        if m:
            add(i, "kill", name=m[1][:1].upper() + m[1][1:], lvl=m[2], group=False, n=1)
            continue
        m = re.match(r"Active Skills?: \[?([A-Z][^\].“”(]{2,50}?)\]?(?: [-–] (.{25,}))?$", t, re.I)       # active skills are offered without a rarity
        if m:
            text = m[2] or (T[i + 1] if i + 1 < len(T) and len(T[i + 1]) > 50 else "")
            if text:
                add(i if m[2] else i + 1, "text", name=m[1], text=text)
            continue
        m = re.match(r"(?:(?:Passive|Active) Skill: )?([A-Z][^.“”:(]{2,60}) \((" + RARE + r"|Passive)\)(?: ?[-–:] ?)?(.*)$", t, re.I)
        text = m and (m[3] if len(m[3]) > 25 else T[i + 1] if not m[3] and i + 1 < len(T) and len(T[i + 1]) > 50 else "")
        if text and text[0] not in "“‘[(" and not re.match(r"(?:Active|Passive) Skill", text, re.I) and not re.search(r"\b(?:I|I’m|my)\b", text):
            add(i if text == m[3] else i + 1, "text", name=m[1], text=text)
            continue
        m = re.match(r"([A-Z][A-Za-z’ -]{3,40}): ([A-Z][^“”]{40,})$", t)
        if m and not re.search(r"\b(?:I|I’m|my)\b", m[2]):
            add(i, "text", name=m[1], text=m[2])
    return ev


def fold(events, series):
    """events: [(where, kind, data)] already cut at the listener's position."""
    cfg = SERIES[series]
    if cfg.get("long"):
        return longscreens.fold(events, cfg)
    chain = {key(n): (g, i) for g in cfg["same"] for i, n in enumerate(g)}
    classes, skills, forms, kills, texts, gone, facts, form = {}, {}, {}, [], {}, [], {}, None

    def base(n):
        return key(n.split(" (")[0])

    def find(n):
        """The key a thing is kept under, also when it had another name before. Second: whether that name is the newer one."""
        k = base(n)
        if k in skills or k not in chain:
            return k, False
        g, i = chain[k]
        return next(((key(x), j > i) for j, x in enumerate(g) if key(x) in skills), (k, False))

    def put(w, n, slot, mark="", lvl=None, kind=None, shown=False):
        k, newer = find(n)
        s = skills.get(k)
        if not s:
            s = skills[k] = {"name": n, "slot": slot, "rarity": "", "history": [], "was": [], "gained": w, "shown": shown, "levels": lvl is not None}
        elif base(n) != k and not newer:
            s["was"].append(s["name"])
            k = base(n)
            skills[k] = skills.pop(find(s["name"])[0])
        if not newer:
            s["name"] = n
        s["type"] = kind or cfg["kinds"][slot]
        now = lvl if lvl is not None else mark
        if (lvl is not None or mark) and (not s["history"] or s["history"][-1][1] != now):
            s["history"].append([w, now])
            s["at"] = w
        s["rarity"] = f"Level {lvl}" if lvl is not None else mark
        return k

    def level(w, slot, lvl):
        c = classes[slot]
        if lvl != c["lvl"]:
            c["history"].append([w, lvl])
            c["lvl"], c["at"] = lvl, w

    for w, kind, d in events:
        if kind == "screen":
            form = d["race"] if cfg.get("forms") else ""
            slot = next((c["slot"] for c in classes.values() if c["form"] == form), len(classes) + 1)
            c = classes.get(slot)
            name = d["cls"] or (c["name"] if c and d["cls"] is None else "No class yet")
            if not c:
                c = classes[slot] = {"slot": slot, "form": form, "name": name, "lvl": None, "history": [], "was": [], "gained": w, "at": w}
            elif key(c["name"]) != key(name):
                if c["name"] != "No class yet":
                    c["was"].append(c["name"])
                    c.setdefault("evolved", []).append([w, c["name"], name])
            c["name"] = name
            if d["cls"] is not None:
                c["label"] = ", ".join(x for x in (form or ("Class" if d["cls"] else ""), d["grade"]) if x)
            if d["level"] is not None:
                level(w, slot, d["level"])
            facts = {k: d["facts"][k] for k in cfg["facts"] if k in d["facts"]} if d["stats"] else {**facts, **d["facts"]}
            st = forms.setdefault(form, {})
            for k, n in d["stats"].items():
                v = st.setdefault(k, {"value": 0, "history": []})
                if v["value"] != n or not v["history"]:
                    v["history"].append([w, n])
                v["value"], v["at"] = n, w
            for sl, items in d["lists"].items():
                sl, now = int(sl), set()
                for n, lvl, mark in items:
                    lim = n in d["limited"]
                    whole = f"{n} – {mark}" if sl == 0 and mark else n       # a title like "The Final Twilight – Early" stays whole
                    now.add(put(w, whole, sl, "" if sl == 0 else mark, lvl, "Limited title" if lim else None, True))
                for k in [k for k, s in skills.items() if s["slot"] == sl and k not in now]:
                    if sl == 0 and d["cut"] and skills[k]["type"] != "Limited title":
                        continue        # the screen says "[…]": only the latest titles are printed
                    gone.append(skills.pop(k))
        elif kind == "up":
            c = classes.get(1)
            if c and c["lvl"] is not None and 0 <= d["a"] - c["lvl"] <= 25 and d["b"] > d["a"]:     # someone else's level doesn't continue from this one
                level(w, 1, d["b"])
        elif kind == "skill":
            old = skills.get(find(d["was"])[0]) if d.get("was") else None
            if old and old["levels"] and 0 <= d["a"] - old["history"][-1][1] <= 8:      # a new name, usually with a lower level
                old["was"].append(old["name"])
                skills[base(d["name"])] = skills.pop(find(d["was"])[0])
                put(w, d["name"], 1, lvl=d["b"])
                continue
            s = skills.get(find(d["name"])[0])
            if not s and d["a"] <= 3 or d["new"] and (not s or s["history"][-1][1] < d["b"]):
                put(w, d["name"], 1, lvl=d["b"])
            elif s and s["levels"] and 0 <= d["a"] - s["history"][-1][1] <= 8 and d["b"] > d["a"]:
                put(w, d["name"], 1, lvl=d["b"])
        elif kind == "merge":
            ks = [find(a)[0] for a in d["a"]]
            if all(k in skills for k in ks):
                gone += [skills.pop(k) for k in ks]
        elif kind == "line":
            k = base(d["name"])
            if d["slot"] == 2:          # "Trees (Peak)" is the Seed of Trees; only ones a screen has shown, others' are read out too
                k = next((x for x, s in skills.items() if s["slot"] == 2 and (x == k or x.endswith("of" + k))), None)
                if not k:
                    continue
                put(w, skills[k]["name"], 2, d["mark"])
            else:
                old = skills.get(find(d["name"])[0])
                grade = d["grade"] or (old or {}).get("grade")
                k = put(w, d["name"], 1, ", ".join(x for x in (d["mark"], f"{grade} grade" if grade else "") if x))
                skills[k]["grade"] = grade
            texts.setdefault(k, []).append({"at": w, "text": d["text"]})
        elif kind == "title":
            if d["gain"]:
                put(w, d["name"], 0, kind="Limited title" if d["limited"] or skills.get(find(d["name"])[0], {}).get("type") == "Limited title" else None)
            texts.setdefault(key(d["name"]), []).append({"at": w, "text": d["text"]})
        elif kind == "text":
            texts.setdefault(base(d["name"]), []).append({"at": w, "text": d["text"]})
        elif kind == "kill":
            kills.append({"at": w, **d})

    def told(names):
        l = []
        for x in sorted((x for k in dict.fromkeys(names) for x in texts.get(k, [])), key=lambda x: x["at"]):
            if not l or l[-1]["text"] != x["text"]:
                l.append({**x, "category": None})
        return l

    for s in [*skills.values(), *gone]:
        extra = re.findall(r"\(([^)]+)\)", s["name"])
        s["desc"] = told([k for n in [*s["was"], s["name"]] for k in (base(n), key(n.split(" – ")[0]))] + [key(x) for x in extra])
        s["lvl"] = [1, s["history"][-1][1] if s["levels"] else 0]
        s.pop("grade", None)
    for c in classes.values():
        c["lvl"], c["skills"] = c["lvl"] or 0, []
        c["text"] = next((x["text"] for x in reversed(told([key(c["name"])]))), "")
        if not cfg.get("forms"):
            c["skills"] = [s["name"] for s in skills.values() if s["slot"] == 1]
    def rank(s):        # highest level first, or best grade and then furthest along; titles stay in the order they came
        if s["levels"]:
            return (0, -s["lvl"][1], 0, s["name"])
        if s["slot"] == 1:
            stage, _, grade = s["rarity"].rpartition(", ") if "grade" in s["rarity"] else (s["rarity"], "", "Z")
            return (1, "SABCDEF".find(grade[0]) % 8, -STAGE.split("|").index(stage) if stage in STAGE.split("|") else 1, s["name"])
        return (1, 0, 0, "")
    return {"name": cfg["name"], "style": "screen", "classes": [classes[k] for k in sorted(classes)],
            "skills": sorted(skills.values(), key=lambda s: (s["slot"], rank(s))), "gone": gone,
            "stats": {k: forms[form][k] for k in cfg["stats"] if k in forms[form]} if form is not None else {}, "form": form or "", "facts": facts,
            "groups": [[k, n] for k, n in cfg["groups"].items()], "history": cfg["history"], "points_since": 0, "kills": kills, "options": []}
