"""Checks the people list when a local model writes it, every few chapters.

A small model spoils good entries when it's asked to edit a whole list, so it only gets small questions here: is this a person, are these two the same one.
What it takes out or puts together needs a clear yes, and book lines are part of the question. Entries written by Claude are never touched."""
import difflib, json, re, time

core = None         # server.py puts itself here
TITLES = set("mr mrs ms miss dr sir lord lady king queen prince princess captain old young the of a an and de la von van master madam madame monsieur mademoiselle doctor father mother brother sister uncle aunt elder professor".split())
_no = set()         # pairs already found to be two people, until a restart

KIND_SCHEMA = {"type": "object", "required": ["entries"], "properties": {"entries": {"type": "array", "items": {"type": "object", "required": ["id", "is"], "properties": {
    "id": {"type": "integer"}, "is": {"type": "string", "enum": ["person", "creature with a name", "group", "place or thing", "nameless"]}}}}}}
KIND_PROMPT = """These are entries of the who's who of a novel. Say for each what it is:
- person: someone with a name or a fixed title used as a name (such as "the Ferryman")
- creature with a name: an animal, monster or spirit with a name of its own
- group: several people at once, a family, an order, a crowd
- place or thing: not alive
- nameless: only a description, such as "a guard", "the old woman" or "wolf"

{entries}

Reply with only a JSON object: {{"entries": [{{"id": number, "is": string}}]}}, one for every entry."""

SAME_SCHEMA = {"type": "object", "required": ["why", "answer"], "properties": {"why": {"type": "string", "maxLength": 300}, "answer": {"type": "string", "enum": ["same", "different", "unclear"]}}}
SAME_PROMPT = """Two entries in the who's who of a novel may be about one person, listed twice under different names. Or they are two people, for example relatives who share a surname.

A. {a}
B. {b}

Lines from the book:
{lines}

Use only this. Say "same" only if it is clear that A and B are one and the same person: a nickname, a full name, a title with a name, or a false name that has been found out. Relatives, couples and people who talk to each other are "different". If you can't tell, "unclear".
Reply with only a JSON object: {{"why": string, "answer": "same" or "different" or "unclear"}}"""

JOIN_SCHEMA = {"type": "object", "required": ["name", "who", "bio"], "properties": {"name": {"type": "string", "maxLength": 60}, "who": {"type": "string", "maxLength": 200}, "bio": {"type": "string", "maxLength": 900}}}
JOIN_PROMPT = """These two entries in the who's who of a novel are about one person. Write them as one, using only what they say.

{a}
{b}

- name: the name they are best known by.
- who: one line, under 20 words, that makes a forgetful reader say "oh, that one".
- bio: 2 to 5 sentences with the whole story so far, in order, plain past tense.
Reply with only a JSON object: {{"name": string, "who": string, "bio": string}}"""


def wanted(a, by):
    """Only where the people were written by a model that isn't Claude, and it's still not Claude's turn."""
    return bool(a and not a.claude and by and not by.startswith("claude"))


def words(x):
    return {w for n in {x["name"], *x["aka"]} for w in re.findall(r"[\w’-]+", re.sub(r"[’']s\b", "", n.lower())) if w not in TITLES and len(w) > 2}


def alike(x, y):
    """Could these be one person? Generous: the model decides."""
    if words(x) & words(y):
        return True
    names = lambda e: [n.lower() for n in {e["name"], *e["aka"]}]
    if any(difflib.SequenceMatcher(None, m, n).ratio() > .8 for m in names(x) for n in names(y)):
        return True
    said = lambda e, o: any(n[:1].isupper() and re.search(r"\b" + re.escape(n) + r"\b", e["who"]) for n in {o["name"], *o["aka"]})
    known_as = re.compile(r"\b(alias|also known|known as|real name|true name|false name|nicknam|called|disguise|pretend|posing|identity|secretly|really)\b", re.I)
    return bool((said(x, y) or said(y, x)) and (known_as.search(x["who"] + " " + x["bio"]) or known_as.search(y["who"] + " " + y["bio"])))


def named(x, text):
    """Does the book use one of these as a name? The entry's own capitals say nothing: models write "Grieving Widow"."""
    for w in {w for n in {x["name"], *x["aka"]} for w in re.findall(r"[A-Za-z][\w’'-]*", n) if w.lower() not in TITLES}:
        big = len(re.findall(r"(?:(?<=[a-z,;] )|(?<=Mr\. )|(?<=Mrs\. )|(?<=Dr\. ))" + re.escape(w[:1].upper() + w[1:]) + r"\b", text))
        if big and big > len(re.findall(r"\b" + re.escape(w.lower()) + r"\b", text)):
            return True
    return False


def times(b, key):
    """In how many chapters they came up."""
    return core.db().execute("select count(*) from bio o join book k on k.id=o.book where k.series=? and o.key=?", (b["series"], key)).fetchone()[0]


def listed(x, y):
    """One's full name is already among the other's names, so that question has been answered."""
    full = lambda a, o: len(a["name"].split()) > 1 and a["name"].split()[0].lower() not in TITLES and a["name"] in o["aka"]
    return full(x, y) or full(y, x)


def line(x, bio=True):
    also = [n for n in x["aka"] if n != x["name"]]
    return x["name"] + (f" (also {', '.join(also)})" if also else "") + f": {x['who']}" + (f" {x['bio']}" if bio else "")


def lines(b, chap, x, y, most=10):
    """Book lines up to this chapter with both in them, then the latest with either. The sentence before each comes along."""
    has = lambda e: re.compile(r"\b(" + "|".join(re.escape(n) for n in sorted({e["name"], *e["aka"]}, key=len, reverse=True) if n[:1].isupper()) + r")\b") if any(n[:1].isupper() for n in {e["name"], *e["aka"]}) else re.compile(r"(?!)")
    p, q = has(x), has(y)
    rows = core.db().execute("""select s.idx, s.text, k.pos from sent s join book k on k.id=s.book where k.series=? and (k.pos<? or (k.pos=? and s.chap<=?)) order by k.pos, s.idx""",
                             (b["series"], b["pos"], b["pos"], chap)).fetchall()
    one, two, both = [], [], []
    for i, r in enumerate(rows):
        m, n = p.search(r["text"]), q.search(r["text"])
        near = " ".join(z["text"] for z in rows[max(0, i - 1):i + 1])
        if m and q.search(near) or n and p.search(near):
            both.append(i)
        elif m or n:
            (one if m else two).append(i)
    k = [*both[:2], *both[-3:]]
    k = dict.fromkeys([*k, *one[:1], *two[:1], *one[-3:], *two[-3:]])
    return "\n".join("- " + " ".join(z["text"].strip() for z in rows[max(0, i - 1):i + 1]) for i in sorted(list(k)[:most])) or "(none)"


def write(b, c):
    t, first, a = time.time(), c["idx"] - c["idx"] % core.EDIT_EVERY, core.ai.for_books()
    al = core.profiles(b, c["idx"])
    mine = [k for k, x in al.items() if x["last"] >= (b["pos"], first)]
    rows, gone = [], set()
    text = " ".join(core.chapter_text(b["id"], i) for i in range(c["idx"] + 1))
    ask = lambda text, schema, predict: a.json(text, schema, predict, core.ai.waiting)
    for i in range(0, len(mine), 20):
        part = mine[i:i + 20]
        for x in ask(KIND_PROMPT.format(entries="\n".join(f"{n}. {line(al[k], False)}" for n, k in enumerate(part))), KIND_SCHEMA, 900)["entries"]:
            if not 0 <= x["id"] < len(part) or part[x["id"]] in gone:
                continue
            k = part[x["id"]]
            # a second sign is needed: the book itself never uses the name as a name, and they were around for one chapter only
            if x["is"] in ("group", "place or thing") or x["is"] == "nameless" and not named(al[k], text) and times(b, k) < 2:
                gone.add(k)
                rows.append((k, {"drop": True}))
    asked = merged = 0
    for k in mine:
        for o in al:
            pair = frozenset((k, o))
            if o == k or k in gone or o in gone or pair in _no or not alike(al[k], al[o]) or asked >= 15:
                continue
            asked += 1
            r = {"answer": "same"} if listed(al[k], al[o]) else ask(SAME_PROMPT.format(a=line(al[k]), b=line(al[o]), lines=lines(b, c["idx"], al[k], al[o])), SAME_SCHEMA, 300)
            if r["answer"] != "same":
                if r["answer"] == "different":
                    _no.add(pair)
                continue
            old, new = sorted((k, o), key=lambda z: list(al).index(z))      # the entry that was there first keeps its history
            x = ask(JOIN_PROMPT.format(a=line(al[old]), b=line(al[new])), JOIN_SCHEMA, 700)
            known = {n for e in (al[old], al[new]) for n in (e["name"], *e["aka"])}
            if x["name"] not in known:
                x["name"] = al[old]["name"]
            rows.append((old, {"name": x["name"], "who": x["who"], "bio": x["bio"], "same": [new, *next((e.get("same", []) for z, e in rows if z == old), [])]}))
            rows = [(z, e) for n, (z, e) in enumerate(rows) if z != new and not any(z == y for y, _ in rows[n + 1:])]
            al[old] = {**al[old], "name": x["name"], "who": x["who"], "bio": x["bio"], "aka": sorted(known)}
            gone.add(new)
            merged += 1
    core.save_edits(b, c, rows)
    print(f"tidy book {b['pos']:g} ch {c['idx']}: {len(mine)} looked at, {sum('drop' in x for _, x in rows)} dropped, {asked} pairs asked, {merged} merged, {a.model} {time.time() - t:.0f}s", flush=True)
