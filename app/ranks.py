"""Character sheet for books whose system prints a status screen with a race, a class and a
profession, and gives skills a rarity instead of a level: "Class Skills: [Name (Rare)], ...".
Same two steps as sheet.py: parse() finds timed events, fold() uses only those heard so far."""
import re

STATS = ["Strength", "Agility", "Endurance", "Vitality", "Toughness", "Wisdom", "Intelligence", "Perception", "Willpower"]
POOLS = {"Health Points (HP)": "Health", "Mana Points (MP)": "Mana", "Stamina": "Stamina"}
SLOT = {"Class": 1, "Profession": 2, "Race": 3}
RARITY = ["Inferior", "Common", "Uncommon", "Rare", "Epic", "Ancient", "Legendary", "Mythical", "Divine", "Unique"]
LISTS = {"Class Skills": 1, "Profession Skills": 2, "Race Skills": 3, "Titles": 0, "Blessing": 0, "Bloodline": 0}
EVOLVES = {10, 25, 100, 200, 300, 400, 500}     # a class can only get a new name at one of these
ARROW = r"(?:-->|—>|–>|->)"


def key(n):
    return re.sub(r"[^a-z0-9]", "", n.lower())


def num(s):
    return int(s.replace(",", ""))


def tag(s):
    """'Big Game Hunter (Rare --> Epic)' -> name, rarity now"""
    s = s.strip(" []*")
    m = re.match(r"(.+?) ?\((?:[A-Za-z?]+ ?" + ARROW + r" ?)?([A-Za-z]+)\)?$", s)
    if m and m[2].title() in RARITY:
        return m[1].strip(), m[2].title()
    m = re.match(r"(.+?) \((?:Blessing|Bloodline Ability) ?[-–—] ?(\w+)\)?$", s)
    return (m[1], m[2].title()) if m else (s, None)


def tags(t):
    return [tag(x) for x in re.findall(r"\[([^\[\]]+)\]", t)]


def parse(paras, first, name):
    """paras: [(idx, chap, rel, text)] of one book -> [(idx, chap, rel, kind, data)]"""
    T = [p[3] for p in paras]
    near, run = [0], 0
    for t in T:
        run += first in t
        near.append(run)
    ev, block, own, offer, offer_at = [], -99, False, None, -999

    def about(i, r=25):
        """How often the main character is named around here: other people get the same messages."""
        return near[min(len(T), i + r)] - near[max(0, i - r)]

    def add(i, kind, **d):
        ev.append((paras[i][0], paras[i][1], paras[i][2], kind, d))

    def gained(i, n, r, how):
        if how == "race" or about(i) >= (3 if i - offer_at < 120 else 8):
            add(i, "gain", name=n, rarity=r, slot=0 if how == "title" else 3 if how == "race" else offer if i - offer_at < 120 else None)

    for i, t in enumerate(T):
        if t.strip() == "Status":
            block, own = i, about(i, 12) > 0 and not T[min(i + 1, len(T) - 1)].startswith("Name:")
            continue
        m = re.match(r"Name: (.+)", t)
        if m:
            block, own = i, m[1].strip() == name
            continue
        if i - block < 32 and own:
            m = re.match(r"(Race|Class|Profession): \[(.+?) ?[–-] ?(?:lvl )?([\d,]+)(?: ?" + ARROW + r" ?([\d,]+))?\]", t)
            if m:
                add(i, "class", slot=SLOT[m[1]], name=re.sub(r"(\w)\(", r"\1 (", m[2]), lvl=num(m[4] or m[3]), src="status", at=block)
                continue
            m = re.match(r"(" + "|".join(map(re.escape, [*POOLS, *STATS])) + r"): ?(.+)$", t)
            if m:
                last = re.findall(r"[\d,]*\d", re.split(ARROW, m[2])[-1])
                if last:
                    add(i, "stat", name=POOLS.get(m[1], m[1]), value=num(last[-1]), at=block)
                continue
            m = re.match(r"(" + "|".join(LISTS) + r"): (\[.*)$", t)
            if m:
                add(i, "list", which=m[1], slot=LISTS[m[1]], skills=tags(m[2]), at=block)
                continue
        m = re.search(r"DING ?! ?[’'‘]? ?\*?:? ?(Race|Class|Profession): \[(.+?)\] has reached level ([\d,]+)", t, re.I)
        if m:
            free = re.search(r"\+(\d+) Free Point", t)
            add(i, "class", slot=SLOT[m[1].title()], name=m[2], lvl=num(m[3]), src="ding", near=about(i), free=int(free[1]) if free else 0)
            continue
        m = re.match(r"\*?You have slain \[(.+?)(?: ?[-–] ?| )lvl ([\d,?]+)", t)
        if m:
            if about(i) >= 5:
                add(i, "kill", name=m[1], lvl=m[2], group=False, n=1)
            continue
        m = re.match(r"\*.+ (class|profession) skills? available\*", t)
        if m:
            offer, offer_at = SLOT[m[1].title()], i
            continue
        # A --> B on one line, or A, an arrow, and B each on their own
        if re.search(r"\] ?" + ARROW + r" ?\[", t) and len(t) < 260:
            a, b = re.split(ARROW, t, maxsplit=1)
            if tags(a) and tags(b):
                add(i, "change", a=[n for n, _ in tags(a)], b=tags(b)[0][0], rarity=tags(b)[0][1], sure="Skill" in a)
                continue
        if re.fullmatch(ARROW, t.strip()) and 0 < i < len(T) - 1 and "[" in T[i - 1] and T[i + 1].startswith("["):
            a, b = tags(T[i - 1])[:1], tags(T[i + 1])[:1]
            if a and b:
                add(i + 1, "change", a=[a[0][0]], b=b[0][0], rarity=b[0][1], sure="Skill" in T[i - 1][:20])
            continue
        m = re.match(r"\*?(?:New |Race )?(?:(?:Skill|Title) (?:gained|earned|acquired)|Gained skill)\*?:? ?(.*)$", t, re.I)
        if m:
            got = tags(m[1])[:1] or (tags(T[i + 1])[:1] if not m[1] and i + 1 < len(T) and T[i + 1].startswith("[") else [])
            low = t[:22].lower()
            if got:
                gained(i, *got[0], "title" if "title" in low else "race" if "race" in low else "skill")
        # a description: [Name (Rarity)] – text
        m = re.match(r"(?:\*?[\w ]{4,22}\*?:? )?\[([^\[\]]+)\] ?[–-]? (.{25,})$", t)
        if m and not re.search(r"^\W*(DING|You have)", t):
            n, r = tag(m[1])
            if r and re.search(ARROW, m[1]):
                add(i, "change", a=[n], b=n, rarity=r, sure=False)
            add(i, "desc", name=n, rarity=r, text=m[2].strip(" *"), slot=offer if i - offer_at < 60 else None)
    return ev


def fold(events, name):
    """events: [(where, kind, data)] already cut at the listener's position."""
    classes, skills, stats, kills, texts, offered, gone, since = {}, {}, {}, [], {}, {}, [], 0
    skip, mine = None, None     # a status screen to leave out; when a level that is surely the main character's was reached

    def put(w, n, rarity, slot, shown=False):
        k = key(n)
        s = skills.get(k)
        if not s:
            s = skills[k] = {"name": n, "rarity": rarity, "slot": slot, "type": None, "history": [], "desc": [], "was": [], "gained": w, "shown": shown}
        s["name"] = n
        if slot is not None:
            s["slot"] = slot
        if rarity and (rarity != s["rarity"] or not s["history"]):
            s["rarity"], s["at"] = rarity, w
            s["history"].append([w, rarity])
        return s

    for w, kind, d in events:
        if d.get("at") is not None:
            if kind == "class" and d["slot"] == 3 and 3 in classes and d["lvl"] < classes[3]["lvl"] - 5:
                skip = (w[0], d["at"])      # levels taken away for a trial or the like: not who they are
            if skip == (w[0], d["at"]):
                continue
        if kind == "class":
            c = classes.get(d["slot"])
            if d["src"] == "ding":
                if c:
                    same, step = c["name"] == d["name"], d["lvl"] - c["lvl"]
                    human = d["slot"] == 3
                    if human:       # other people are of the same race: only the very next levels count, or one right after a level in the class
                        ok = (0 < step <= 3 and d["near"] >= 3 or 0 < step and mine and mine[:2] == w[:2] and w[2] - mine[2] < 120) and c["name"].split(" (")[0] == d["name"].split(" (")[0]
                    else:
                        ok = 0 < step if same else step in (0, 1) and d["lvl"] in EVOLVES
                    if not ok:
                        continue
                elif d["near"] < 5 or d["lvl"] > 3:
                    continue
                since += d["free"]
                if d["slot"] != 3:
                    mine = w
            if not c:
                c = classes[d["slot"]] = {"slot": d["slot"], "label": {1: "Class", 2: "Profession", 3: "Race"}[d["slot"]], "name": d["name"], "lvl": 0, "history": [], "was": [], "gained": w}
            if key(c["name"]) != key(d["name"]):
                c["was"].append(c["name"])
                c.setdefault("evolved", []).append([w, c["name"], d["name"]])
            c["name"] = d["name"]
            if d["lvl"] != c["lvl"]:
                c["history"].append([w, d["lvl"]])
            c["lvl"], c["at"] = d["lvl"], w
        elif kind == "stat":
            v = stats.setdefault(d["name"], {"value": 0, "history": []})
            if d["value"] < v["value"] * .6:        # a list of how the free points were spent, not the stat itself
                continue
            if v["value"] != d["value"]:
                v["history"].append([w, d["value"]])
            v["value"], v["at"] = d["value"], w
            if d["name"] in STATS:
                since = 0
        elif kind == "list":
            now = {key(n) for n, _ in d["skills"]}
            typ = {"Titles": "Title", "Blessing": "Blessing", "Bloodline": "Bloodline"}.get(d["which"])
            for n, r in d["skills"]:
                s = put(w, n, r, d["slot"], True)
                s["type"], s["guess"] = typ, 0
            # what the screen no longer lists is gone
            for k, s in list(skills.items()):
                if s.get("guess"):          # not in any of the three lists
                    s["guess"] += d["slot"] > 0
                    if s["guess"] > 3:
                        gone.append(skills.pop(k))
                elif s["slot"] == d["slot"] and k not in now and (d["slot"] or s["type"] == typ):
                    gone.append(skills.pop(k))
        elif kind == "gain":
            new = key(d["name"]) not in skills
            s = put(w, d["name"], d["rarity"], d["slot"] if d["slot"] is not None else offered.get(key(d["name"]), 1) if new else None)
            if d["slot"] == 0:
                s["type"] = "Title"
            elif d["slot"] != 3 and new:
                s["guess"] = 1
        elif kind == "change":
            old = [key(a) for a in d["a"]]
            have = next((k for k in [key(d["b"]) if key(d["b"]) in old else "", *old] if k in skills), None)
            if have is None:
                if d["sure"] and any(k in offered for k in old):
                    put(w, d["b"], d["rarity"], next(offered[k] for k in old if k in offered))["was"] = d["a"][:1]
                continue
            s = skills.pop(have)
            for k in old:
                if k in skills:
                    gone.append(skills.pop(k))
            if key(s["name"]) != key(d["b"]):
                s["was"].append(s["name"])
            skills[key(d["b"])] = s
            put(w, d["b"], d["rarity"], None)
        elif kind == "desc":
            k = key(d["name"])
            if d["slot"] and k not in skills:
                offered[k] = d["slot"]
            l = texts.setdefault(k, [])
            if not l or l[-1]["text"] != d["text"]:
                l.append({"at": w, "name": d["name"], "text": d["text"], "category": None, "rarity": d["rarity"]})
        elif kind == "kill":
            kills.append({"at": w, **d})
    for s in [*skills.values(), *gone]:
        s["desc"] = sorted((x for n in [*s["was"], s["name"]] for x in texts.get(key(n), [])), key=lambda x: x["at"])
        s.pop("guess", None)
        s["lvl"] = [1, RARITY.index(s["rarity"]) + 1 if s["rarity"] in RARITY else 0]
        s["type"] = s["type"] or {1: "Class skill", 2: "Profession skill", 3: "Race skill"}.get(s["slot"], "Skill")
    for c in classes.values():
        c["text"], c["skills"] = "", [s["name"] for s in skills.values() if s["slot"] == c["slot"]]
    return {"name": name, "style": "ranks", "classes": [classes[k] for k in sorted(classes)],
            "skills": sorted(skills.values(), key=lambda s: (s["slot"] or 99, -s["lvl"][1], s["name"])),
            "gone": gone, "stats": stats, "points_since": since, "kills": kills, "options": []}
