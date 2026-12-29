"""The book's own lines: under an answer, so a wrong one is easy to spot, and as the answer itself when there is no AI.

No AI is involved in choosing them. Only text the listener may see comes in (server.py's View), so only that can come out."""
import math, re

core = None         # server.py puts itself here
END = re.compile(r"(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bSt\.)(?<!\bvs\.)(?<=[.!?…])[\"”’')\]]*\s+(?=[\"“‘'(\[]*[A-Z0-9])|\n+")
NOT_THERE = re.compile(r"hasn[’']t come up|isn[’']t in the chapters|couldn[’']t find|could not find", re.I)


def sentences(t):
    out, at = [], 0
    for m in END.finditer(t):
        out.append(t[at:m.end()].strip())
        at = m.end()
    return [x for x in [*out, t[at:].strip()] if x]


def stems(t):
    return {core.timeline.stem(w) for w in re.findall(r"[\w’'-]+", t) if len(w) > 2 and w.lower() not in core.STOP}


def rarity(v):
    """How much a word says: names and rare words a lot, common ones little."""
    def load():
        names, low = core.vocab(v)
        n = {}
        for w, c in [*low.items(), *names.items()]:
            s = core.timeline.stem(w)
            n[s] = n.get(s, 0) + c
        total = sum(n.values()) or 1
        return lambda w: math.log(1 + total / (20 + 20 * n.get(w, 0)))
    k = ("rarity",) + v.stamp()[:3]
    if k not in core._cache:
        for old in [x for x in core._cache if isinstance(x, tuple) and x[0] == "rarity"][:-3]:
            core._cache.pop(old, None)
    return core.cached(k, 3600, load)


def best(text, want, worth, most=45, least=0):
    """The few sentences of a text that share most with the wanted words: (score, words shared, the lines). least: go on until it's that many words."""
    ss = sentences(text)
    has, size, top = [stems(x) for x in ss], [len(x.split()) for x in ss], (0, set(), "")
    for i in range(len(ss)):
        got, n = set(), 0
        for j in range(i, len(ss)):
            n += size[j]
            if j > i and (n > most or j > i + 2 and n - size[j] >= least):
                break
            got = got | (has[j] & want)
            score = sum(worth(w) for w in got) / (12 + n) ** .35
            if score > top[0] and (n >= least or j == len(ss) - 1 or n + size[j + 1] > most):
                top = (score, got, " ".join(ss[i:j + 1]))
    return top


def behind(v, q, said, src, most=3):
    """Book lines that back an answer up, oldest first. Empty if none clearly does, None if the answer is that it isn't there."""
    book = [s for s in src if not s.get("note")]
    if not book or NOT_THERE.search(said):
        return None
    worth, asked, found = rarity(v), stems(q), {}
    for line in sentences(re.sub(r"\s*(\[[\d, ]+\])\s*([.!?])", r"\2 \1 ", said)):
        cited = {int(n) for n in re.findall(r"\d+", " ".join(re.findall(r"\[[\d, ]+\]", line)))}
        want = stems(re.sub(r"\[[\d, ]+\]", "", line))
        if len(want) < 2:
            continue
        full = sum(worth(w) for w in want)
        top = max(((x[0] * (1.3 if s["n"] in cited else 1), x[1], x[2], s) for s in book for x in [best(s["text"], want | asked, lambda w: worth(w) * (1 if w in want else .4), least=8)]), key=lambda x: x[0])
        share = sum(worth(w) for w in top[1] & want) / full
        if len(top[1] & want) >= 2 and share >= .3 and (top[2] not in found or found[top[2]][0] < share):
            found[top[2]] = (share, top[3])
    keep = sorted(found.items(), key=lambda x: -x[1][0])[:most]
    keep = [k for k in keep if not any(k[0] != o[0] and k[0] in o[0] for o in keep)]
    return [{"n": s["n"], "text": t} for t, (_, s) in sorted(keep, key=lambda k: (k[1][1]["b"], k[1][1]["c"], k[1][1]["t"]))]


def search(v, q, words, most=8):
    """The lines that fit a question best, best first, and the passages they come from."""
    names = core.vocab(v)[0]
    words = [w for w in words if w.lower() not in core.FILLER] or words
    if not words:
        return [], []
    rows, fresh = [], bool(core.RECENT.search(q))
    for n in [w if w in names else w.title() for w in words if w in names or w.title() in names][:2]:
        m = core.mention(v, n, "desc" if fresh else "asc")
        rows.append(core.passage_of(v, m) if m else None)
    rows += core.newest(v, words, 6) if fresh else []
    src = core.pack(v, [*rows, *core.search(v, words, 24)], 24)
    for m in core.timeline.pick(v, q, words, [w for w in words if w in names], fresh, 16):
        src.append({"n": len(src) + 1, "b": m["b"], "c": m["chap"], "t": round(m["t0"]), "text": core.timeline.words_of(v, m)})
    worth, want, out = rarity(v), stems(" ".join(words)), {}
    for s in src:
        score, got, t = best(s["text"], want, worth, 60, 25)
        if got and (t not in out or out[t][0] < score):
            out[t] = (score, s["n"])
    top = sorted(out.items(), key=lambda x: -x[1][0])
    keep, first = [], src and rows and rows[0] and not fresh and [k for k in top if k[1][1] == next((s["n"] for s in src if s["c"] == rows[0]["chap"] and s["text"] == rows[0]["text"]), 0)]
    if first and len(want) == 1:        # "who is ...": where they come in says most
        top = first[:1] + [k for k in top if k != first[0]]
    for t, (score, n) in top:
        if score < max(k[1][0] for k in top) * .5 and keep or len(keep) == most:
            break
        if not any(t in k["text"] or k["text"] in t for k in keep):
            keep.append({"n": n, "text": t})
    return src, keep
