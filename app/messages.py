"""Character sheet for books that are described in a file of app/series with "reader": "messages".
What the book prints is written there as it stands, with blanks: "Your {name} skill is now level {level}".
Same two steps as every reader: parse() finds timed events, fold() uses only those heard so far.
A sheet or a block of lines is one event, timed at its last line that is used, so nothing of it shows before that has been heard."""
import re

NUMBERS = {"level", "was", "number", "percent"}
KINDS = {"row", "skill", "text", "fact", "stat", "lost", "rename"}
QUOTE = "“\""
WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()


def num(s):
    return WORDS.index(s.lower()) if s.lower() in WORDS else int(re.sub(r"\D", "", s))


def key(n):
    return re.sub(r"[^a-z0-9]", "", n.lower())


def pattern(p, cfg, exact=False):
    """'Your {name} skill is now level {level}!' -> a compiled expression for the whole line"""
    if p.startswith("regex:"):
        return re.compile(p[6:])
    names = [a for k, l in (cfg.get("stats") or {}).items() for a in [k, *l]]
    out = []
    for x in re.split(r"(\{[a-z_]+(?:=[^{}]+)?\})", p.strip().rstrip(".") if exact else p.strip().rstrip(".!")):
        m = re.fullmatch(r"\{([a-z_]+)(?:=([^{}]+))?\}", x)
        if not m:
            x = re.sub(r"(?:\\[-–—]|[-–—])+", "[-–—]+", re.escape(x))
            out.append(re.sub(r":(?:\\ | )+", r":\\s*", re.sub("['’]", "['’]", x)).replace("\\ ", " ").replace(" ", r"\s+"))
        elif m[1] == "any":
            out.append(".*?")
        else:
            body = ("|".join(re.escape(o) for o in m[2].split("|")) if m[2] else "|".join(map(re.escape, sorted(names, key=len, reverse=True))) if m[1] == "stat"
                    else r"\d[\d,]*|\b(?:" + "|".join(WORDS) + r")\b" if m[1] in NUMBERS else r"\S.{0,70}?" if m[1] == "name" else ".+" if m[1] == "text" else r"[^\[\]()]+?")
            out.append(f"(?P<{m[1]}>{body})")
    return re.compile("".join(out) + (r"\.?\s*$" if exact else r"[.!]*\s*$"), re.I)


def ready(cfg):
    """Compiles every pattern once. Raises ValueError with a message for whoever wrote the file."""
    def one(p, exact=False):
        try:
            return pattern(p, cfg, exact)
        except re.error as e:
            raise ValueError(f"can't read the pattern {p!r}: {e}")
    many = lambda v, exact=False: [one(p, exact) for p in ([v] if isinstance(v, str) else v or [])]
    groups = {g["id"] for g in cfg.get("groups", [])} | {"title"}

    def rule(r, where):
        if r.get("is") not in KINDS:
            raise ValueError(f"{where}: \"is\" must be one of {', '.join(sorted(KINDS))}, not {r.get('is')!r}")
        if not r.get("line"):
            raise ValueError(f"{where}: \"line\" is missing")
        if r["is"] == "skill" and "{" not in r.get("group", "") and r.get("group") not in groups:
            raise ValueError(f"{where}: the group {r.get('group')!r} isn't in \"groups\"")
        return {**r, "line": many(r["line"]), "text_until": many(r.get("text_until")), "text_keep": many(r.get("text_keep")), "unless_before": many(r.get("unless_before"))}
    sheet = cfg.get("sheet")
    c = {"messages": [rule(r, f"message {i + 1}") for i, r in enumerate(cfg.get("messages", []))], "sheet": None}
    if sheet:
        sections = {}
        for head, s in sheet.get("sections", {}).items():
            s = {"group": s} if isinstance(s, str) else s
            if s and s.get("group") not in groups:
                raise ValueError(f"section {head!r}: the group {s.get('group')!r} isn't in \"groups\"")
            sections[head.lower()] = s and {**s, "item": many(s.get("item") or sheet.get("item") or ["{name}"], True)}
        c["sheet"] = {**sheet, "start": many(sheet["start"]), "end": many(sheet.get("end")), "sections": sections,
                      "lines": [rule(r, f"sheet line {i + 1}") for i, r in enumerate(sheet.get("lines", []))]}
    if not c["messages"] and not sheet:
        raise ValueError('needs "messages", a "sheet", or both')
    return {**cfg, "_": c}


def values(m):
    """What the blanks of a line hold"""
    return {k: num(v) if k in NUMBERS else v.strip() for k, v in m.groupdict().items() if v is not None}


def fill(s, v):
    return re.sub(r"\{(\w+)\}", lambda m: str(v.get(m[1], "")), s)


def match(ps, t, anywhere=False):
    return next((m for p in ps for m in [p.search(t) if anywhere else p.match(t)] if m), None)


def told(r, v, cfg):
    """A rule and its values -> kind, data of an event"""
    k = r["is"]
    if k == "row":
        n = v.get("name") or r.get("name")
        return "row", {"row": r.get("row", "Level"), "name": r.get("call", {}).get(n, n), "old": v.get("old"), "level": v.get("level")}
    if k == "skill":
        g = fill(r["group"], v).lower() if "{" in r["group"] else r["group"]
        kind = fill(r["kind"], v) if r.get("kind") else None
        return "skill", {"name": v["name"], "group": g, "kind": kind and kind[:1].upper() + kind[1:], "level": v.get("level"), "mark": fill(r.get("mark", ""), v), "text": v.get("text", ""),
                         "known": bool(r.get("known")), "or_row": bool(r.get("or_row"))}
    if k == "fact":
        return "fact", {"fact": r.get("fact") or v["fact"], "value": fill(r["value"], v) if r.get("value") else str(v.get("text") or v.get("level") or v.get("number") or "").rstrip(".")}
    if k == "stat":
        return "stat", {next(n for n, l in cfg["stats"].items() for a in [n, *l] if a.lower() == v["stat"].lower()): v["number"]}
    if k == "rename":
        return "rename", {"old": v["old"], "name": v["name"]}
    return k, {"name": v["name"], "text": v.get("text", "")}


def items(s, t, cfg):
    """One line of a list, or several with a separator -> what is on it; None when the line isn't part of the list"""
    out = []
    for x in t.split(s["split"]) if s.get("split") else [t]:
        m = match(s["item"], x.strip())
        if m:
            v = values(m)
            if v["name"].lower() not in [k.lower() for k in cfg.get("skip", ["None"])]:
                kind = fill(s.get("kind", ""), v)
                out.append([v["name"], v.get("level"), fill(s.get("mark", ""), v), v.get("text", ""), kind[:1].upper() + kind[1:]])
    return out if m or out else None


def read_sheet(T, i, cfg):
    """The sheet that starts at line i -> (its last line that is used, what it says)"""
    s, d, sec, last = cfg["_"]["sheet"], {"rows": [], "stats": {}, "facts": {}, "lists": {}}, None, i

    def use(t):
        for r in s["lines"]:
            m = match(r["line"], t)
            if m:
                kind, x = told(r, values(m), cfg)
                if kind == "row":
                    d["rows"].append(x)
                elif kind == "stat":
                    d["stats"].update(x)
                elif kind == "fact":
                    d["facts"][x["fact"]] = x["value"]
                elif kind == "skill":
                    d["lists"].setdefault(x["group"], []).append([x["name"], x["level"], x["mark"], x["text"], x["kind"] or ""])
                return True
    use(T[i].strip())
    for j in range(i + 1, min(i + s.get("max_lines", 160), len(T))):
        t = T[j].strip()
        if match(s["end"], t) or any(q in t for q in QUOTE[:1]) or re.match(r"(?:chapter|epilogue|interlude)\b", t, re.I) or match(s["start"], t):
            break
        if use(t):
            last = j
            continue
        m = re.match(r"([^:\[(]+?)\s*(?:[\[(][^\])]*[\])]\s*)*(?::\s*(?:\(?\d+/\d+\)?)?\s*(.*))?$", t)
        head = m[1].lower() if m else ""
        if head in s["sections"] and (not m[2] or (s["sections"][head] or {}).get("split") and items(s["sections"][head], m[2], cfg)):
            sec = s["sections"][head]
            if sec:
                d["lists"].setdefault(sec["group"], [])
                last = j
                if m[2]:
                    d["lists"][sec["group"]] += items(sec, m[2], cfg) or []
            continue
        if sec:
            l = items(sec, t, cfg) if len(t) < 200 else None
            if l is None:
                break
            d["lists"][sec["group"]] += l
            last = j
        elif len(t) > s.get("longest", 400):
            break
    return last, d


def parse(paras, cfg, pos=None):
    """paras: [(idx, chap, rel, text)] of one book -> [(idx, chap, rel, kind, data)]"""
    T, ev, skip, c, own = [p[3].strip() for p in paras], [], -1, cfg["_"], cfg.get("mine") or {}
    hers = {k.lower(): v for k, v in own.get("names", {}).items()}
    here = [r for r in c["messages"] if "books" not in r or pos in r["books"]]
    whole = [r for r in here if not r.get("anywhere")]

    def add(i, kind, d):
        ev.append((paras[i][0], paras[i][1], paras[i][2], kind, d))

    def part(i):
        return 0 <= i < len(T) and (T[i][:1] in "[<{" and T[i] or T[i][:2] in ("“[", "\"[") or any(match(r["line"], T[i]) for r in whole))

    def mine(i):
        """Other people get the same messages: is this one the main character's?"""
        n = own.get("near")
        if n and not any(cfg["first"] in t for t in T[max(0, i - n):i + n + 1]):
            return False
        if not hers:
            return True
        a = b = i
        while part(a - 1):
            a -= 1
        while part(b + 1):
            b += 1
        if any(t[:1] in QUOTE for t in T[a:b + 1]):
            return False        # somebody says it, or dreams it
        for t in T[a:b + 1]:
            for r in whole:
                m = match(r["line"], t)
                if m and any(v is not None and hers.get(v.lower(), False) in (True,) or v is not None and pos in (hers.get(v.lower()) if isinstance(hers.get(v.lower()), list) else ())
                             for v in (m.groupdict().get("name"), m.groupdict().get("old"))):
                    return True
        return False

    def following(i, r):
        """Text on the lines after a message -> (last line, text)"""
        out, last = [], i
        for j in range(i + 1, min(i + 1 + r.get("text_max", 0), len(T))):
            t = T[j]
            if t[:1] in QUOTE:
                break
            if r["text_until"] and match(r["text_until"], t):
                return last, "\n".join(out)
            if not r["text_keep"]:
                out.append(t)
                last = j
            elif match(r["text_keep"], t):
                out.append(t)
                last = j
            elif out:
                break
        return (i, "") if r["text_until"] else (last, "\n".join(out))

    i = -1
    while i + 1 < len(T):
        i += 1
        t = T[i]
        if not t:
            continue
        if c["sheet"] and match(c["sheet"]["start"], t):
            last, d = read_sheet(T, i, cfg)
            if d["rows"] or d["stats"] or any(d["lists"].values()):
                add(last, "sheet", d)
                i = last
                continue
        for r in here:
            if t[:1] in QUOTE and not r.get("anywhere"):
                continue
            m = match(r["line"], t, r.get("anywhere"))
            if not m or not mine(i) or any(match(r["unless_before"], x) for x in T[max(0, i - 2):i]):
                continue
            kind, d = told(r, values(m), cfg)
            if kind == "stat" and r.get("one"):     # the story mentions a single number, now and then without what the hero wears
                add(i, "number", {"stat": next(iter(d)), "value": next(iter(d.values())), "note": r.get("note", "")})
                break
            if kind == "stat":      # the lines with stats that follow belong to it
                j = i
                while j + 1 < len(T) and match(r["line"], T[j + 1]):
                    j += 1
                    d.update(told(r, values(match(r["line"], T[j])), cfg)[1])
                if len(d) >= cfg.get("stats_together", len(cfg["stats"])):
                    add(j, "stats", d)
                i = j
                break
            at = i
            if r.get("text_max"):
                at, text = following(i, r)
                d["text"] = text or d.get("text", "")
            add(at, kind, d)
    ev.sort(key=lambda e: e[0])
    return ev


def fold(events, cfg, ignored=None):
    """events: [(where, kind, data)] already cut at the listener's position. ignored: a list that gets what was left out, for try_series.py"""
    rows, have, gone, stats, facts, texts, listed = {}, {}, [], {}, {}, {}, {}
    some = {s["group"] for s in cfg.get("sheet", {}).get("sections", {}).values() if isinstance(s, dict) and s.get("partial")}      # lists that don't name everything
    names = {key(n): key(g[0]) for g in cfg.get("same", []) for n in g}
    order, each, label = [x.lower() for x in cfg.get("order", [])], cfg.get("rows") == "each", {g["id"]: g for g in cfg.get("groups", [])}
    drop = cfg.get("ignore_in_names", [])

    def ident(n, group=""):
        for x in drop:
            n = n.replace(x, "")
        return (group == "title", names.get(key(n), key(n)))

    def find(n):
        return next((have[k] for k in (ident(n), ident(n, "title")) if k in have), None)

    def score(mark):
        """Where 'Iron 7, 41%' stands on the ladder of the book, or None"""
        w = next((order.index(x) for x in re.findall(r"[a-z]+", mark.lower()) if x in order), None)
        return None if w is None else [w, *map(int, re.findall(r"\d+", mark))]

    def left(w, why):
        if ignored is not None:
            ignored.append((w, why))

    def row(w, d, sure):
        k = key(d["name"] or "") if each else d["row"]
        if each:
            k = names.get(k, k)
        c = rows.get(k)
        if c and not sure and d["level"] is not None and c["lvl"] is not None and d["level"] < c["lvl"]:
            return left(w, f"{d['name'] or d['row']} level {d['level']} after {c['lvl']}")
        if not c:
            c = rows[k] = {"slot": len(rows) + 1, "form": "", "name": d["name"] or cfg.get("no_name", d["row"]), "named": bool(d["name"]), "lvl": None, "history": [], "was": [], "gained": w, "at": w, "label": d["row"], "evolved": []}
        elif d["name"] and key(d["name"]) != key(c["name"]):
            if c["named"]:
                c["was"].append(c["name"])
                c["evolved"].append([w, c["name"], d["name"]])
            c["name"], c["named"] = d["name"], True
        elif d["name"] and d["name"][:1].isupper():
            c["name"] = d["name"]
        if d["level"] is not None and d["level"] != c["lvl"]:
            c["history"].append([w, d["level"]])
            c["lvl"], c["at"] = d["level"], w

    def skill(w, name, group, kind, level, mark, text, sure):
        k = ident(name, group)
        s = have.get(k)
        if s and not sure:
            a, b = score(s["rarity"]) if not s["levels"] else None, score(mark)
            if level is not None and s["levels"] and level < s["history"][-1][1] or a and b and b < a:
                return left(w, f"{name} {level if level is not None else mark} after {s['rarity']}")
        if not s:
            s = next((x for x in gone if ident(x["name"], x["group"]) == k), None)       # back after a sheet that left it out
            gone[:] = [x for x in gone if x is not s]
            s = have[k] = s or {"name": name, "history": [], "was": [], "gained": w, "at": w, "levels": False, "rarity": "", "shown": sure}
        if s["name"] != name and key(s["name"]) != key(name):
            s["was"].append(s["name"])
        if group in label or group == "title":
            s["group"] = group if sure or not s.get("group") else s["group"]
        if key(s["name"]) != key(name) or name[:1].isupper():
            s["name"] = name
        g = label.get(s.get("group"), {})
        s["type"] = kind or s.get("type") or g.get("one") or cfg.get("title", "Title")
        now = level if level is not None else mark
        if now not in (None, ""):
            now = now if level is not None else now[:1].upper() + now[1:]
            s["levels"], s["rarity"] = level is not None, str(now)
            if s["history"] and type(s["history"][-1][1]) is not type(now):
                s["history"] = []
            if not s["history"] or s["history"][-1][1] != now:
                s["history"].append([w, now])
                s["at"] = w
        if text:
            texts.setdefault(k[1], []).append({"at": w, "text": text[:1].upper() + text[1:]})
        return k

    for w, kind, d in events:
        if kind == "sheet":
            for r in d["rows"]:
                row(w, r, True)
            facts.update({k: x[:1].upper() + x[1:] for k, x in d["facts"].items()})
            for k, n in d["stats"].items():
                stat(stats, k, n, w)
            listed.update(d["stats"])
            seen = set()
            for g, l in d["lists"].items():
                for x in l:
                    if ident(x[0], g) not in seen:
                        seen.add(skill(w, x[0], g, x[4], x[1], x[2], x[3], True))
            for k, s in list(have.items()):
                if k not in seen and s.get("group") in d["lists"] and s.get("group") not in some:
                    gone.append(have.pop(k))
        elif kind == "stats":
            low = [k for k, n in d.items() if n < listed.get(k, 0)]
            if low:     # somebody else's
                left(w, "stats: " + ", ".join(f"{k} {d[k]} after {listed[k]}" for k in low))
                continue
            for k, n in d.items():
                stat(stats, k, n, w)
            listed.update(d)
        elif kind == "number":
            stat(stats, d["stat"], d["value"], w, d["note"])
        elif kind == "row":
            row(w, d, False)
        elif kind == "skill":
            r = next((r for r in rows.values() if key(r["name"]) == key(d["name"])), None) if d["or_row"] else None
            if r:
                row(w, {"row": r["label"], "name": r["name"], "old": None, "level": d["level"]}, False)
            elif not d["known"] or find(d["name"]):
                skill(w, d["name"], d["group"], d["kind"], d["level"], d["mark"], d["text"], False)
        elif kind == "fact":
            facts[d["fact"]] = d["value"]
        elif kind == "lost":
            s = find(d["name"])
            if s:
                gone.append(have.pop(ident(s["name"], s["group"])))
        elif kind == "rename":
            s = find(d["old"])
            if s:
                have.pop(ident(s["name"], s["group"]))
                s["was"].append(s["name"])
                s["name"], s["at"] = d["name"], w
                have[ident(d["name"], s["group"])] = s
        elif kind == "text" and len(d["text"]) >= 15:
            texts.setdefault(ident(d["name"])[1], []).append({"at": w, "text": d["text"]})

    slots = {g["id"]: i + 1 for i, g in enumerate(cfg.get("groups", []))}
    for s in [*have.values(), *gone]:
        s["desc"] = []
        for x in sorted((x for k in dict.fromkeys(ident(n)[1] for n in [*s["was"], s["name"]]) for x in texts.get(k, [])), key=lambda x: x["at"]):
            if not s["desc"] or s["desc"][-1]["text"] != x["text"]:
                s["desc"].append({**x, "category": None})
        s["slot"] = slots.get(s.pop("group", None), 0)
        s["lvl"] = [1, s["history"][-1][1] if s["levels"] and s["history"] else 0]
    for c in rows.values():
        c.pop("named")
        c["lvl"], c["skills"], c["text"] = c["lvl"] or 0, [], ""

    def rank(s):        # high to low where there is a number or a ladder; the rest in the order it came
        a = score(s["rarity"])
        return (0, [-s["lvl"][1]]) if s["levels"] else (1, [-x for x in a]) if a else (2, [])
    skills = sorted(have.values(), key=lambda s: (s["slot"], rank(s) if s["slot"] else (0, [])))
    wanted = [r.lower() for r in cfg["rows"]] if isinstance(cfg.get("rows"), list) else []
    classes = sorted(rows.values(), key=lambda c: (wanted.index(c["label"].lower()) if c["label"].lower() in wanted else 99, c["slot"]))
    for i, c in enumerate(classes):
        c["slot"] = i + 1
    first = cfg.get("facts", [])
    return {"name": cfg["hero"], "style": "screen", "classes": classes, "skills": skills, "gone": gone, "stats": {k: stats[k] for k in cfg.get("stats") or {} if k in stats}, "form": "",
            "facts": {k: facts[k] for k in sorted(facts, key=lambda k: first.index(k) if k in first else 99) if facts[k] and facts[k] not in cfg.get("skip", [])},
            "groups": [[slots[g["id"]], g["name"]] for g in cfg.get("groups", []) if any(s["slot"] == slots[g["id"]] for s in skills)],
            "history": cfg.get("history", "Rank"), "titles": cfg.get("titles", "Titles"), "points_since": 0, "kills": [], "options": []}


def stat(stats, k, n, w, note=""):
    v = stats.setdefault(k, {"value": 0, "history": []})
    if v["value"] != n or v.get("note", "") != note or not v["history"]:
        v["history"].append([w, n, note] if note else [w, n])
    v["value"], v["at"], v["note"] = n, w, note
