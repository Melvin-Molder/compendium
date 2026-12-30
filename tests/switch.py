"""Changing books while the page is still loading: python switch.py <address> <series to change to> [another index.html to test]. Slow answers about the old book must never be drawn."""
import sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--disable-features=LocalNetworkAccessChecks,BlockInsecurePrivateNetworkRequests,PrivateNetworkAccessRespectPreflightResults"] if len(sys.argv) > 3 else []); pg = b.new_page(viewport={"width": 390, "height": 900})
    errs, bad = [], 0; pg.on("pageerror", lambda e: errs.append(str(e)))
    seen = lambda: {t: pg.inner_text(f"#p-{t}")[:1500] for t in ("sheet", "people", "story")}
    def quiet(): pg.wait_for_function("!document.querySelector('#where').innerText.includes('Finding')"); pg.wait_for_timeout(3500)
    
    if len(sys.argv) > 3: pg.route(sys.argv[1], lambda r: r.fulfill(body=open(sys.argv[3], encoding="utf8").read(), content_type="text/html; charset=utf-8"))
    pg.goto(sys.argv[1]); quiet(); old = seen()
    ids = pg.evaluate("n=>S.books.filter(b=>b.series==n).map(b=>b.id)", sys.argv[2]); pg.evaluate("id=>{sel={book:id};load()}", ids[0]); quiet(); new = seen()
    pg.reload(); pg.wait_for_function("typeof S!='undefined'&&S&&S.book")
    pg.evaluate("""([id])=>{const f=fetch;let late=true;window.fetch=async(...a)=>{const mine=late,r=await f(...a);if(mine)await new Promise(k=>setTimeout(k,2500));return r};
        load();setTimeout(()=>{late=false;sel={book:id};load()},700)}""", [ids[0]])
    pg.wait_for_timeout(6500); now = seen()
    for t in now:
        ok = now[t] == new[t] and new[t] != old[t]; bad += not ok; print("ok  " if ok else "BAD ", t)
    print("page errors", errs, "failed:", bad); b.close()
