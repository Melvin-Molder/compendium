"""Character sheet for a book that prints very long status screens, one item per line under headings ("Titles:", "Core Spells", ...).
Same two steps as sheet.py. A screen is one event, timed at the last line that is used, so nothing of it shows before that has been heard.
Between screens only two kinds of message count: a new level, and "Something: 12 >> 15" when 12 is where it stood."""
import re

RARE = ["basic", "common", "uncommon", "rare", "epic", "legendary", "ascendant"]
MARK = r"\( ?((?:[A-Za-z]+-)?(?:" + "|".join(RARE) + r")|Refined)(?:[ +-]*(\d+)%)?[^)]*\)"
STATS = "Strength|Dexterity|Agility|Vitality|Durability|Endurance|Mind|Will|Charisma|Perception"
TITLE, ACTIVE, PASSIVE, SPELL, TRAIT, SKILL, TRADE, IDLE, PRIMAL, EVO = range(10)
HEADS = {"titles": TITLE, "permanent": TITLE, "competitive": TITLE, "inheritance": TITLE, "evolutions": EVO, "skills": SKILL, "trade skills": TRADE, "active abilities": ACTIVE, "passive abilities": PASSIVE,
         "primal abilities": PRIMAL, "spells": SPELL, "core spells": SPELL, "common spells": SPELL, "uncommon spells": SPELL,
         "unslotted spells": IDLE, "unslotted abilities": IDLE, "inactive ability": IDLE, "inactive abilities": IDLE,
         "traits": TRAIT, "forerunner traits": TRAIT, "forerunner abilities": TRAIT, "boons": TRAIT, "stats": "stats",
         "active quests": None, "techniques": None, "current psi-based abilities": None, "fey system traits": None, "draconic abilities": None}
GROUPS = [(PRIMAL, "Primal abilities"), (ACTIVE, "Active abilities"), (PASSIVE, "Passive abilities"), (SPELL, "Spells"), (IDLE, "Not in use"),
          (TRAIT, "Traits and boons"), (SKILL, "Skills"), (TRADE, "Trade skills"), (EVO, "Evolutions")]
KIND = {TITLE: "Title", ACTIVE: "Active ability", PASSIVE: "Passive ability", SPELL: "Spell", TRAIT: "Trait", SKILL: "Skill", TRADE: "Trade skill",
        IDLE: "Not in use", PRIMAL: "Primal ability", EVO: "Evolution"}
FACTS = ["Race", "Clan", "House", "Potentiality", "HP", "Stamina", "Mana", "Available Stat Points", "Total XP", "Credits"]
END = r"_{3,}|-?Urg\b|Chapter |Interlude|Epilogue"        # Urg is a companion with a sheet of its own
OTHER = r"(?:Items|Storage|New Items|Gear|Stat gains per level|Rare.tier|Legendary.Tier|Ascendant.Tier|Gifts|Other)\b.{0,40}[:-]$"


def num(s):
    return int(re.sub(r"\D", "", s))


def plain(n):
    """What stays the same when a thing is upgraded: "Life of the Party V" and "Summon Eidolon—Pocket Dimension" without the end"""
    n = re.split(r" \(|[—–]|- ", n)[0]
    return re.sub(r"[^a-z0-9]", "", re.sub(r" [IVX]+$", "", n.strip()).lower())


def latest(t):
    """'Strength: 17,500 (+174%) >> 17770' and 'Blip (Legendary 5%) >> 7%' with only the new value"""
    m = re.match(r"(.*\([A-Za-z-]+ )\d+%\) ?>> ?(\d+%)$", t)
    if m:
        return f"{m[1]}{m[2]})"
    m = re.match(r"(.*?: ?)\+?[\d,.]+%?.*>> ?([\d,.]+%?)$", t)
    return m[1] + m[2] if m else re.sub(r"\b[IVX]+ >> (?=[IVX]+$)", "", t)


def items(t, sec):
    """One line of a list -> [(name, number, mark, text)], or None when the line isn't part of the list"""
    t = re.sub(r"^(?:\d+[.)]|-) ?", "", t.strip())
    if not re.search(r"\w", t):
        return []
    if sec in (SKILL, TRADE):
        if t.startswith("Feat"):
            return []
        l = re.findall(r"([A-Z][A-Za-z ’&—–-]+?):? ?(\d+)(?:/\d+)?(?=[A-Z]|$)", t)
        return [(n.strip(), int(v), "", "") for n, v in l] or ([] if len(t) < 45 and t[-1] not in ".!?" else None)
    if sec == EVO:
        m = re.match(r"(.{3,70}?)[:.] ?(\d+%|Complete)[- ]*(.*)$", t)
        return [(m[1], None, m[2], m[3].strip("()"))] if m else [] if len(t) < 60 else None
    if sec == TITLE:
        m = re.match(r"(.{4,75}?)(?:: ?|[-–—] ?(?=\+|[a-z])| ?(?=\([a-zA-Z]+\))| (?=\+\d))(.*)$", t)
        n, text = (m[1], m[2]) if m else (t, "")
        return [(re.sub(r" ?[-—–] ?(?=[A-Z])", ": ", n.strip()), None, "", text.strip(" -:"))] if len(n) < 76 and n[-1] not in ".!?" else None
    if re.match(r"(?:Passive Ability|Active Ability|Spell|Boon|Title|Gear|Stats?): ?", t) or t.count(",") > 2 and len(t) < 130:
        return []       # what a trait consists of
    t = re.sub(r"^Inheritance(?: \d)?: ", "", t)
    m = re.match(r"([^(]{3,75}?) ?" + MARK + r"[-–—: ]*(.*)$", t, re.I)
    if m:
        return [(m[1], None, m[2][:1].upper() + m[2][1:].lower() + (f" {m[3]}%" if m[3] else ""), "" if m[4].startswith(("Potential", "Ready", "(")) else m[4])]
    m = re.match(r"([A-Z][^:.]{3,34}?)(?:: ?|- )(.{20,})$", t)
    return [(m[1], None, "", m[2])] if m else [(t.rstrip(":"), None, "", "")] if len(t) < 45 and t[-1] not in ".!?”" else None


def screen(T, i, extra):
    d = {"rows": [], "stats": {}, "facts": {}, "lists": {}}
    sec, last, top = "facts", i, True
    for j in range(i + 1, min(i + 340, len(T))):
        t = latest(T[j].strip())
        if not t or re.match(END, t) or re.search(r"“|\bI(?:’\w+)? [a-z]", t):
            break
        h = t.strip("-: ").lower()
        if h in HEADS:
            if HEADS[h] == "stats" and d["stats"]:
                break       # a companion's
            sec = HEADS[h]
            if type(sec) is int:
                d["lists"].setdefault(str(sec), [])
                last, top = j, top and sec == TRADE
            continue
        if re.match(OTHER, t):
            sec, top = None, False
            continue
        m = re.match(r"(" + STATS + r"): (\d[\d,]*)", t)
        if m and not (sec == "stats" and m[1] in d["stats"]) and sec in ("stats", "facts"):
            d["stats"][m[1]], last = num(m[2]), j
            continue
        if type(sec) is int:
            l = items(t, sec)
            if l is None:
                break
            d["lists"][str(sec)] += l
            last = j
            continue
        if not top:
            continue
        m = re.match(r"(Class|Occupation|" + "|".join(extra.values()) + r"): (.+)$", t, re.I)
        if m:
            lv = re.search(r"[,:]? Level:? (?:\d+ >> )?(\d+).*$", m[2])
            n = m[2][:lv.start()] if lv else m[2]
            g = re.search(r" \(([A-Za-z]+)[^)]*\)$", n)
            d["rows"].append([m[1].capitalize() if m[1].lower() in ("class", "occupation") else next(v for v in extra.values() if v.lower() == m[1].lower()),
                              n[:g.start()] if g else n, g[1].capitalize() if g and g[1].lower() in RARE else "", int(lv[1]) if lv else None])
            last = j
            continue
        m = re.match(r"Level: (?:\d+ >> )?(\d+)", t)
        if m and d["rows"] and d["rows"][-1][3] is None:
            d["rows"][-1][3], last = int(m[1]), j
            continue
        m = re.match(r"([A-Za-z ]+): (.+)$", t)
        if m and m[1] in FACTS and m[1] not in d["facts"]:
            d["facts"][m[1]], last = m[2].rstrip("."), j
    return last, d


def parse(paras, cfg):
    T, ev, skip = [p[3] for p in paras], [], -1

    def add(i, kind, **d):
        ev.append((paras[i][0], paras[i][1], paras[i][2], kind, d))

    for i, t in enumerate(T):
        if i <= skip or "“" in t:
            continue
        if re.match(r"Name: " + cfg["name"], t):
            skip, d = screen(T, i, cfg["extra"])
            if d["stats"] or d["rows"]:
                add(skip, "screen", **d)
            continue
        m = re.match(r"(?:Occupation: )?([A-Z][A-Za-z ]+?)[,:]? Level:? (\d+) >> (\d+)", t)
        if m:
            add(i, "up", name=m[1], a=int(m[2]), b=int(m[3]))
            continue
        m = re.match(r"Level:? (\d+) >> (\d+)$", t)
        if m:
            add(i, "up", name="", a=int(m[1]), b=int(m[2]))
            continue
        m = re.search(r"\b[Yy]ou (?:have |are |receive ).*?(?:have reached|XP to reach|XP sufficient to reach|experience to reach|are now) level (\d+)( in your occupation| as an? ([A-Z][a-z]+(?: [a-z]+)? [A-Z][a-z]+))?", "You have " + t)
        if m and re.match(r"You |XP |Total XP|Congratulations", t) and not re.search(r"\bI\b|\bmy\b|\bmust\b|Trait has", t):
            add(i, "up", name=m[3] or ("*" if m[2] else ""), a=None, b=int(m[1]))
            continue
        m = re.match(r"([A-Z][^:(>]{2,50}?)(?: \(([A-Za-z-]+)\))?: (?:\(?([A-Za-z]+) )?(\d+)(%?) >> (?:([A-Za-z]+) )?(\d+)%?\)?\.?$", t)
        if m:
            add(i, "step", name=m[1], rare=m[6] or m[2] or m[3], a=int(m[4]), b=int(m[7]), pct=bool(m[5]))
            continue
        m = re.match(r"(?:New [Aa]bility [Gg]ained ?[-:–—] ?)?([A-Z][^.:(]{2,60}?) ?" + MARK + r" ?[-–—:]+ ?(.{25,})$", t, re.I) or re.match(r"([A-Z][^.:(]{3,50})()(): ([A-Z].{40,})$", t)
        if m and not re.search(r"\b(?:I|my)\b", t):
            add(i, "text", name=m[1], text=m[4])
    return ev


def fold(events, cfg):
    """events: [(where, kind, data)] already cut at the listener's position."""
    rows, have, stats, facts, texts, gone = {}, {}, {}, {}, {}, []
    order = ["Class", "Occupation", *cfg["extra"].values()]
    space = {SKILL: "skill", TRADE: "trade", TITLE: "title", EVO: "evolution"}      # an ability keeps its history when it moves between the lists
    names = {plain(n): plain(g[0]) for g in cfg["same"] for n in g}
    ident = lambda n, slot: (space.get(slot, "ability"), names.get(plain(n), plain(n)) if slot != TITLE or ":" not in n else plain(n.replace(":", " ")))

    def level(w, c, n):
        if n is not None and n != c["lvl"]:
            c["history"].append([w, n])
            c["lvl"], c["at"] = n, w

    def row(w, kind, name, grade):
        c = rows.get(kind)
        same = lambda x: re.sub(r"[^a-z]", "", x.lower())
        if not c:
            c = rows[kind] = {"slot": order.index(kind) + 1, "form": "", "name": name, "lvl": None, "history": [], "was": [], "gained": w, "at": w, "label": "", "evolved": []}
        elif same(c["name"]) != same(name):
            if c["name"] != "No class yet":
                c["was"].append(c["name"])
                c["evolved"].append([w, c["name"], name])
        c["name"], c["label"] = name, kind + (f", {grade}" if grade else "")
        return c

    def value(w, s, now):
        if now and (not s["history"] or s["history"][-1][1] != now):
            s["history"].append([w, now])
            s["at"] = w

    for w, kind, d in events:
        if kind == "screen":
            for k, name, grade, n in d["rows"]:
                if name != "N/A":
                    level(w, row(w, k, "No class yet" if name == "None" else name, grade), n)
            facts = d["facts"] if d["stats"] else {**facts, **d["facts"]}
            for k, n in d["stats"].items():
                v = stats.setdefault(k, {"value": 0, "history": []})
                if v["value"] != n or not v["history"]:
                    v["history"].append([w, n])
                v["value"], v["at"] = n, w
            now = {}
            for sl, l in d["lists"].items():
                for name, n, mark, text in l:
                    slot = int(sl)
                    k = ident(name, slot)
                    if k in now:
                        continue
                    old = have.get(k) or next((x for x in gone if ident(x["name"], x["slot"]) == k), None)      # back after a screen that left it out
                    s = now[k] = old or {"name": name, "history": [], "was": [], "gained": w, "shown": True, "at": w}
                    if old and plain(old["name"]) != plain(name) or old and slot == TITLE and re.sub(r"\W", "", old["name"].lower()) != re.sub(r"\W", "", name.lower()):
                        s["was"].append(old["name"])
                    s.update(name=name, slot=slot, type=KIND[slot], levels=n is not None, rarity=str(n) if n is not None else mark)
                    value(w, s, n if n is not None else mark)
                    if text:
                        texts.setdefault(k[1], []).append({"at": w, "text": text[:1].upper() + text[1:]})
            listed = {int(x) for x in d["lists"]} | ({IDLE} if str(ACTIVE) in d["lists"] else set())
            for k, s in have.items():
                if k not in now:
                    if s["slot"] in listed:
                        gone.append(s)
                    else:
                        now[k] = s
            gone = [x for x in gone if not any(x is y for y in now.values())]
            have = now
        elif kind == "up":
            k = "Class" if not d["name"] else "Occupation" if d["name"] == "*" else cfg["extra"].get(d["name"]) or ("Occupation" if "Occupation" in rows and d["name"] == rows["Occupation"]["name"] else None)
            if k in cfg["extra"].values() and k not in rows:
                row(w, k, d["name"], "")
            c = rows.get(k)
            if c and (c["lvl"] is None or c["lvl"] < d["b"] <= c["lvl"] + (30 if k == "Class" else 80)) and (d["a"] is None or k != "Class" or abs(d["a"] - (c["lvl"] or 0)) <= 1):
                level(w, c, d["b"])
        elif kind == "step":
            s = next((have[k] for k in ((x, names.get(plain(d["name"]), plain(d["name"]))) for x in ("ability", "skill", "trade", "evolution")) if k in have and have[k]["levels"] != d["pct"]), None)
            if s and s["levels"] and s["history"][-1][1] <= d["a"] <= s["history"][-1][1] + 40 and d["b"] > d["a"]:
                value(w, s, d["b"])
                s["rarity"] = str(d["b"])
            elif s and not s["levels"] and (d["rare"] or s["rarity"]).split(" ")[0].lower() == s["rarity"].split(" ")[0].lower() and d["b"] > d["a"] >= int((re.findall(r"\d+", s["rarity"]) or [0])[0]):
                s["rarity"] = f"{s['rarity'].split(' ')[0]} {d['b']}%".strip()
                value(w, s, s["rarity"])
        elif kind == "text":
            texts.setdefault(names.get(plain(d["name"]), plain(d["name"])), []).append({"at": w, "text": d["text"]})

    for k, s in [*have.items(), *((ident(s["name"], s["slot"]), s) for s in gone)]:
        s["desc"] = []
        for x in sorted(texts.get(k[1], []), key=lambda x: x["at"]) if k[0] not in ("skill", "trade") else []:
            if not s["desc"] or s["desc"][-1]["text"] != x["text"]:
                s["desc"].append({**x, "category": None})
        s["lvl"] = [1, s["history"][-1][1] if s["levels"] and s["history"] else 0]
    for c in rows.values():
        c["lvl"], c["skills"], c["text"] = c["lvl"] or 0, [], ""

    def rank(s):        # numbers and rarities from high to low; titles, traits and evolutions stay in the order of the book
        if s["levels"]:
            return (0, -s["lvl"][1])
        m = re.match(r"(?:\w+-)?(\w+)(?: (\d+)%)?$", s["rarity"].lower()) if s["slot"] in (ACTIVE, PASSIVE, SPELL, IDLE, PRIMAL) else None
        return (1, -(RARE.index(m[1]) * 1000 + int(m[2] or 0)) if m and m[1] in RARE else 1)
    skills = sorted(have.values(), key=lambda s: (s["slot"], rank(s)))
    return {"name": cfg["name"], "style": "screen", "classes": sorted(rows.values(), key=lambda c: c["slot"]), "skills": skills, "gone": gone,
            "stats": {k: stats[k] for k in cfg["stats"] if k in stats}, "form": "", "facts": {k: facts[k] for k in FACTS if k in facts},
            "groups": [[k, n] for k, n in GROUPS if any(s["slot"] == k for s in skills)], "history": cfg["history"], "points_since": 0, "kills": [], "options": []}
