"""What happens when an AI is missing, refuses or talks nonsense. Run with an empty data folder and no AI around: python failing.py <code dir>. Nothing is sent anywhere."""
import json, sys
sys.path.insert(0, sys.argv[1])
import server as s
ai, bad = s.ai, 0
s.ingest.opened().close()
def is_(what, got, want):
    global bad
    ok = got == want; bad += not ok; print("ok  " if ok else "BAD ", what, "" if ok else f"{got!r}, not {want!r}")
def put(**k):
    with s.db() as d: d.executemany("insert or replace into setting values(?,?)", [(a, json.dumps(b)) for a, b in k.items()])
shape = {"type": "object", "required": ["things"], "properties": {"things": {"type": "array", "items": {"type": "object", "required": ["id", "name"], "properties": {"id": {}, "name": {"type": "string"}}}}}}
def tries(a, claude, n=4, chapter=0, **k):
    out = []
    for _ in range(n):
        try: out.append(s.work(a, "job" + repr((a.engine, k, claude.__name__, chapter)), shape, 10, "x", claude, **k)[0])
        except Exception as e: out.append(type(e).__name__)
    return out
def down(): raise ai.Down("no credit")
def broken(): raise ValueError("not JSON")
is_("nothing set, no AI around: search only", (s.settings()["engine"], s.settings()["prep"]), ("none", "none"))
is_("no AI: nothing to prepare", (ai.for_questions(), ai.for_books(), s.next_chapter()), (None, None, None))
put(engine="local"); is_("the one old setting still does both", s.settings()["prep"], "local")
put(engine="claude", prep="claude"); is_("Claude without a key and no Ollama prepares nothing", ai.for_books(), None)
ai.save_key("claude", "x"); a = ai.for_books(); is_("with a key it does", a.model, "claude-sonnet-5-6")
is_("no credit, no Ollama: wait and try again, never give up", tries(a, down), ["Down"] * 4)
is_("broken replies, no Ollama: give up after three", tries(a, broken), ["ValueError", "ValueError", {}, {}])
is_("a note that is there already stays", tries(a, broken, 1, alone=True), [{}])
ai.local_models = lambda: [{"id": "m", "gb": 1}]; ai.ollama = lambda *x, **k: iter(['{"things": [{"name": "a"}, {"id": 1}, 5]}'])
is_("Claude fails, Ollama takes over, and broken items are left out", tries(a, down, 1), [{"things": [{"name": "a", "id": None}]}])
def full(*x, **k): raise ai.Down("Ollama: the prompt is longer than the context length")
ai.ollama = full
is_("broken replies and too long for Ollama: give up after three, and only this chapter waits", tries(a, broken, chapter=1), ["ValueError", "ValueError", {}, {}])
is_("no credit and too long for Ollama: wait, never give up", tries(a, down, chapter=2), ["Down"] * 4)
ev = lambda why: [{"type": "content_block_delta", "delta": {"type": "text_delta", "text": '{"things": [{"id": 1}'}}, {"type": "message_delta", "delta": {"stop_reason": why}}]
import contextlib
sent, ai._open = [], lambda q, *x: sent.append(json.loads(q.data)) or contextlib.nullcontext()
def cut(why, **k):
    ai._events = lambda r: iter(ev(why))
    try: return "".join(ai.claude("m", [], **k))
    except ValueError as e: return str(e)
is_("a reply that was cut off: an error for a chapter, not for an answer", [cut("max_tokens", whole=True), cut("max_tokens"), cut("end_turn", whole=True)], ["the reply was cut off", '{"things": [{"id": 1}', '{"things": [{"id": 1}'])
sent.clear()
try: s.ask_json("x", ["m", "n"])
except ValueError: pass
is_("room to think first, for every model tried", [(x["model"], x["max_tokens"]) for x in sent], [("m", 24000), ("n", 24000)])
def last(why):
    left = list(why)
    def f(*x, **k): raise {"broken": ValueError("x"), "down": ai.Down("y")}[left.pop(0)]
    ai.claude = f
    try: s.ask_json("x", list(why))
    except Exception as e: return type(e).__name__
is_("broken, then nobody there: counts; nobody there at all: doesn't", [last(["broken", "down"]), last(["down", "broken"]), last(["down", "down"])], ["ValueError", "ValueError", "Down"])
put(engine="none", prep="local"); is_("search for questions, local for books", (ai.for_questions(), ai.for_books().engine), (None, "local"))
T = s.tidy; is_("the cleanup leaves Claude's people alone", [T.wanted(ai.AI("local", "m"), x) for x in ("claude-haiku-5-5", None, "m")] + [T.wanted(a, "m")], [False, False, True, False])
print("failed:", bad); sys.exit(bool(bad))
