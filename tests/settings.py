"""Settings and answers in a headless browser, on a phone screen: python settings.py <url> <folder for pictures>. Changes settings: use a test copy."""
import sys
from playwright.sync_api import sync_playwright
URL, OUT = sys.argv[1:3]
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True); pg = b.new_page(viewport={"width": 390, "height": 1100})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
    shot = lambda n: pg.screenshot(path=f"{OUT}/{n}.png")
    pg.goto(URL); pg.wait_for_function("!document.querySelector('#where').innerText.includes('Finding')"); pg.click("[data-tab=ask]")
    def shown(): return pg.evaluate("[...document.querySelectorAll('.ai')].filter(x=>!x.hidden).map(x=>x.dataset.ai)")
    pg.click("#gear")
    before = pg.input_value("#se"), pg.input_value("#sp")
    for q, r in (("none", "none"), ("local", "none"), ("claude", "local"), ("other", "claude")):
        pg.select_option("#se", q); pg.select_option("#sp", r); print(q, "+", r, "shows", shown()); shot(f"s-{q}-{r}")
    pg.fill("#ou", "nonsense"); pg.click("#sv"); pg.wait_for_function("document.querySelector('#sx').textContent"); print("bad address:", pg.inner_text("#sx"))
    pg.click("[data-close]"); pg.click("#gear"); print("after closing without saving:", pg.input_value("#se"), pg.input_value("#sp"), "same:", before == (pg.input_value("#se"), pg.input_value("#sp")))
    pg.select_option("#se", "claude"); pg.click("[data-try=claude]"); pg.wait_for_function("/step/.test(document.querySelector('[data-ai=claude] .res').innerText)"); shot("t-running")
    pg.wait_for_function("/Answers|sent|isn|must|failed/.test(document.querySelector('[data-ai=claude] .res').innerText)", timeout=100000); print("test:", pg.inner_text("[data-ai=claude] .res")); shot("t-done")
    pg.click("[data-close]")
    pg.select_option("#eng", "none"); shot("a-search-empty"); pg.fill("#ask", "Who is Defarge?"); pg.click("#go"); pg.wait_for_selector(".lines"); shot("a-search"); print("chips hidden:", pg.locator("[data-mode]").count() == 0)
    pg.select_option("#eng", "claude"); pg.fill("#ask", "Why was Charles Darnay on trial?"); pg.click("#go"); pg.wait_for_function("document.querySelectorAll('.meta span').length>0", timeout=60000); pg.evaluate("scrollTo(0,document.body.scrollHeight)"); shot("a-claude")
    pg.locator(".ln").last.click(); pg.wait_for_timeout(300); shot("a-source"); print("errors on the page:", errs or "none"); b.close()
