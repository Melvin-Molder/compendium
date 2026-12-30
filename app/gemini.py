"""Compendium for Gemini: a small MCP server on its own port, so the website (which has its own login, or none) is never reachable through it.

Every request needs a Pocket ID access token made for this connection and for one person. Answers come from View(), so the
spoiler limit is the same as on the site. Standard library only."""
import base64, hashlib, hmac, json, os, re, threading, time, traceback, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import sheet

URL = os.environ.get("MCP_URL", "")
ISSUER = os.environ.get("OIDC_ISSUER", "")
CLIENT = os.environ.get("MCP_CLIENT_ID", "")
USER = os.environ.get("MCP_USER_ID", "")
META = "/.well-known/oauth-protected-resource"
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
core = None                             # server.py, set by start()
busy = threading.BoundedSemaphore(3)    # questions that cost money, at once

INSTRUCTIONS = """Spoiler-safe companion for the audiobook series the user is listening to right now. It knows exactly where they are in the book and only holds what they have already heard.
It is the only allowed source about this series: its people, places, magic, plot, levels and skills. The user is partway through, so anything from your own knowledge or from the web could spoil the story.
Speech recognition often mangles fantasy names; pass them on as heard, the server corrects them. Say the answer in your own voice, briefly, and add nothing to it."""
KEEP = "\n\n(Tell the user only this. Do not add anything you know about the series from elsewhere: it could be a spoiler.)"

READ = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def tool(name, title, description, props=None, required=()):
    return {"name": name, "title": title, "description": description, "annotations": {"title": title, **READ},
            "inputSchema": {"type": "object", "properties": props or {}, "required": list(required), "additionalProperties": False}}


TOOLS = [
    tool("look_up_name", "Look up a name", "Say who or what something in the audiobook is: a person, monster, place, group, item or term. Use this for \"who is ...\", \"what is ...\" and \"remind me about ...\" when the user gives a name. It answers at once. For questions without a name, use ask_about_book.",
         {"name": {"type": "string", "description": "The name as the user said it, even if it looks misspelled. Only the name, not the whole question."}}, ["name"]),
    tool("ask_about_book", "Ask about the book", "Answer any other question about the audiobook the user is listening to: what happened, why, when, how something works, or who someone is when the user can't name them (\"who did they just meet?\"). Takes a few seconds.",
         {"question": {"type": "string", "description": "The user's full question as a sentence that makes sense by itself. Replace words like 'he' or 'that' with the name from earlier in the chat."}}, ["question"]),
    tool("catch_me_up", "Catch me up", "Retell the recent story up to where the user stopped listening. Use this for \"catch me up\", \"where was I\" and \"what just happened\". Takes a few seconds.",
         {"stretch": {"type": "string", "enum": ["recent_chapters", "last_15_minutes"], "description": "last_15_minutes for what just happened, recent_chapters for a longer recap. Use recent_chapters if the user doesn't say."}}),
    tool("get_character_sheet", "Character sheet", "Get the main character's current classes, levels, stats and skills. Use this for questions about numbers: level, stats, skill levels, or what a skill does.",
         {"skill": {"type": "string", "description": "A skill name, to get its description and level. Leave out for the whole sheet."}}),
]


# ---------------------------------------------------------------- login

_keys, _at, _lock = {}, 0.0, threading.Lock()
SHA256 = bytes.fromhex("3031300d060960864801650304020105000420")


def b64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def key(kid):
    """Pocket ID's public signing key; looked up again at most once a minute when unknown."""
    global _keys, _at
    with _lock:
        age = time.time() - _at
        if age > 3600 or (kid not in _keys and age > 60):
            _at = time.time()
            try:
                with urllib.request.urlopen(ISSUER + "/.well-known/jwks.json", timeout=10) as r:
                    _keys = {k["kid"]: (int.from_bytes(b64(k["n"]), "big"), int.from_bytes(b64(k["e"]), "big")) for k in json.load(r)["keys"] if k.get("kty") == "RSA"}
            except Exception as e:
                print("mcp: signing keys:", repr(e), flush=True)
        return _keys.get(kid)


def allowed(auth, now=None):
    """None if the token is good, else the reason it isn't."""
    try:
        if not (CLIENT and USER):
            return "not set up"
        if not auth or not auth.startswith("Bearer "):
            return "no token"
        h, p, s = auth[7:].strip().split(".")
        head, sig = json.loads(b64(h)), b64(s)
        # RS256 access tokens only: an ID token or another algorithm is refused
        if head.get("alg") != "RS256" or str(head.get("typ", "")).lower() not in ("at+jwt", "application/at+jwt"):
            return "wrong kind of token"
        k = key(head.get("kid"))
        if not k:
            return "unknown key"
        n, e = k
        size = (n.bit_length() + 7) // 8
        if len(sig) != size or int.from_bytes(sig, "big") >= n:
            return "bad signature"
        tail = SHA256 + hashlib.sha256(f"{h}.{p}".encode()).digest()
        want = b"\0\1" + b"\xff" * (size - len(tail) - 3) + b"\0" + tail
        if not hmac.compare_digest(pow(int.from_bytes(sig, "big"), e, n).to_bytes(size, "big"), want):
            return "bad signature"
        c, now = json.loads(b64(p)), now or time.time()
        aud = c.get("aud") if isinstance(c.get("aud"), list) else [c.get("aud")]
        if c.get("iss") != ISSUER:
            return "wrong issuer"
        if not {URL + "/mcp", CLIENT} & set(aud) or c.get("client_id") != CLIENT:
            return "made for another app"
        if c.get("sub") != USER:
            return "wrong person"
        if not isinstance(c.get("exp"), (int, float)) or c["exp"] < now or (c.get("nbf") or 0) > now + 60:
            return "expired"
        return None
    except Exception:
        return "unreadable token"


# ---------------------------------------------------------------- tools

def spoken(t):
    t = re.sub(r"\s*\[\d+(?:\s*,\s*\d+)*\]", "", t)
    return re.sub(r"[*_#`]+", "", t).strip()


def ask(v, q, mode=None):
    if not busy.acquire(timeout=20):
        return "Compendium is still busy with other questions. Try again in a moment."
    try:
        a = core.ai.for_questions()
        if not a:       # the assistant reads the lines itself
            if mode:
                return "\n\n".join(f"{c['title']}: {n['summary']}" for c, n in v.notes()[-3:]) or "There is no AI set up to retell it, and no summaries were made."
            src, found = core.quotes.search(v, q, core.terms(v, q)[0])
            return "Lines from the book that may answer it:\n" + "\n".join(f"- {x['text']}" for x in found) if found else "Nothing about that in the part they have read."
        system, msgs, _, _ = core.build(v, q[:1000], mode, [], a.claude)
        system += "\n- Your answer is read aloud, so leave out the numbers in brackets, lists and formatting" + ("." if mode else ", and keep it to 1 to 4 short sentences.")
        with core.ai.first(a):
            return spoken("".join(a.say(msgs, system)))
    finally:
        busy.release()


def look_up(v, name):
    name = " ".join(name.split())[:80]
    _, fixed = core.terms(v, name)
    said = " ".join(fixed.get(w, w) for w in re.sub(r"[’']s\b", "", name).split())
    low = re.sub(r"^(the|a|an) ", "", said.lower())
    every = [*v.bios().values(), *v.bios("thing").values()]
    names = lambda b: [re.sub(r"^(the|a|an) ", "", x.lower()) for x in [b["name"], *b["aka"]]]
    hit = [b for b in every if low in names(b)] or [b for b in every if any(low in x.split() for x in names(b))]
    if not low or not hit:
        return ask(v, f"Who or what is {said}?") if low else "Which name?"
    hit.sort(key=lambda b: -len(b["log"]))
    return "\n\n".join(f"{b['name']}: {b['who'].rstrip('.')}. {b['bio']}" for b in hit[:2])


def character(v, skill=""):
    if v.book["series"] not in sheet.HERO:
        return "There is no character sheet for this series."
    sh = core.get_sheet(v)
    hit, low = [], skill.lower().strip()
    if low:
        import difflib
        every = {s["name"].lower(): s for s in sh["skills"] + sh["gone"]}
        near = [n for n in every if low in n] or difflib.get_close_matches(low, every, 2, 0.6)
        hit = [every[n] for n in near[:3]]
        if not hit:
            return ask(v, f"What is the skill {skill[:80]} and what does it do?")
    t = core.sheet_text(sh, hit)
    if sh.get("points_since"):
        t += f"\n- The stats are from the last time the book read them out; {sh['points_since']} {'free' if sh.get('style') else 'stat'} points were earned since."
    return t


def call(name, a):
    v = core.View()
    if name == "look_up_name":
        t = look_up(v, str(a.get("name", "")))
    elif name == "ask_about_book":
        t = ask(v, str(a.get("question", "")))
    elif name == "catch_me_up":
        t = ask(v, "", "last15" if a.get("stretch") == "last_15_minutes" else "catchup")
    else:
        t = character(v, str(a.get("skill") or ""))
    return (t or "Compendium has no answer to that.") + KEEP


def now_reading():
    """Names the book and its hero, so the assistant knows which questions belong here without being told "ask Compendium"."""
    try:
        v = core.View()
        hero = " ".join(x for x in sheet.HERO.get(v.book["series"], ())[1:2])
        return f'The user is listening to "{v.book["series"]}", book {v.book["pos"]:g}' + (f", about {hero}" if hero else "") + ". "
    except Exception:
        return ""


def reply(m):
    """One JSON-RPC message in, one out (None for notifications)."""
    if not isinstance(m, dict) or m.get("jsonrpc") != "2.0" or not isinstance(m.get("method"), str):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
    if "id" not in m:
        return None
    ok = lambda r: {"jsonrpc": "2.0", "id": m["id"], "result": r}
    bad = lambda c, t: {"jsonrpc": "2.0", "id": m["id"], "error": {"code": c, "message": t}}
    p = m.get("params") if isinstance(m.get("params"), dict) else {}
    if m["method"] == "initialize":
        v = p.get("protocolVersion")
        return ok({"protocolVersion": v if v in VERSIONS else VERSIONS[0], "capabilities": {"tools": {"listChanged": False}},
                   "serverInfo": {"name": "compendium", "title": "Compendium", "version": "1.0.0"}, "instructions": now_reading() + INSTRUCTIONS + "\nUse it for every question about a story, its characters, monsters, magic, skills or levels, and for \"catch me up\" or \"where was I\", even when the user doesn't name Compendium or the book."})
    if m["method"] == "ping":
        return ok({})
    if m["method"] == "tools/list":
        about = now_reading()
        return ok({"tools": [{**t, "description": about + t["description"]} for t in TOOLS]})
    if m["method"] != "tools/call":
        return bad(-32601, "Method not found")
    t = next((t for t in TOOLS if t["name"] == p.get("name")), None)
    a = p.get("arguments") if isinstance(p.get("arguments"), dict) else {}
    if not t or any(not str(a.get(k) or "").strip() for k in t["inputSchema"]["required"]):
        return bad(-32602, "Unknown tool or missing argument")
    t0 = time.time()
    try:
        text, err = call(t["name"], a), False
    except Exception:
        traceback.print_exc()
        text, err = "Compendium couldn't answer just now. Suggest trying again; do not answer from your own knowledge.", True
    print(f"mcp: {t['name']} {json.dumps(a, ensure_ascii=False)[:200]} {time.time() - t0:.1f}s{' FAILED' if err else ''}", flush=True)
    return ok({"content": [{"type": "text", "text": text}], "isError": err})


class M(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60
    server_version, sys_version = "compendium", ""

    def log_message(self, *a):
        pass

    def send(self, code, body=None, extra=()):
        body = b"" if body is None else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, x in extra:
            self.send_header(k, x)
        if code >= 400:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in (META, META + "/mcp"):
            return self.send(200, {"resource": URL + "/mcp", "resource_name": "Compendium", "authorization_servers": [ISSUER], "scopes_supported": ["offline_access"], "bearer_methods_supported": ["header"]})
        if path == "/healthz":
            return self.send(200, {"ok": bool(CLIENT and USER)})
        self.send(405 if path == "/mcp" else 404, {"error": "not found"}, [("Allow", "POST")] if path == "/mcp" else [])

    def do_POST(self):
        try:
            if self.path.split("?")[0] != "/mcp":
                return self.send(404, {"error": "not found"})
            why = allowed(self.headers.get("Authorization"))
            if why:
                print("mcp: refused,", why, flush=True)
                more = "" if why == "no token" else ', error="invalid_token"'
                return self.send(401, {"error": "unauthorized"}, [("WWW-Authenticate", f'Bearer resource_metadata="{URL}{META}/mcp", scope="offline_access"{more}')])
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n <= 65536:
                return self.send(413 if n > 0 else 400, {"error": "bad request"})
            try:
                m = json.loads(self.rfile.read(n))
            except ValueError:
                return self.send(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            if isinstance(m, list):
                r = [x for x in map(reply, m[:10]) if x]
            else:
                r = reply(m)
            self.send(200 if r else 202, r or None)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True


def start(server_module, port=8201):
    global core
    core = server_module
    threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", port), M).serve_forever, daemon=True).start()
