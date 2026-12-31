"""AI descriptions of skills only fill gaps, never show ahead of the reader's place, and can be switched off: python ai_skills.py <address> [folder for pictures].
Flips the setting and puts it back, so not for a site somebody else is using."""
import json, sys, urllib.request as u
from playwright.sync_api import sync_playwright
A = sys.argv[1]; bad = 0
get = lambda p: json.load(u.urlopen(A + p, timeout=60))
def ok(what, good, got=""):
    global bad
    bad += not good; print("ok  " if good else "BAD ", what, got if not good else "")
def switch(on): u.urlopen(u.Request(A + "/api/settings", json.dumps({"ai_skills": on}).encode(), {"Content-Type": "application/json"}), timeout=60).read()
st = get("/api/state"); was = st["settings"]["ai_skills"]
try:
    switch(True); full = {}
    for w in st["who"]:
        q = f"?book={w['book']}&t={w['t']}"; switch(True); on = get("/api/sheet" + q); switch(False); off = get("/api/sheet" + q)
        t = {x["name"]: x.pop("told") for x in on["skills"] if "told" in x}; full[w["series"]] = t
        ok(f"{w['series']}: off = the same sheet without them ({len(t)} skills)", on == off)
        ok("   a real description is never joined by an AI one", on.get("mottos") or not [x["name"] for x in on["skills"] if x["desc"] and x["name"] in t])
    switch(True); n = 0
    for w in st["who"]:
        if not full[w["series"]]: continue
        for b in sorted((b for b in st["books"] if b["series"] == w["series"]), key=lambda b: b["pos"])[::4]:
            for part in (.1, .6):
                here = b["duration"] * part; sh = get(f"/api/sheet?book={b['id']}&t={here}")
                for x in sh["skills"]:
                    for p in x.get("told", {"points": []})["points"]:
                        n += 1
                        if p["at"][0] > b["pos"] or p["at"][0] == b["pos"] and p["at"][2] > here: ok("ahead of the reader", False, (x["name"], p["at"]))
                    if "told" in x and len(x["told"]["points"]) < len(full[w["series"]].get(x["name"], {"points": []})["points"]) and x["told"]["text"] == full[w["series"]][x["name"]]["text"]: ok("whole summary too early", False, x["name"])
    ok(f"earlier places show nothing ahead ({n} points looked at)", n > 0)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True); pg = b.new_page(viewport={"width": 390, "height": 844}); pg.set_default_timeout(8000)
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(A); pg.wait_for_function("typeof S!='undefined'&&S&&S.book&&sheet")

        for i, w in enumerate(w for w in st["who"] if full[w["series"]]):
            pg.evaluate("w=>{tab='sheet';sec='skills';return visit(w)}", w); pg.wait_for_function("w=>sheet&&sheet.name==w.name&&document.querySelector('#p-sheet [data-sk]')", arg=w)
            pg.evaluate("()=>{const i=sheet.skills.findIndex(x=>x.told&&x.told.points.length>3);document.querySelector(`#p-sheet [data-sk=\"${i}\"]`).click()}")
            ok("the pop-up marks it as AI", pg.locator("#dl .ai-made").count() == 1); pg.wait_for_timeout(300)
            if len(sys.argv) > 2: pg.screenshot(path=f"{sys.argv[2]}/ai-{i}.png")
            pg.locator("#dl details summary", has_text="Where this comes from").click(); ok("its proof opens", pg.locator("#dl details[open] .st").count() > 3)
            if len(sys.argv) > 2 and i == 0: pg.locator("#dl details[open]").scroll_into_view_if_needed(); pg.wait_for_timeout(200); pg.screenshot(path=f"{sys.argv[2]}/ai-proof.png")
            pg.click("#dl [data-close]")
        pg.click("#gear"); pg.uncheck("#sa")
        if len(sys.argv) > 2: pg.locator("#sa").scroll_into_view_if_needed(); pg.screenshot(path=f"{sys.argv[2]}/ai-switch.png")
        pg.click("#sv"); pg.wait_for_selector("#dlg:not([open])", state="attached"); pg.wait_for_timeout(1500)
        ok("switching it off in Settings removes them", pg.evaluate("!sheet.skills.some(x=>x.told)") and not get("/api/state")["settings"]["ai_skills"])
        print("page errors", errs, "failed:", bad); b.close()
finally: switch(was)
sys.exit(bool(bad or errs))
