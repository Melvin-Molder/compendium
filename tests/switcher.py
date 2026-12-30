"""The character switcher in a real browser: python switcher.py <address> [folder for pictures]. Answers to questions are made up, no AI is asked."""
import json, sys
from playwright.sync_api import sync_playwright
bad = 0
def ok(what, good, got=""):
    global bad
    bad += not good; print("ok  " if good else "BAD ", what, "" if good else got)
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True); pg = b.new_page(viewport={"width": 390, "height": 844}); pg.set_default_timeout(9000)
    errs, sent, n = [], [], [0]; pg.on("pageerror", lambda e: errs.append(str(e)))
    def answer(r):
        sent.append(r.request.post_data_json); r.fulfill(content_type="text/event-stream", body="".join("data: " + json.dumps(d) + "\n\n" for d in ({"sources": [], "engine": "claude", "model": "x"}, {"t": "Made up."}, {"done": True})))
    pg.route("**/api/ask", answer)
    def shot():
        if len(sys.argv) > 2: pg.wait_for_timeout(400); pg.screenshot(path=f"{sys.argv[2]}/w{n[0]}.png"); n[0] += 1
        ok("no sideways scrolling", not pg.evaluate("document.documentElement.scrollWidth>innerWidth"))
    name = lambda: pg.inner_text("#p-sheet .hero h1").strip()
    def ready(series):
        try: pg.wait_for_function("s=>S&&S.book&&S.book.series==s&&document.querySelector('#p-sheet .hero')", arg=series)
        except Exception: print("BAD  waited for", series, pg.evaluate("[S.book.series,tab,busy,turn,JSON.stringify(sel),drawn,$('#p-sheet').innerText.slice(0,80)]"), errs); raise
    def ask(q): pg.click("[data-tab=ask]"); pg.fill("#ask", q); pg.press("#ask", "Enter"); pg.wait_for_function("q=>!busy&&document.querySelector('#p-ask').innerText.includes(q)", arg=q)
    pg.goto(sys.argv[1]); pg.wait_for_function("typeof S!='undefined'&&S&&S.book"); pg.evaluate("tab='sheet';sec='stats';load()")
    who = pg.evaluate("S.who"); live, other = [w for w in who if w["live"]][0], [w for w in who if not w["live"]][0]
    ready(live["series"]); ok("opens on the current book", name() == live["name"], name()); ok("no way back shown at home", not pg.is_visible("#back")); shot()
    ask("First question"); pg.click("[data-tab=sheet]")
    pg.click("[data-who]"); shot(); pg.click(f"dialog [data-visit='{who.index(other)}']"); ready(other["series"]); shot()
    ok("other character", name() == other["name"], name()); ok("at the place reached", pg.evaluate("S.book.pos") == other["pos"]); ok("way back", live["name"] in pg.inner_text("#back"))
    pg.wait_for_function("[...document.querySelectorAll('.hero img')].every(i=>i.complete)"); ok("a cover or portrait is drawn", pg.evaluate("[...document.querySelectorAll('.hero img')].every(i=>i.naturalWidth>0)")); ok("no cover for a made-up book", pg.request.get(sys.argv[1].rstrip("/") + "/cover/..%2f..").status == 404)
    pg.click("[data-tab=ask]"); ok("own chat", "First question" not in pg.inner_text("#p-ask")); ask("Second question")
    ok("other series asked, without the earlier chat", sent[-1]["book"] == other["book"] and sent[-1]["history"] == [], sent[-1])
    pg.click("[data-tab=sheet]"); pg.click("[data-spot]"); shot(); ok("no spoiler warning at a place already reached", "spoilers" not in pg.inner_text("#pw"), pg.inner_text("#pw"))
    first = pg.evaluate("s=>S.books.find(b=>b.series==s).id", other["series"]); pg.select_option("#pb", first); pg.wait_for_timeout(300); ok("earlier book starts at its end", pg.evaluate("+$('#pt').value>$('#pt').max-15"))
    pg.click("#ps"); pg.wait_for_function("id=>S.book.id==id&&S.manual&&document.querySelector('#p-sheet .hero')", arg=first); ok("the end of the slider is the end of the book", pg.evaluate("S.chapters.every(c=>c.done)")); pg.click("[data-spot]")
    pg.evaluate("$('#pt').value=3600;$('#pt').oninput()"); pg.click("#ps"); pg.wait_for_function("()=>S.cut<4000&&document.querySelector('#p-sheet .hero')"); ok("place changed", pg.evaluate("Math.abs(S.cut-3600)<16"))
    pg.click("[data-spot]"); pg.evaluate("$('#pt').value=15;$('#pt').oninput()"); pg.click("#ps"); pg.wait_for_function("()=>S.cut<60&&document.querySelector('#p-sheet .empty')"); shot()
    ok("name and Change stay while the sheet is empty", pg.is_visible("#p-sheet [data-who]") and pg.is_visible("#p-sheet [data-spot]"))
    pg.click("[data-spot]"); pg.click("#pl2"); pg.wait_for_function("id=>S.book.id==id&&!S.manual&&document.querySelector('#p-sheet .hero')", arg=other["book"]); ok("back to the real place", name() == other["name"])
    pg.click("[data-tab=people]"); pg.click("#where"); ok("the title at the top opens nothing", not pg.evaluate("$('#dlg').open")); pg.click("#gear"); shot(); pg.click("#sb"); ok("place can be changed from settings", pg.input_value("#pb") == other["book"]); pg.click("dialog [data-close]"); pg.click("[data-tab=sheet]")
    pg.click("#back"); ready(live["series"]); ok("back home", name() == live["name"]); pg.click("[data-tab=ask]"); t = pg.inner_text("#p-ask"); ok("first chat kept", "First question" in t and "Second question" not in t)
    pg.evaluate("w=>visit(w)", other); pg.click("[data-tab=sheet]"); ready(other["series"]); pg.reload(); ready(live["series"]); ok("a reload opens the current book", name() == live["name"])
    pg.set_viewport_size({"width": 1100, "height": 844}); pg.evaluate("w=>visit(w)", other); ready(other["series"]); shot()
    print("page errors", errs, "failed:", bad); b.close()
