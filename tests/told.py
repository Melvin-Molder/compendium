"""The skill writer's rules, with a made-up book and a pretend local AI: python tests/told.py <app folder>. No network beyond this machine, no real book."""
import json, os, sys, tempfile, threading, time, types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
bad = 0
def ok(what, good, got=""):
    global bad
    bad += not good; print("ok  " if good else "BAD ", what, "" if good else got)

script, seen = [], []       # what the pretend AI says next, and what it was asked
class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, b):
        self.send_response(200); self.end_headers(); self.wfile.write(b)
    def do_GET(self): self.out(json.dumps({"models": [{"name": "toy", "size": 1}]}).encode())
    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); seen.append(d); a = script.pop(0)
        if callable(a): a = a()
        try: self.out(b"".join(json.dumps({"message": m}).encode() + b"\n" for m in (a if isinstance(a, list) else [a])))
        except OSError: pass
srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["OLLAMA_URL"] = f"http://127.0.0.1:{srv.server_port}"
sys.path.insert(0, sys.argv[1])
import ai, told
S = {"ai_skills": True, "local_model": "toy", "claude_model": "c", "prep": "none", "engine": "none"}
core = types.SimpleNamespace(settings=lambda: S, prep={"state": "idle"}, DB=os.path.join(tempfile.mkdtemp(), "x.db")); ai.core = told.core = core
T = ["Mira learned [Ember Step] that night.", "She vanished in a puff of sparks and stood ten paces further on.", "It left her tired, though.",
     "Three upgrades for [Ember Step] hung before her.", "Long Ember: The jump reaches twice as far as before.", "Quiet Ember: The jump makes no sound and leaves no light behind.", "Twin Ember: A second jump can follow at once.",
     "She thought about it all night.", "In the end she picked Twin Ember, and never regretted it.", "The power of the storm was great.", "[Power] was her newest skill, and it hummed.", "Mira used [Ember Step] twice in a row and landed on the roof."]
P = [[1.0, 0, t, i * 10.0, i * 10.0 + 5] for i, t in enumerate(T)]
ok("an upgrade that was only offered is seen as that", told.offered(P, 5) and told.offered(P, 4)); ok("the one that was taken isn't", not told.offered(P, 6)); ok("nor is ordinary text", not told.offered(P, 1))
ok("[Power] in brackets isn't the word power", told.mentions(P, "Power") == [10], told.mentions(P, "Power"))

call = lambda n, **x: {"tool_calls": [{"function": {"name": n, "arguments": x}}]}
pt = lambda say, i, q: {"say": say, "place": i, "quote": q}
say = lambda o: {"content": json.dumps(o)}
good, wish, taken = pt("She jumps ten paces in a puff of sparks.", 1, "stood ten paces further on"), pt("It makes no sound.", 5, "The jump makes no sound"), pt("A second jump can follow at once.", 6, "A second jump can follow at once")
made = pt("It burns enemies.", 2, "burned everyone who stood close to her")
script[:] = [call("read", id=0), call("read", id=3), call("read", id=8), call("read", id=11), call("finish", does=[good, made]), call("finish", does=[good, wish], newest=[taken]), call("finish", does=[good], newest=[taken]),
             say({"clear": True, "missing": ""}), say({"checks": [{"n": 1, "about": "", "why": "", "supported": True}, {"n": 2, "about": "", "why": "", "supported": True}]}), {"content": "She jumps ten paces, twice in a row."}]
d = told.research(P, "Mira Vale", "Mira", "she", "Ember Step", lambda: None)
ask = [m["content"] for m in seen[-4]["messages"] if m["role"] == "tool"]
ok("a made-up quote is sent back", any("not word for word" in a for a in ask), ask); ok("an offered upgrade is sent back", any("only offered" in a for a in ask), ask)
ok("the description and its two points come out", d["text"].startswith("She jumps") and len(d["points"]) == 2, d)
ok("a point shows only after the text it was checked against", d["points"][0]["upto"] == P[3][4], d["points"])
ok("it thinks before it checks the claims", seen[-2]["think"] is True)
script[:] = [call("read", id=0), call("read", id=3), call("read", id=8), call("read", id=11), call("finish", does=[good]), say({"clear": True, "missing": ""}), say({"checks": [{"n": 1, "about": "", "why": "", "supported": False}]})]
ok("nothing proven: no description", told.research(P, "Mira Vale", "Mira", "she", "Ember Step", lambda: None) == {"text": "", "points": []})

split = pt("She jumps ten paces.", 9, "She vanished in a puff of sparks ... on that very night")
script[:] = [call("read", id=0), call("read", id=3), call("read", id=8), call("read", id=11), call("finish", does=[split]), say({"clear": True, "missing": ""}), {"content": ""}, say({"checks": [{"n": 1, "about": "", "why": "", "supported": True}]}), {"content": "She jumps."}]
d = told.research(P, "Mira Vale", "Mira", "she", "Ember Step", lambda: None)
ok("a quote with a gap and a wrong number still finds its place", d["points"] and d["points"][0]["quote"] == "She vanished in a puff of sparks", d)
ok("an empty check is asked again without thinking", [x["think"] for x in seen[-3:-1]] == [True, False])

script[:] = [call("read", id=0), call("read", id=3), call("read", id=8), call("read", id=11), call("finish", does=[]), call("finish", does=[good]), say({"clear": True, "missing": ""}), say({"checks": []}), say({"checks": [{"n": 1, "about": "", "why": "", "supported": True}]}), {"content": "She jumps."}]
d = told.research(P, "Mira Vale", "Mira", "she", "Ember Step", lambda: None)
ok("an empty hand-in and a check that skips a claim are both asked again", len(d["points"]) == 1 and not script, (d, script))
# the skill's own screen, short lines as proof, and an item with an ability of its own
L = ["She had won something new.", "Ability: [Night Coach]", "Evolved from the ability [Night Walk].", "Speaks every language.", "Allows a shadow to take the form of a coach.", "She laughed.",
     "[Moon Eye].", "[Night Coach].", "[Star Hand]: 12%.", "[Sun Foot]: 3%.", "[Rain Ear]: 5%.",
     "Brass Gear Shield", "Requires: strength.", "Rating: high.", "Effects: while in combat, you may start the gear.", "You gain a stack of gears.", "All stacks are lost at the end.", "While active, you are slowed.", "This ability has a nine hour cooldown.", "It was a fine Night Coach thing."]
Q = [[1.0, 0, t, i * 10.0, i * 10.0 + 5] for i, t in enumerate(L)]
ok("the skill's own screen is found, not its line in a list", told.screens(Q, told.mentions(Q, "Night Coach"), "Night Coach") == [1], told.screens(Q, told.mentions(Q, "Night Coach"), "Night Coach"))
yes = lambda *n: say({"checks": [{"n": i, "about": "", "why": "", "supported": True} for i in n]})
script[:] = [call("read", id=7), call("read", id=1), call("finish", does=[pt("It speaks every language.", 3, "Speaks every language."), pt("It has a nine hour cooldown.", 18, "This ability has a nine hour cooldown")]),
             call("read", id=18), call("finish", does=[pt("It speaks every language.", 3, "Speaks every language."), pt("It has a nine hour cooldown.", 18, "This ability has a nine hour cooldown")]), say({"clear": True, "missing": ""}), yes(1, 2), {"content": "It speaks."}]
n = len(seen); d = told.research(Q, "Mira Vale", "Mira", "she", "Night Coach", lambda: None)
ok("the AI gets that screen at once", "take the form of a coach" in seen[n]["messages"][1]["content"])
ok("the self-check compares the points with that screen", any("take the form of a coach" in m["messages"][0]["content"] and "leave out" in m["messages"][0]["content"] for m in seen[n:]))
ok("a line about another [ability] proves nothing", told.other("Night Coach", "[Moon Horse] needs three gems") and not told.other("Night Coach", "[Night Coach] needs three gems") and not told.other("Night Coach", "Gems for [Moon Horse]"))
ok("a whole short line is proof enough", any(p["quote"] == "Speaks every language." or p["quote"] == "Speaks every language" for p in d["points"]), d)
ok("the check sees whose ability it is, some lines further up", "Brass Gear Shield" in seen[-2]["messages"][0]["content"], seen[-2]["messages"][0]["content"][-900:])
tried, told.research = [{"points": []}, {"points": [1, 2]}], lambda *a: tried.pop(0)
ok("next to nothing found: one more try, and the better one counts", told.best()["points"] == [1, 2] and not tried)

ok("the time an upgrade took is no fact about the skill", told.EMPTY.search("Upgrading it requires two days of work") and not told.EMPTY.search("Its cooldown is two days"))

# a question from the reader goes first
gate = ai.first(types.SimpleNamespace(claude=False)); began = len(seen)
def cut(): gate.__enter__(); return [{"content": "half"}, {"content": " an answer"}]
script[:] = [cut, {"content": "whole"}]; res = []
t = threading.Thread(target=lambda: res.append(told.chat([{"role": "user", "content": "x"}], lambda: None))); t.start(); time.sleep(1.5)
ok("while a question waits, nothing is asked", len(seen) == began + 1 and not res, (len(seen) - began, res)); gate.__exit__(None, None, None); t.join(5)
ok("afterwards the same step is asked again", res and res[0]["content"] == "whole", res)

real = time.localtime
def at(h, m): time.localtime = lambda *a: real(time.mktime((2026, 1, 5, h, m, 0, 0, 5, -1)))
at(3, 0); ok("runs at night", told.stop() is None, told.stop()); at(7, 0); ok("rests in the quiet hours", told.stop() == "quiet hours")
try: told.go(); ok("and stops in the middle of a skill", False)
except told.Later: ok("and stops in the middle of a skill", True)
at(3, 0); S["ai_skills"] = False; ok("rests when switched off", told.stop() == "off"); S["ai_skills"] = True
S["prep"] = "local"; core.prep["state"] = "working"; ok("lets the local AI prepare books first", told.stop() == "books first"); S["prep"] = "none"; core.prep["state"] = "idle"
S["prep"] = "claude"; ai.save_key("claude", "test"); core.prep["state"] = "working"; ok("Claude is never asked, whatever prepares the books", told.stop() is None and all("toy" == x["model"] for x in seen))
ai._seen.clear(); ai.OLLAMA = "http://127.0.0.1:9"; ok("rests without a local AI", told.stop() == "no local AI")
print("failed:", bad); sys.exit(bool(bad))
