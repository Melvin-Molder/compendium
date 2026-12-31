"""Every skill the sheet knows is drawn on the page, for every character: python skills_shown.py <address> [index.html to try instead of the served page]."""
import sys
from playwright.sync_api import sync_playwright
bad = 0
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--disable-features=LocalNetworkAccessChecks,BlockInsecurePrivateNetworkRequests,PrivateNetworkAccessRespectPreflightResults"])
    pg = b.new_page(viewport={"width": 390, "height": 844}); pg.set_default_timeout(15000)
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    if len(sys.argv) > 2:
        page = open(sys.argv[2], encoding="utf8").read()
        pg.route("**/*", lambda r: r.fulfill(body=page, content_type="text/html; charset=utf-8") if r.request.resource_type == "document" else r.continue_())
    pg.goto(sys.argv[1]); pg.wait_for_function("typeof S!='undefined'&&S&&S.book")
    who = pg.evaluate("S.who")
    for i, w in enumerate(who):
        pg.evaluate("w=>{tab='sheet';return visit(w)}", w)
        pg.wait_for_function("w=>S.book.series==w.series&&sheet&&sheet.name==w.name&&document.querySelector('#p-sheet .hero')", arg=w)
        total, gone = pg.evaluate("""async()=>{const seen=new Set();
          for(const k of [...document.querySelectorAll('#p-sheet [data-sec]')].map(b=>b.dataset.sec)){sec=k;await vSheet();document.querySelectorAll('#p-sheet [data-sk]').forEach(b=>seen.add(+b.dataset.sk))}
          return [(sheet.skills||[]).length,(sheet.skills||[]).filter((_,i)=>!seen.has(i)).length]}""")
        bad += bool(gone); print("BAD " if gone else "ok  ", w["series"], f"{total - gone} of {total} skills drawn")
    print("page errors", errs, "failed:", bad); b.close()
sys.exit(bool(bad or errs))
