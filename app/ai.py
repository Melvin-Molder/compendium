"""The AIs Compendium can use: Ollama, Claude, or any server that speaks OpenAI's chat format (LM Studio, llama.cpp, most cloud providers).

One is picked for answering questions and one for preparing books; either can be "none". The rest of the app asks for an AI here and uses its say()."""
import contextlib, json, os, re, threading, time, urllib.error, urllib.parse, urllib.request

core = None         # server.py puts itself here
OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
CONTEXT = int(os.environ.get("LOCAL_CONTEXT", "32768"))      # tokens a local model may read at once: a long chapter needs about 25,000
CLAUDE = {"claude-sonnet-5-6": "Claude Sonnet 5.6", "claude-opus-5-6": "Claude Opus 5.6", "claude-haiku-5-5": "Claude Haiku 5.5"}
ENGINES = ("local", "claude", "other", "none")
LOAD_WAIT = 600     # seconds a local model may take before its first word: a cold start reads 5 to 25 GB from disk


class Down(RuntimeError):
    """The AI can't be reached or won't work now (no credit, too busy, wrong key). Trying the same thing again later makes sense."""


def keyfile(engine):
    return os.path.join(os.path.dirname(core.DB), {"claude": "anthropic.key", "other": "other.key"}[engine])


def key(engine):
    try:
        with open(keyfile(engine)) as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""


def save_key(engine, k):
    """An empty key removes it."""
    if not k:
        with contextlib.suppress(FileNotFoundError):
            os.remove(keyfile(engine))
        return
    with os.fdopen(os.open(keyfile(engine), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(k)


# ---------------------------------------------------------------- which one

class AI:
    def __init__(self, engine, model):
        self.engine, self.model = engine, model
        self.claude = engine == "claude"
        self.local = engine == "local"

    def say(self, messages, system=None, schema=None, predict=500, stop=None, **more):
        """think=True lets a model that can reason do so first: slower, and more often right (Qwen 16 of 16 test questions, 12 without). Claude decides that itself.
        The reply, piece by piece. With a schema the reply is JSON. `stop` is looked at between pieces and ends it with InterruptedError."""
        if self.claude:
            more.pop("think", None)
        f = {"local": ollama, "claude": claude, "other": other}[self.engine]
        for t in f(self.model, messages, system, schema, predict, **more):
            if stop and stop():
                raise InterruptedError
            yield t

    def json(self, text, schema, predict, stop=None):
        t = "".join(self.say([{"role": "user", "content": text}], schema=schema, predict=predict, stop=stop))
        try:
            return fit(json.loads(t[t.index("{"):t.rindex("}") + 1]), schema)
        except ValueError as e:
            raise ValueError(f"{self.model} sent a reply that can't be used ({len(t)} characters): {str(e)[:80]}")


def fit(o, schema):
    """Not every server keeps to the schema. Lists lose the items that miss something, and a reply without its main parts is no reply."""
    for k in schema["required"]:
        if not isinstance(o.get(k), {"array": list, "string": str}.get(schema["properties"][k]["type"], object)):
            raise ValueError(f"no {k}")
        item = schema["properties"][k].get("items", {})
        if item.get("type") == "object":
            for x in o[k]:
                if isinstance(x, dict) and "id" in item["properties"]:
                    x.setdefault("id", None)
            o[k] = [x for x in o[k] if isinstance(x, dict) and all(n in x and isinstance(x[n], {"string": str, "array": list, "integer": int}.get(item["properties"][n].get("type") if isinstance(item["properties"][n].get("type"), str) else "", object)) for n in item["required"])]
    return o


def ready(engine):
    return {"local": bool(local_models()), "claude": bool(key("claude")), "other": bool(core.settings()["other_url"] and core.settings()["other_model"]), "none": True}[engine]


def get(engine):
    s = core.settings()
    return None if engine == "none" else AI(engine, s[{"local": "local_model", "claude": "claude_model", "other": "other_model"}[engine]])


def for_questions(engine=None):
    """None means: no AI, search the text instead."""
    return get(engine if engine in ENGINES else core.settings()["engine"])


def for_books():
    """The AI that prepares books. Without a key Claude's place is taken by the local AI."""
    e = core.settings()["prep"]
    if e == "claude" and not key("claude"):
        e = "local" if local_models() else "none"
    return get(e)


def spare(a):
    """Who does a chapter's work when the picked AI can't, or None."""
    return a if not a.claude else get("local") if local_models() else None


# ---------------------------------------------------------------- models

_seen = {}
_plain = set()      # local models that can't think first


def _list(name, ask):
    """A server's models, asked once a minute. A server that doesn't answer isn't asked again for that long either: the page waits for this."""
    t, v = _seen.get(name, (0, []))
    if time.time() - t > 60:
        try:
            v = ask()
        except Exception as e:
            print("models:", name.split("|")[0], repr(e)[:150], flush=True)
            v = []
        _seen[name] = (time.time(), v)
    return v


def local_models():
    """Chat models installed in Ollama, smallest first."""
    def ask():
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=4) as r:
            return [{"id": m["name"], "gb": round(m["size"] / 1e9, 1)} for m in sorted(json.load(r)["models"], key=lambda m: m["size"]) if "embed" not in m["name"]]
    return _list("local", ask)


def other_models():
    s = core.settings()
    if not s["other_url"]:
        return []
    def ask():
        with urllib.request.urlopen(urllib.request.Request(s["other_url"] + "/models", headers=_auth()), timeout=6) as r:
            return sorted(str(m["id"]) for m in json.load(r)["data"])[:300]
    return _list("other|" + s["other_url"] + "|" + str(hash(key("other"))), ask)


def clean_url(u):
    """The address as it's needed here, or ValueError. "http://host:1234" and ".../v1/chat/completions" both become ".../v1"."""
    u = u.strip().rstrip("/")
    if not u:
        return ""
    p = urllib.parse.urlparse(u)
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.query or p.fragment:
        raise ValueError("The address must look like http://192.168.1.20:1234/v1")
    u = re.sub(r"/(chat/completions|models)$", "", u)
    return u if urllib.parse.urlparse(u).path else u + "/v1"


# ---------------------------------------------------------------- one at a time

_asked, _n = threading.Event(), threading.Lock()
_count = 0
_turn = threading.Lock()
waiting = _asked.is_set         # a question is waiting: background work steps aside


@contextlib.contextmanager
def first(a):
    """A question goes before the background work, and two questions don't share a local model."""
    global _count
    if a.claude:
        yield
        return
    with _n:
        _count += 1
        _asked.set()
    try:
        with _turn:
            yield
    finally:
        with _n:
            _count -= 1
            if not _count:
                _asked.clear()


# ---------------------------------------------------------------- the three ways to ask

def _open(q, who, timeout):
    try:
        return urllib.request.urlopen(q, timeout=timeout)
    except urllib.error.HTTPError as e:
        t = e.read(4000).decode("utf8", "replace")
        try:
            m = json.loads(t)["error"]
            m = m["message"] if isinstance(m, dict) else str(m)
        except Exception:
            m = f"HTTP {e.code}"
        x = Down(f"{who}: {m}")
        x.code = e.code
        raise x
    except OSError as e:
        raise Down(f"{who} isn't answering ({getattr(e, 'reason', e)})")


def ollama(model, messages, system=None, schema=None, predict=500, think=False):
    think = think and model not in _plain
    body = {"model": model, "stream": True, "think": think, "options": {"num_predict": predict + 3000 if think else predict, "temperature": 0.3, "num_ctx": CONTEXT},
            "messages": ([{"role": "system", "content": system}] if system else []) + messages, **({"format": schema} if schema else {})}
    ask = lambda: _open(urllib.request.Request(OLLAMA + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}), "Ollama", LOAD_WAIT)
    try:
        r = ask()
    except Down as e:
        if not think or "think" not in str(e):
            raise
        _plain.add(model)
        body["think"] = False
        r = ask()
    with r:
        for line in r:
            d = json.loads(line)
            if d.get("error"):
                raise Down("Ollama: " + d["error"])
            if d.get("message", {}).get("content"):
                yield d["message"]["content"]


def warm():
    """Load the local model when the page opens, so the first answer isn't slow."""
    try:
        q = urllib.request.Request(OLLAMA + "/api/generate", json.dumps({"model": get("local").model, "options": {"num_ctx": CONTEXT}}).encode(), {"Content-Type": "application/json"})
        urllib.request.urlopen(q, timeout=LOAD_WAIT).read()
    except Exception as e:
        print("warm:", repr(e), flush=True)


def _events(r):
    for line in r:
        if line.startswith(b"data:") and line[5:].strip() not in (b"", b"[DONE]"):
            yield json.loads(line[5:])


def claude(model, messages, system=None, schema=None, predict=6000, effort="low", whole=False):
    """Claude gets no schema: the prompts that need JSON say what it looks like. whole: a reply that is cut off is an error.
    What it thinks first counts towards the limit too, so that is set wide; only what is used is paid for."""
    body = {"model": model, "max_tokens": max(predict, 6000), "stream": True, **({"system": system} if system else {}), "messages": messages, "output_config": {"effort": effort}}
    q = urllib.request.Request("https://api.anthropic.com/v1/messages", json.dumps(body).encode(),
                               {"Content-Type": "application/json", "x-api-key": key("claude"), "anthropic-version": "2023-06-01"})
    with _open(q, "Claude", 240) as r:
        for d in _events(r):
            if d["type"] == "content_block_delta" and d["delta"]["type"] == "text_delta":
                yield d["delta"]["text"]
            elif d["type"] == "message_delta" and d["delta"].get("stop_reason") == "refusal":
                yield "\n\nClaude declined to answer this one."
            elif whole and d["type"] == "message_delta" and d["delta"].get("stop_reason") == "max_tokens":
                raise ValueError("the reply was cut off")
            elif d["type"] == "error":
                raise Down("Claude: " + d["error"].get("message", "error"))


def _auth():
    return {"Content-Type": "application/json", "User-Agent": "Compendium", **({"Authorization": "Bearer " + key("other")} if key("other") else {})}


# Servers differ in what they accept. What one refuses is left out from then on.
_odd = {}
EXTRA = {"temperature": 0.3, "reasoning_effort": "none", "chat_template_kwargs": {"enable_thinking": False}}


def other(model, messages, system=None, schema=None, predict=500, think=False):
    url = core.settings()["other_url"]
    odd = _odd.setdefault((url, model), set())
    while True:
        words = list(messages)
        body = {"model": model, "stream": True, **{k: v for k, v in EXTRA.items() if k not in odd and not (think and k != "temperature")},
                "max_completion_tokens" if "max_tokens" in odd else "max_tokens": predict + 4000}     # room for a model that thinks before it answers
        if schema and "response_format" not in odd:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "reply", "schema": schema}}
        elif schema:
            words[-1] = {**words[-1], "content": words[-1]["content"] + "\n\nReply with only a JSON object that fits this schema:\n" + json.dumps(schema)}
        body["messages"] = ([{"role": "system", "content": system}] if system else []) + words
        try:
            r = _open(urllib.request.Request(url + "/chat/completions", json.dumps(body).encode(), _auth()), "The AI server", LOAD_WAIT)
            break
        except Down as e:
            if getattr(e, "code", 0) not in (400, 422):
                raise
            left = {k for k in (*EXTRA, "max_tokens", "response_format") if k in body}
            no = {k for k in left if k in str(e)} or ({"response_format"} & left if "schema" in str(e) else None) or {k for k in EXTRA if k in left}
            if not no:
                raise
            print("ai server:", model, "doesn't take", ", ".join(sorted(no)), flush=True)
            odd |= no
    with r:
        yield from unthink(_words(r))


def _words(r):
    for d in _events(r):
        if d.get("error"):
            e = d["error"]
            raise Down("The AI server: " + str(e.get("message", e) if isinstance(e, dict) else e))
        for c in d.get("choices") or []:
            if (c.get("delta") or {}).get("content"):
                yield c["delta"]["content"]


def unthink(words):
    """Some servers send a model's thinking along as <think>...</think> at the start. It isn't part of the answer."""
    buf, state = "", "start"
    for t in words:
        if state == "go":
            yield t
            continue
        buf += t
        if state == "start":
            s = buf.lstrip()
            if s.startswith("<think>"):
                state = "think"
            elif not "<think>".startswith(s):
                state = "go"
                yield buf
        if state == "think" and "</think>" in buf:
            state, rest = "go", buf.split("</think>", 1)[1].lstrip()
            if rest:
                yield rest
    if state == "start" and buf.strip():
        yield buf
