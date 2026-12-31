"""Character sheet: reads the book's own stat blocks and 'ding' messages into
timed events, then folds only the events heard so far into a sheet."""
import re
import longscreens, messages, ranks, screens, series as rules

LVL = r"(?:(\d)(?:st|nd|rd|th)[ -]?(?:tier )?)?(?:lvl|level)\.? ?(\d[\d,]*)"
NAME = r"([A-Z][^\n–:“”‘]*?)"
WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten".split())}
STATS = ["Vitality", "Endurance", "Strength", "Dexterity", "Intelligence", "Wisdom"]
POOLS = ["Health", "Stamina", "Mana"]
STAGE = re.compile(r"(\d)(?:st|nd|rd|th) stage:")
# what a higher tier of a resistance does is often only told in the story, right after it went up
TOLD = re.compile(r"\b((?:[A-Z]\w+ )+(?:Resistance|Tolerance))\b")
EFFECT = re.compile(r"\b(?:now|lets?|allow(?:s|ed)?|upgrade)\b")
GUESS = re.compile(r"\b(?:if|could|would|might|maybe|perhaps|wonder(?:ed)?)\b|\?", re.I)
HERO = rules.Names({k: (v["hero"], v["first"]) for k, v in rules.ALL.items()})     # one file per series: app/series
SHE = rules.Names({k: tuple(v.get("pronouns", ("they", "them"))) for k, v in rules.ALL.items()})


def clean(n):
    n = re.sub(r"\s*\[Enhanced\]?", "", n)
    return re.sub(r"\s+", " ", n.strip(" .,-–[]")).strip()


def key(n):
    return re.sub(r"[^a-z0-9]", "", clean(n).lower().replace("the ", "", 1) if clean(n).lower().startswith("the ") else clean(n).lower())


def level(tier, n):
    return [int(tier or 1), int(n.replace(",", ""))]


def parse(paras, series, pos=None):
    """paras: [(idx, chap, rel, text)] of one book -> [(idx, chap, rel, kind, data)]"""
    cfg = rules.ALL[series]
    if cfg["reader"] == "messages":
        return messages.parse(paras, cfg, pos)
    if cfg["reader"] in ("screens", "long-screens"):
        return (screens if cfg["reader"] == "screens" else longscreens).parse(paras, cfg)
    if cfg["reader"] == "rarities":
        return ranks.parse(paras, cfg["first"], cfg["hero"])
    first = HERO[series][1]
    T = [p[3] for p in paras]
    near = [first in t for t in T]
    ev, ctx, own, in_sheet = [], None, True, -99
    took = set()   # stage lines that already belong to a skill

    def add(i, kind, **d):
        ev.append((paras[i][0], paras[i][1], paras[i][2], kind, d))

    def hero_near(i, r=14):
        return any(near[max(0, i - r): i + r])

    for i, t in enumerate(T):
        m = re.match(r"Name: (.+)", t)
        if m:
            own, ctx, in_sheet = clean(m[1]) == HERO[series][0], None, i
            continue
        if i - in_sheet > 90:
            own, ctx = True, None
        m = re.match(r"Class (\d): (.+)$", t)
        if m and (own or hero_near(i)):
            in_sheet = i
            x = re.match(NAME + r" ?–? " + LVL, m[2])
            ctx = ("class", int(m[1]))
            if x:
                add(i, "class", slot=int(m[1]), name=clean(x[1]), lvl=level(x[2], x[3])[1])
            continue
        if re.match(r"General Skills", t):
            ctx = ("general", 0)
            continue
        if re.match(r"Status:?$", t):
            ctx = ("status", 0)
            continue
        m = re.match(r"- (?:(Active|Passive|Core)[^:–]*?(?::| –) )?" + NAME + r" ?–? " + LVL, t)
        if m and ctx and own:
            in_sheet = i
            add(i, "skill", name=clean(m[2]), type=m[1], lvl=level(m[3], m[4]), slot=ctx[1] if ctx[0] == "class" else 0, src="sheet")
            continue
        m = re.match(r"(" + "|".join(STATS + POOLS) + r"): ?([\d,]+)(?:/([\d,]+))?", t)
        if m and own and (ctx or hero_near(i)):
            add(i, "stat", name=m[1], value=int((m[3] or m[2]).replace(",", "")))
            continue
        m = re.match(r"\[(.+?)\] becomes \[(.+?)\]", t)
        if m:
            add(i, "rename", a=clean(m[1]), b=clean(m[2]))
            continue
        m = re.match(r"(?:‘ding’ )?Class [Cc]hange: (.+?) becomes (.+)$", t)
        if m:
            add(i, "evolve", a=clean(m[1]), b=clean(m[2]))
            continue
        m = re.match(r"(?:‘ding’ )?(?:Requirements met for [Cc]lass (?:evolution|acquisition)|You have met the requirements for a class change): (?:(.+?) becomes )?([^–.]+)[–.] ?(.*)$", t)
        if m:
            desc = [x for x in [m[3]] if x and not x.startswith("No current") and not x.startswith("Be aware")]
            for u in T[i + 1:i + 5]:
                if "ding’" in u or u[:1] in "“‘[" or len(u) < 25:
                    break
                desc.append(u)
                if len(desc) >= 3:
                    break
            if hero_near(i, 40):
                add(i + len(desc) if i + len(desc) < len(T) else i, "option", a=clean(m[1] or ""), b=clean(m[2]), text="\n".join(desc))
            continue

        if STAGE.match(t) and i not in took and t[0] != "1":   # only the new stage, a line or two after the level-up
            for u in reversed(T[max(0, i - 3):i]):
                m = re.match(r"‘ding’ " + NAME + r" (?:has )?reache[sd] " + LVL, u)
                if m and m[2] == t[0]:
                    add(i, "desc", name=clean(m[1]), lvl=level(m[2], m[3]), type=None, text=t, category=None)
                    break
        if t[:1] not in "“‘[-" and TOLD.search(t):
            for u in re.split(r"(?<=[.!?…]) +", t):
                m = TOLD.search(u)
                if m and EFFECT.search(u) and not GUESS.search(u):
                    add(i, "told", name=clean(m[1]), text=u.strip())
        if "ding’" not in t:   # levels told in prose; fold() ignores names that aren't known skills
            for m in re.finditer(r"((?:[A-Z][\w’]+ (?:(?:of|and|the) )*)*[A-Z][\w’]+)(?: (?:had|has|skill|was|now|finally|risen|rose|reached|gone|up|increased|leveled|climbed|improved))* to (?:the )?" + LVL, t):
                if not re.search(r"\b(if|until|before|want|need|could|would|get|bring)\b", t[max(0, m.start() - 40):m.start()]):
                    add(i, "level", name=clean(m[1]), lvl=level(m[2], m[3]), points=0, cls=False, near=hero_near(i))

        for seg in re.split(r"‘ding’", t)[1:] if "‘ding’" in t else [t] if re.match(r"You have (learned|unlocked) the", t) else []:
            seg = seg.strip()
            m = re.search(r"You have (?:learned|unlocked) the (?:(general|active|passive) )?skill:? " + NAME + r"(?: ?– ?" + LVL + r"|[.:]|$)", seg, re.I)
            if m and hero_near(i):
                name, lv = clean(m[2]), level(m[3], m[4]) if m[4] else [1, 1]
                kind = (m[1] or "").title()
                add(i, "skill", name=name, type=None if kind in ("", "General") else kind, lvl=lv, slot=0 if kind == "General" else None, src="learned")
                rest = seg[m.end():].strip(" .:")
                describe(T, i, name, lv, rest, add)
                continue
            m = re.match(NAME + r" (?:has )?reache[sd] (?:" + LVL + r"|(\d+)\b)", seg)
            if m:
                lv = level(m[2], m[3] or m[4])
                pts = re.search(r"(\d+|\w+) stat points? awarded", seg, re.I)
                n = 0
                if pts:
                    n = int(pts[1]) if pts[1].isdigit() else WORDS.get(pts[1].lower(), 0)
                add(i, "level", name=clean(m[1]), lvl=lv, points=n, cls=bool(pts), near=hero_near(i))
                continue
            m = re.match(r"(You have|Your group has) (?:defeated|killed) (?:the )?\[(.+?)\](?: ?x ?(\d+))?", seg)
            if m and hero_near(i):
                x = re.match(r"(.+?) ?–? ?(?:lvl|level) ([\d,?]+)", m[2])
                add(i, "kill", name=clean(x[1]) if x else clean(m[2]), lvl=x[2] if x else None, group=m[1] != "You have", n=int(m[3] or 1))
        m = re.match(r"(?:(Active|Passive|Core)[^:–]*?(?::| –) )?" + NAME + r" ?– ?" + LVL + r"(?:$|:(.*)$)", t)
        if m and "ding’" not in t:
            took |= {j for j in range(i + 1, min(i + 10, len(T))) if STAGE.match(T[j])}
            describe(T, i, clean(m[2]), level(m[3], m[4]), (m[5] or "").strip(), add, m[1])
    return ev


def describe(T, i, name, lv, rest, add, typ=None):
    """Description = lines after the header up to and including 'Category'."""
    out = [rest] if len(rest) > 15 else []
    for j in range(i + 1, min(i + 10, len(T))):
        u = T[j]
        if re.match(r"Category", u):
            return add(j, "desc", name=name, lvl=lv, type=typ, text="\n".join(out), category=re.sub(r"^Category[ :–-]*", "", u))
        if "ding’" in u or u.startswith("“") or re.match(r"(Active|Passive|Class|Status|- )", u):
            break
        if re.match(re.escape(name) + r" ?– ", u):
            continue
        out.append(u)
    n = i + 1
    while n < len(T) and STAGE.match(T[n]):
        n += 1
    if n > i + 1:   # general skills: one line per stage and no category under them
        add(n - 1, "desc", name=name, lvl=lv, type=typ, text="\n".join(T[i + 1:n]), category=None)
    elif rest and len(rest) > 15:
        add(i, "desc", name=name, lvl=lv, type=typ, text=rest, category=None)
    elif i + 1 < len(T) and re.match(r"[A-Z2-9]", T[i + 1]) and len(T[i + 1]) > 40 and re.search(r"\b[Yy]our?\b", T[i + 1]):
        add(i + 1, "desc", name=name, lvl=lv, type=typ, text=T[i + 1], category=None)


def stages(s):
    return {int(m[1]) for x in s["desc"][-1:] for m in re.finditer(r"^" + STAGE.pattern, x["text"], re.M)}


def whole(s, text):
    """A text that is only about a later stage is put under the ones before it."""
    m = STAGE.match(text)
    if not m or m[1] == "1" or not s["desc"]:
        return text
    old = [x for x in s["desc"][-1]["text"].split("\n") if not (STAGE.match(x) and STAGE.match(x)[1] >= m[1])]
    if old and not STAGE.match(old[0]):
        old[0] = "1st stage: " + old[0]
    return "\n".join(old + [text])


def fold(events, series):
    """events: [(where, kind, data)] already cut at the listener's position."""
    cfg = rules.ALL[series]
    if cfg["reader"] != "levels":
        return ranks.fold(events, cfg["hero"]) if cfg["reader"] == "rarities" else {"messages": messages, "screens": screens, "long-screens": longscreens}[cfg["reader"]].fold(events, cfg)
    classes, skills, stats, options, kills = {}, {}, {}, {}, []
    since = 0

    def cls_by(k):
        return next((c for c in classes.values() if key(c["name"]) == k), None)

    block = None  # [slot, names seen] while reading a stat block

    def close():
        if block and len(block[1]) >= 4:
            for k in [k for k, s in skills.items() if s.get("slot") == block[0] and k not in block[1]]:
                gone.append(skills.pop(k))

    gone = []
    for w, kind, d in events:
        if block and (kind in ("class", "stat") or (kind == "skill" and d["src"] == "sheet" and d["slot"] != block[0])):
            close()
            block = None
        if kind == "class":
            block = [d["slot"], set()]
        elif kind == "skill" and block and d["src"] == "sheet":
            block[1].add(key(d["name"]))
        if kind == "class":
            c = classes.get(d["slot"])
            if not c or key(c["name"]) != key(d["name"]):
                old = c
                c = classes[d["slot"]] = {"slot": d["slot"], "name": d["name"], "lvl": 0, "history": [], "was": (old["was"] + [old["name"]]) if old else [], "gained": w}
            c["name"] = d["name"]
            if d["lvl"] != c["lvl"]:
                c["history"].append([w, d["lvl"]])
            c["lvl"], c["at"] = d["lvl"], w
        elif kind == "evolve":
            c = cls_by(key(d["a"]))
            if c:
                c["was"].append(c["name"])
                c["name"], c["at"] = d["b"], w
                c.setdefault("evolved", []).append([w, d["a"], d["b"]])
        elif kind == "option":
            options[key(d["b"])] = {"name": d["b"], "text": d["text"], "from": d["a"], "at": w}
        elif kind == "level":
            c = cls_by(key(d["name"]))
            if c:
                if d["lvl"][1] > c["lvl"]:
                    c["lvl"], c["at"] = d["lvl"][1], w
                    c["history"].append([w, c["lvl"]])
                    since += d["points"]
                continue
            s = skills.get(key(d["name"]))
            if s and d["near"] and d["lvl"] > s["lvl"]:
                s["lvl"], s["at"] = d["lvl"], w
                s["history"].append([w, d["lvl"]])
        elif kind == "skill":
            k = key(d["name"])
            s = skills.get(k)
            if not s:
                s = skills[k] = {"name": d["name"], "lvl": [0, 0], "type": None, "slot": None, "history": [], "desc": [], "was": [], "gained": w}
            s["name"] = d["name"]
            if d["type"]:
                s["type"] = d["type"]
            if d["slot"] is not None:
                s["slot"] = d["slot"]
            if d["lvl"] != s["lvl"] and (d["src"] == "sheet" or d["lvl"] > s["lvl"]):
                s["lvl"], s["at"] = d["lvl"], w
                s["history"].append([w, d["lvl"]])
        elif kind == "rename":
            s = skills.pop(key(d["a"]), None)
            if s:
                s["was"].append(s["name"])
                s["name"], s["evolved"] = d["b"], w
                skills[key(d["b"])] = s
        elif kind == "desc":
            s = skills.get(key(d["name"]))
            if not s:
                skills.setdefault("?" + key(d["name"]), {"desc": []})["desc"].append({"at": w, **d})
                continue
            if d["type"]:
                s["type"] = d["type"]
            d = {**d, "text": whole(s, d["text"])}
            if not s["desc"] or s["desc"][-1]["text"] != d["text"]:
                s["desc"].append({"at": w, **d})
        elif kind == "told":
            s = skills.get(key(d["name"]))
            up = next((x[0] for o, x in zip(s["history"], s["history"][1:]) if o[1][0] < x[1][0] == s["lvl"][0]), None) if s else None
            if up and up[0] == w[0] and 0 <= w[2] - up[2] < 900 and s["lvl"][0] not in stages(s):
                n = s["lvl"][0]
                s["desc"].append({"at": w, "lvl": s["lvl"], "type": None, "category": None, "told": n,
                                  "text": whole(s, f"{n}{ {2: 'nd', 3: 'rd'}.get(n, 'th')} stage: {d['text']}")})
        elif kind == "stat":
            v = stats.setdefault(d["name"], {"value": 0, "history": []})
            if v["value"] != d["value"]:
                v["history"].append([w, d["value"]])
            v["value"], v["at"] = d["value"], w
            if d["name"] in STATS:
                since = 0
        elif kind == "kill":
            kills.append({"at": w, **d})
    for k in [k for k in skills if k.startswith("?")]:
        e = skills.pop(k)
        s = skills.get(k[1:])
        if s:
            s["desc"] = e["desc"] + s["desc"]
    for c in classes.values():
        o = options.get(key(c["name"]))
        c["text"] = o["text"] if o else ""
        c["texts"] = {n: options[key(n)]["text"] for n in c["was"] if key(n) in options}
        c["skills"] = [s["name"] for s in skills.values() if s["slot"] == c["slot"]]
    return {"name": HERO[series][0], "classes": [classes[k] for k in sorted(classes)],
            "skills": sorted(skills.values(), key=lambda s: (s["slot"] or 99, s["type"] or "", s["name"])),
            "gone": gone, "stats": stats, "points_since": since, "kills": kills,
            "options": [o for o in options.values()]}
