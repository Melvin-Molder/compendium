"""Every button on the main pages that asks or opens something does so; no question leaves the browser: python name_buttons.py <address> [picture]."""
import sys
from playwright.sync_api import sync_playwright
bad = 0
def ok(what, good, got=""):
    global bad
    bad += not good; print("ok  " if good else "BAD ", what, got)
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 390, "height": 844}); pg.set_default_timeout(8000)
    errs, sent = [], []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("**/api/ask", lambda r: (sent.append(r.request.post_data_json["q"]), r.fulfill(body='data: {"t":"A test answer."}\n\n', content_type="text/event-stream")))
    pg.goto(sys.argv[1]); pg.wait_for_function("typeof S!='undefined'&&S&&S.book&&sheet")
    pg.evaluate("show('people')"); pg.wait_for_function("ppl&&document.querySelector('#p-people [data-pp]')")
    names = pg.evaluate("[...document.querySelectorAll('#p-people [data-name]')].map(x=>x.dataset.name)")
    ok("the hero isn't listed", not set(names) & set(pg.evaluate("sheet.name").split()))
    for i, n in enumerate(names):
        k = len(sent); pg.locator("#p-people [data-name]").nth(i).click(); pg.wait_for_selector("#dlg[open]"); pg.wait_for_timeout(250)
        ok("name button opens a pop-up:", bool(pg.locator("#dl h1").inner_text()) and (pg.locator("#dl .cat, #dl .pp").count() or len(sent) == k + 1), "" if len(sent) == k else "(not in the glossary yet: answered on the spot)")
        if i == 0 and len(sys.argv) > 2: pg.screenshot(path=sys.argv[2])
        pg.click("#dl [data-close]")
    for tab in ("ask", "story", "people", "sheet"):
        pg.evaluate("t=>show(t)", tab); pg.wait_for_timeout(500)
        n = pg.locator(f"#p-{tab} [data-ask]:visible").count()
        if n:
            k = len(sent); pg.locator(f"#p-{tab} [data-ask]:visible").first.click(); pg.wait_for_timeout(500); ok(f"question button on {tab} asks", len(sent) == k + 1)
        else: print("--  ", tab, "has no question buttons")
    pg.evaluate("()=>{show('sheet');sec='stats';return vSheet()}")
    if pg.locator("#p-sheet [data-go]").count(): pg.locator("#p-sheet [data-go]").first.click(); pg.wait_for_timeout(400); ok("a class on the sheet jumps to its skills", pg.evaluate("sec") == "skills")
    print("page errors", errs, "failed:", bad); b.close()
sys.exit(bool(bad or errs))
