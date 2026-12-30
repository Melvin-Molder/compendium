"""The timeline: a whole book cut into small pieces in the book's own words, each labeled so a question can find it.

An AI says where each piece ends and labels it (who is really in it, what kind of moment, words someone may ask with). The code copies the
text and makes sure every sentence is in a piece, so nothing here can be false or left out. Labels only help to find a piece and are never shown
or passed on: they may know the whole chapter, the listener may not. A piece exists for the listener once its last sentence has been heard."""
import fcntl, json, math, os, re, time, urllib.request
from collections import Counter

core = None         # server.py puts itself here
VERSION = "3"
KINDS = ["person", "tie", "deal", "item", "power", "wound", "goal", "secret", "rule", "turn", "other"]

PROMPT = """You make the index of a novel, so that a question asked chapters later finds the right lines. Below is what is known already, then one chapter, one paragraph per line, with a number before each sentence.

Read the whole chapter first. Then cut ALL of it, from the first sentence to the last, into consecutive pieces of about 3 to 8 sentences. Start a new piece when the subject, the speaker's point or the action changes. Keep a question with its answer, and an offer with its terms and the yes or no.

For each piece, in order:
- to: the number of its last sentence. The next piece starts right after it, so nothing is skipped.
- kind: what is most worth remembering in it:
  person (who someone is, their job, past or looks), tie (what people are to each other), deal (offer, promise, price, payment, debt), item (something gained, lost, given, made), power (what an ability does, its limits or settings), wound (injury, curse, illness), goal (what someone decides or wants, and why), secret (suspicion, discovery, lie, open question), rule (how a place, group or the world works), turn (something happens that changes things), other.
- people: the names of everyone who acts, speaks or is talked about in it, also when the text says only "he", "she", "I" or a word like "the captain". Work out who that is from the lines before. Use [] if nobody has a name.
- find: 5 to 10 single words for what the piece is about. First the words someone would use when asking about it in everyday speech, also if they are not in the text (for "take my horse until spring": lend, borrow, loan, favor), then the names of things and places in it.

Only this chapter counts. If you recognise the book, use nothing you remember about it.

KNOWN ALREADY:
{known}

CHAPTER:
{text}"""

_o = lambda p: {"type": "object", "additionalProperties": False, "required": list(p), "properties": p}
_l = lambda x: {"type": "array", "items": x}
S, I = {"type": "string"}, {"type": "integer"}
SCHEMA = _o({"moments": _l(_o({"to": I, "kind": {"type": "string", "enum": KINDS}, "people": _l(S), "find": _l(S)}))})


def ask(text, model):
    """The marks for one chapter, and what they cost in US cents."""
    if model in core.ai.CLAUDE:
        body = {"model": model, "max_tokens": 16000, "messages": [{"role": "user", "content": text}],
                "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}}}
        for wait in (3, 20, None):
            try:
                q = urllib.request.Request("https://api.anthropic.com/v1/messages", json.dumps(body).encode(),
                                           {"Content-Type": "application/json", "x-api-key": core.ai.key("claude"), "anthropic-version": "2023-06-01"})
                with core.ai._open(q, "Claude", 240) as r:
                    r = json.load(r)
                return json.loads("".join(x.get("text", "") for x in r["content"]))["moments"], (r["usage"]["input_tokens"] * .1 + r["usage"]["output_tokens"] * .5) / 1e4
            except Exception as e:
                if wait is None:
                    raise
                print("timeline, trying again:", repr(e)[:200], flush=True)
                time.sleep(wait)
    # streamed, so it can step aside the moment the listener asks something
    a = core.ai.spare(core.ai.for_books() or core.ai.get("local"))
    if not a:
        raise RuntimeError("no local AI to make the index with")
    return a.json(text, SCHEMA, 7000, core.ai.waiting)["moments"], 0


def mark(b, c, model):
    """One chapter's moments as (s0, s1, kind, people, find), checked against the text."""
    d = core.db()
    rows = d.execute("select idx,para,text from sent where book=? and chap=? order by idx", (b["id"], c["idx"])).fetchall()
    if sum(len(r["text"].split()) for r in rows) < 60:
        return [], 0
    notes = d.execute("""select c.title, n.json from note n join chapter c on c.book=n.book and c.idx=n.chap join book k on k.id=n.book
        where k.series=? and (k.pos<? or (k.pos=? and n.chap<?)) order by k.pos desc, n.chap desc limit 3""", (b["series"], b["pos"], b["pos"], c["idx"])).fetchall()
    hero = core.sheet.HERO.get(b["series"])
    known = "\n".join(([f"The main character is {hero[0]}."] if hero else []) + [f"{r['title']}: {json.loads(r['json'])['summary']}" for r in reversed(notes)]) or "(nothing)"
    return pieces(rows, known, model)


def pieces(rows, known, model, ask=None):
    """Cuts sentences (idx, para, text) into labeled pieces: (s0, s1, kind, people, find), and the cost."""
    ask = ask or globals()["ask"]
    said = known + " " + " ".join(r["text"] for r in rows)
    out, a, cost = [], 0, 0
    while len(rows) - a > (8 if a else 0):      # a small model may stop halfway: it then goes on from there, with a few lines before it to see who is talking
        lo = max(0, a - 12)
        text = "".join(("\n" if i > lo and rows[i]["para"] != rows[i - 1]["para"] else " " if i > lo else "") + f"[{i + 1}] {rows[i]['text']}" for i in range(lo, len(rows)))
        found, c1 = ask(PROMPT.format(known=known, text=text) + (f"\n\nSentences up to {a} are done already. Your first piece starts at sentence {a + 1}." if a else ""), model)
        cost += c1
        start = a
        for m in sorted(found, key=lambda m: m["to"]):
            z = min(m["to"], len(rows)) - 1
            if z < a:
                continue
            if z - a > 30 and a - start >= 10:      # one label for that much text means it got lazy: go on from here instead
                break
            people = list(dict.fromkeys(p.strip() for p in m["people"] if p.strip() and re.search(r"\b" + re.escape(p.strip().split()[0]) + r"\b", said)))[:6]
            for i in range(a, z + 1, 12):      # a piece that's too long is cut, with the same label
                out.append((rows[i]["idx"], rows[min(i + 11, z)]["idx"], m["kind"], people, [w.lower() for w in m["find"]][:12]))
            a = z + 1
        if a - start < 10 and len(rows) - a > 8:       # better no index than half of one
            raise RuntimeError(f"index stops at sentence {a} of {len(rows)}")
    if a < len(rows):
        out[-1] = (out[-1][0], rows[-1]["idx"], *out[-1][2:])
    return out, cost


def next_chapter():
    return next(chapters(), None)


def chapters(wait=()):
    """The chapters to index: the books being prepared, in order, then the finished books before them. wait: chapters whose summary is still to come."""
    p, _ = core.progress()
    todo = core.prep_books(p)
    for b in todo + [x for bs in core.prep_series(p) for x in bs if x not in todo]:
        for c in core.db().execute("""select c.*, n.stamp nstamp, d.stamp dstamp from chapter c left join note n on n.book=c.book and n.chap=c.idx
                left join momentdone d on d.book=c.book and d.chap=c.idx where c.book=? order by c.idx""", (b["id"],)).fetchall():
            if not c["nstamp"] or (c["book"], c["idx"]) in wait:         # the summaries before a chapter help to label it
                break
            if c["dstamp"] != VERSION and ("moments", b["id"], c["idx"]) not in core.failed:
                yield b, c


def write(b, c, model=None, shared=False):
    """Mark one chapter. The lock keeps a job started by hand and the server's own loop (shared: several at a time) from doing the same one twice."""
    with open(os.path.join(os.path.dirname(core.DB), "timeline.lock"), "w") as l:
        fcntl.flock(l, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
        r = core.db().execute("select stamp from momentdone where book=? and chap=?", (b["id"], c["idx"])).fetchone()
        if r and r["stamp"] == VERSION:
            return
        t = time.time()
        a = core.ai.for_books()
        model = model or (core.WRITER if a.claude else a.model)
        got, cost = mark(b, c, model)
        with core.db() as d:
            d.execute("delete from moment where book=? and chap=?", (b["id"], c["idx"]))
            d.executemany("insert into moment values(?,?,?,?,?,?,?)", [(b["id"], c["idx"], a, z, k, json.dumps(p, ensure_ascii=False), " ".join(f)) for a, z, k, p, f in got])
            d.execute("insert or replace into momentdone values(?,?,?)", (b["id"], c["idx"], VERSION))
        print(f"timeline book {b['pos']:g} ch {c['idx']} {len(got)} pieces, {model}, {cost:.2f} cents, {time.time() - t:.0f}s", flush=True)


# ---------------------------------------------------------------- what the listener may see

def heard(v):
    """Pieces whose last sentence has been heard, oldest first."""
    out = []
    for b in v.series:
        if b["id"] in v.limits:
            out += [{**dict(r), "b": b["pos"]} for r in core.db().execute(
                """select m.*, s.t0, z.rel rel, c.title from moment m join sent s on s.book=m.book and s.idx=m.s0 join sent z on z.book=m.book and z.idx=m.s1
                join chapter c on c.book=m.book and c.idx=m.chap where m.book=? and z.rel<=? order by m.s0""", (b["id"], v.limits[b["id"]]))]
    return out


def joined(ms):
    """Pieces that follow each other become one, so nothing is sent twice."""
    out = []
    for m in ms:
        if out and out[-1]["book"] == m["book"] and out[-1]["chap"] == m["chap"] and m["s0"] - out[-1]["s1"] <= 3:
            out[-1] = {**out[-1], "s1": m["s1"]}
        else:
            out.append(m)
    return out


def words_of(v, m, lead=35):
    """The moment in the book's words, with a little before it so it's clear who speaks. Never past what has been heard."""
    d = core.db()
    rows = d.execute("select idx,para,rel,text from sent where book=? and chap=? and idx between ? and ? and rel<=? order by idx", (m["book"], m["chap"], m["s0"] - 8, m["s1"], v.limits[m["book"]])).fetchall()
    at = [i for i, r in enumerate(rows) if m["s0"] <= r["idx"] <= m["s1"]]
    if not at:
        return ""
    a, z, n = at[0], at[-1], 0
    while a and n < lead and not re.fullmatch(r"[\s*#~-]+", rows[a - 1]["text"]):
        a -= 1
        n += len(rows[a]["text"].split())
    return core.ingest.join([(r["para"], r["text"]) for r in rows[a:z + 1]], 0, 1)


def stem(w):
    w = w.lower().replace("’", "'").removesuffix("'s")
    for e in ("ing", "ied", "ed", "ies", "es", "s", "er", "e"):
        if len(w) > len(e) + 2 and w.endswith(e):
            return w[:-len(e)]
    return w


_bags = {}
W = {"text": 1.0, "find": 1.3, "people": 1.6, "len": .4, "name": .5, "all": 1.0, "near": .3, "who": .35, "cut": .1}


def bags(book):
    """The words each piece of a book can be found by, kept in memory until its index grows."""
    d = core.db()
    k = d.execute("select count(*), max(rowid) from moment where book=?", (book,)).fetchone()[:]
    if book not in _bags or _bags[book][0] != k:
        sents = {r["idx"]: r["text"] for r in d.execute("select idx,text from sent where book=?", (book,))}
        out = {}
        for m in d.execute("select * from moment where book=?", (book,)):
            text = [stem(x) for i in range(m["s0"], m["s1"] + 1) for x in re.findall(r"[\w’'-]+", sents.get(i, ""))]
            out[m["s0"]] = (set(text), {stem(x) for x in re.findall(r"[\w’'-]+", m["find"])} | {stem(m["kind"])},
                            {stem(x) for p in json.loads(m["people"]) for x in p.split()}, len(text))
        _bags[book] = (k, out)
    return _bags[book][1]


def pick(v, q, words, names, fresh, n):
    """The heard pieces that fit a question best, oldest first."""
    ms = heard(v)
    if not ms:
        return []
    by = {b: bags(b) for b in {m["book"] for m in ms}}
    bag = [by[m["book"]][m["s0"]] for m in ms]
    said = set().union(*(b[0] for b in bag))        # a name that hasn't come up yet must not lead to its nameless first appearance
    bag = [(t, f, p & said, n) for t, f, p, n in bag]
    df = Counter(w for t, f, p, _ in bag for w in t | f | p)
    mean = sum(b[3] for b in bag) / len(bag)
    want, who = {stem(w) for w in words}, {stem(w) for w in names}
    worth = {k: math.log(1 + len(ms) / df[k]) * (W["name"] if k in who else 1) for k in want if df[k]}
    score = []
    beside = lambda i, j: 0 <= j < len(ms) and ms[i]["book"] == ms[j]["book"] and ms[i]["chap"] == ms[j]["chap"]
    has = [{k: (W["text"] if k in t else 0) + (W["find"] if k in f else 0) + (W["people"] if k in p else 0) for k in worth if k in t or k in f or k in p} for t, f, p, _ in bag]
    for i, (_, _, _, size) in enumerate(bag):
        if not has[i]:
            continue
        near = [has[j] for j in (i - 1, i + 1) if beside(i, j)]      # a talk runs on over the cut: what's said right beside it counts a little
        x = got = named = 0
        for k, g in worth.items():
            h = has[i].get(k, 0)
            h = max(h, W["near"] * max((o.get(k, 0) for o in near), default=0))
            x += g * h / (h + 1)
            got += g * min(h, 1)
            named = max(named, min(h, 1)) if k in who else named
        x *= (1 + W["all"] * got / sum(worth.values())) / (1 - W["len"] + W["len"] * max(size, 30) / mean)
        if who:
            x *= W["who"] + (1 - W["who"]) * named
        score.append((x * (1 + (.8 if fresh else .15) * i / len(ms)), i))
    score = sorted(score, reverse=True)[:n]
    if fresh and len(score) < n // 2:
        have = {i for _, i in score}
        score += [(0, i) for i in range(len(ms) - 1, -1, -1) if i not in have][:n // 2 - len(score)]
    return joined([ms[i] for i in sorted({i for x, i in score if x == 0 or x > score[0][0] * W["cut"]})])


if __name__ == "__main__":      # python3 timeline.py <model> [chapters]: mark chapters now, whatever the answer engine is set to
    import sys
    import server
    t = sys.modules["timeline"]
    for _ in range(int((sys.argv + ["999"])[2])):
        x = t.next_chapter()
        if not x:
            break
        t.write(*x, sys.argv[1])
