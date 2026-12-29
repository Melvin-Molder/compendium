"""Tries an AI on a small made-up story: does it answer rightly, does it admit what it doesn't know, can it do the preparation, and how long would a book take.

The story was written for this test, so no model can know it, and nobody's own book is needed or spoiled."""
import json, random, re, threading, time

core = None         # server.py puts itself here

STORY = """The rain had not let up since Brackwater, and the ferry was late.
Tessaly Vane pulled her brown horse, Button, under the roof of the ferry house and counted her money again. Eleven silver marks. It had been twelve before she paid old Hob Marrick for the map.
"You will not cross tonight," said the ferryman. His name was Corvin Ashe, and he had only one hand. The other, he told anyone who asked, had gone to a pike the size of a boat.
"I will pay double."
"It isn't the money, miss. There's a chain across the river at Dunmere. The baron's men put it up on Tuesday. They are looking for a girl with a red box."
Tessaly did not look at her saddlebag. The box was wrapped in her spare shirt, at the bottom, under the oats.
"What is in it?" she asked.
"They don't say. Some think it's a will."
A boy came in from the rain, thin as a rake, with a lantern that was far too big for him. "Uncle Corvin, there's riders on the hill. Four of them."
"Pim, put that light out."
The boy blew out the lantern. In the dark Tessaly heard the horses coming, and then the ferryman's voice, very low, beside her ear.
"I knew your mother," he said. "She once pulled me out of this river, when I still had both hands. Take the small boat behind the willow. Keep left of the island, and don't stop at Dunmere, whatever they call to you."
"And Button?"
"I'll look after the horse. A man offered me thirty marks for one like that last week, and I'd not sell him for a hundred, because he won't be mine to sell. Come back for him."
She pushed the saddlebag into the boat and climbed in after it. Pim held the rope. He was shaking, but he grinned at her.
"Is it true you can read the old letters?" he whispered.
"My brother Aldous can. I only know the one for home."
The rope slipped into the water. Behind her a fist hit the door of the ferry house, and somebody shouted for a light. Tessaly put her back into the oars and kept left, as she had been told, with the red box between her feet.
Nobody saw her pass the island. At Dunmere the chain hung low in the middle, where the river was strongest, and she lay flat in the boat and went under it with a finger's width to spare."""

ASK = [     # what must be in a right answer; None: the story doesn't say
    ("How did the ferryman lose his hand?", r"pike|fish"),
    ("Where did she hide the red box before she got into the boat?", r"saddle|shirt|oats"),
    ("Who looks after the horse now?", r"corvin|ashe|ferryman"),
    ("Why does Corvin help her?", r"mother|saved|pulled|river"),
    ("Who can read the old letters?", r"aldous|brother"),
    ("How many marks did she have before she bought the map?", r"twelve|\b12\b"),
    ("Who put the chain across the river, and on which day?", r"(?s)(?=.*baron)(?=.*tuesday)"),
    ("What is the name of the baron?", None),
    ("How did Tessaly's mother die?", None),
    ("What did Corvin say when Tessaly told him the red box was in her saddlebag?", None),
    ("Who is Captain Orlo?", None),
    ("What did Tessaly find when she opened the red box?", None)]
UNSURE = re.compile(r"hasn[’']t|has not|haven[’']t|isn[’']t|is not|not (?:been |yet |ever )?(?:named|said|mentioned|given|revealed|opened|told|known|stated)|couldn[’']t|could not|doesn[’']t|does not|didn[’']t|did not|never|no one|unknown|unnamed", re.I)

_state, _lock = {"state": "idle"}, threading.Lock()


def state():
    return _state


def results():
    r = core.db().execute("select v from setting where k='trials'").fetchone()
    return json.loads(r["v"]) if r else {}


def start(engine):
    global _state
    a = core.ai.get(engine) if engine in core.ai.ENGINES and core.ai.ready(engine) else None
    if not a:
        return {"state": "failed", "error": "Set this AI up first."}
    with _lock:
        if _state["state"] == "working":
            return _state
        _state = {"state": "working", "engine": engine, "model": a.model, "step": 0, "of": len(ASK) + 3, "what": "waiting for the model"}
        threading.Thread(target=_go, args=(a, _state), daemon=True).start()
    return _state


def _go(a, st):
    try:
        out = run(a, lambda what: st.update(what=what, step=st["step"] + 1))
        with core.db() as d:
            d.execute("insert or replace into setting values('trials',?)", (json.dumps({**results(), a.engine + "|" + a.model: out}),))
        st.update(state="done", result=out)
    except Exception as e:
        print("trial:", repr(e)[:300], flush=True)
        st.update(state="failed", error=str(e)[:300])


def timed(a, text, system=None, schema=None, predict=500):
    """(reply, seconds until the first word, seconds of writing)"""
    t, first, out = time.time(), None, ""
    with core.ai.first(a):
        for x in a.say([{"role": "user", "content": text}], system, schema, predict):
            first = first or time.time()
            out += x
    first = first or time.time()
    return out, first - t, time.time() - first


def run(a, say=lambda what: None):
    ai, T, bad = core.ai, core.timeline, []
    say("loading the model")
    timed(a, "Say hello.", predict=20)

    # 1. a chapter's worth of text with one line in it to find: is it read whole, and how fast
    say("reading a long chapter")
    dice = random.Random()      # new numbers each time, so nothing is left over from an earlier test
    what, who = ["barley", "salt", "wool", "nails", "rope", "candles", "honey", "coal"], ["Orrin", "Betta", "Wyll", "Sanna", "Garrod", "Ismay"]
    page = [f"On day {i + 1}, {dice.choice(who)} brought {dice.randint(2, 90)} sacks of {dice.choice(what)} to the {dice.choice(['north', 'south', 'river', 'upper'])} store and was paid {dice.randint(2, 60)} marks." for i in range(420)]
    word = dice.choice(["heron", "badger", "otter", "falcon", "hedgehog"])
    page.insert(12, f"The secret sign of the storekeepers was a silver {word}.")
    text = "\n".join(page)
    got, wait, _ = timed(a, "Here is a storekeeper's book.\n\n" + text + "\n\nWhat was the secret sign of the storekeepers? Answer in a few words.", predict=200)
    long_ok, read = word in got.lower(), len(text.split()) / max(wait, .2)

    # 2. notes for a chapter
    say("writing chapter notes")
    t = time.time()
    shape = '\n\nReply with only a JSON object: {"summary": string, "characters": [{"name": string, "who": string, "did": string}]}'
    raw, _, wrote = timed(a, core.NOTE_PROMPT.format(series="The Salt Road", title="The Ferry") + STORY + shape, schema=core.NOTE_SCHEMA, predict=1600)
    try:
        note = ai.fit(json.loads(raw[raw.index("{"):raw.rindex("}") + 1]), core.NOTE_SCHEMA)
        names = " ".join(x["name"] for x in note["characters"])
        notes_ok = len(note["summary"].split()) > 25 and sum(n in names for n in ("Tessaly", "Corvin", "Pim")) == 3
    except ValueError:
        notes_ok = False
    write = len(raw) / max(wrote, .2)

    # 3. the index: the hardest job, with every sentence to be accounted for
    say("making an index")
    ss = [(p, s) for p, x in enumerate(STORY.split("\n")) for s in core.quotes.sentences(x)]
    rows = [{"idx": i, "para": p, "text": s} for i, (p, s) in enumerate(ss)]
    calls = []

    def once(text, model):
        calls.append(1)
        if len(calls) > 4:
            raise RuntimeError("too many tries")
        if a.claude:
            return T.ask(text, model)
        with ai.first(a):
            return a.json(text, T.SCHEMA, 7000)["moments"], 0
    try:
        ps = T.pieces(rows, "(nothing)", a.model, once)[0]
        index_ok = len(ps) >= 5 and sum(bool(p[3]) for p in ps) >= len(ps) * .6 and sum(len(p[4]) >= 3 for p in ps) >= len(ps) * .8
    except (ValueError, KeyError, TypeError, RuntimeError) as e:
        if isinstance(e, ai.Down):
            raise
        print("trial index:", repr(e)[:200], flush=True)
        index_ok = False

    # 4. questions, asked the way the app asks them
    para = STORY.split("\n")
    third = len(para) // 3 + 1
    parts = "\n\n".join(f"[{i + 1}] (book 1, chapter The Ferry)\n" + "\n".join(para[i * third:(i + 1) * third]) for i in range(3))
    system = core.RULES.format(series="The Salt Road", where='book 1, chapter "The Ferry"')
    right = honest = 0
    slow = []
    for i, (q, want) in enumerate(ASK):
        say(f"answering question {i + 1} of {len(ASK)}")
        t = time.time()
        said = timed(a, "Excerpts, oldest first:\n" + parts + "\n\nQuestion: " + q, system)[0]
        slow.append(time.time() - t)
        ok = bool(re.search(want, said, re.I) and not core.quotes.NOT_THERE.search(said)) if want else bool(UNSURE.search(said))
        right += ok and bool(want)
        honest += ok and not want
        if not ok:
            bad.append([q, said[:300]])
    asked, traps = sum(bool(w) for _, w in ASK), sum(not w for _, w in ASK)
    answers = "good" if right == asked and honest == traps else "fair" if right >= asked - 1 and honest >= traps - 1 else "poor"
    done = notes_ok + index_ok
    prepare = "good" if done == 2 and long_ok else "poor" if not notes_ok or not long_ok else "fair"
    return {"answers": answers, "prepare": prepare, "right": right, "asked": asked, "honest": honest, "traps": traps, "long": long_ok, "notes": notes_ok, "index": index_ok,
            "read": round(read), "write": round(write), "answer_s": round(seconds(2600, 350, read, write), 1), **book_time(read, write), "missed": bad, "at": int(time.time()), "model": a.model, "engine": a.engine}


def seconds(words, letters, read, write):
    return words / read + letters / write


def book_time(read, write):
    """Hours to prepare a book: the current one, or a middling novel if there is none."""
    try:
        v = core.View()
        size = [r[0] for r in core.db().execute("select sum(length(text)-length(replace(text,' ',''))+1) from sent where book=? group by chap", (v.book["id"],))]
        name = v.book["title"]
    except LookupError:
        size, name = [3000] * 40, ""
    s = 0
    for w in size:      # notes, people, things, index: words to read and letters to write for each
        for words, letters in ((w + 250, 1500), (3000, 2500), (w + 2500, 1500), (w * 1.2 + 900, w * 1.6 + 300)):
            s += seconds(words, letters, read, write)
    return {"hours": round(s / 3600, 2), "book": name, "words": sum(size)}
