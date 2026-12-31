"""Kills are listed once per kind and every one opens an entry with each chapter it was killed in, without a total: python kills.py <address> [folder for pictures]."""
import sys
from playwright.sync_api import sync_playwright
bad = 0
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 390, "height": 844}); pg.set_default_timeout(15000)
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    asked = []; pg.on("request", lambda r: asked.append(r.url) if "/api/ask" in r.url else None)
    pg.goto(sys.argv[1]); pg.wait_for_function("typeof S!='undefined'&&S&&S.book")
    for i, w in enumerate(pg.evaluate("S.who")):
        pg.evaluate("w=>{tab='sheet';return visit(w)}", w)
        pg.wait_for_function("w=>S.book.series==w.series&&sheet&&sheet.name==w.name&&document.querySelector('#p-sheet .hero')", arg=w)
        n, kinds = pg.evaluate("[new Set(sheet.kills.map(x=>x.name.toLowerCase()+x.at[0]+'.'+x.at[1])).size,new Set(sheet.kills.map(x=>x.name.toLowerCase())).size]")
        if not n: print("--  ", w["series"], "no kills"); continue
        pg.evaluate("async()=>{await loadTerms();sec='kills';await vSheet();document.querySelectorAll('#p-sheet details').forEach(d=>d.open=true)}")
        rows = pg.locator("#p-sheet [data-foe]").count()
        r = pg.evaluate("""()=>{const seen=new Set();let shown=0,own=0,wrong=[];
          foes(sheet).forEach(f=>{const e=foe_entry(f);entry(e,f.name);const h=[...document.querySelectorAll('#dl h2')].find(x=>/^Killed by [^\\d]*$/.test(x.textContent));
            if(!h){wrong.push(f.name);return}if(e.x.bio)own++;if(!seen.has(e.x)){seen.add(e.x);shown+=document.querySelectorAll('#dl .kill').length}document.querySelector('#dlg').close()});return{shown,own,wrong}}""")
        good = rows == kinds and kinds <= r["shown"] <= n and not r["wrong"]; bad += not good
        print("ok  " if good else "BAD ", w["series"], f"{kinds} kinds in {n} places, {rows} rows, {r['own']} with a description, places shown in entries {r['shown']}", r["wrong"][:5])
        if len(sys.argv) > 2:
            pg.evaluate("()=>{document.querySelectorAll('#p-sheet details').forEach(d=>d.open=false);scrollTo(0,0)}"); pg.screenshot(path=f"{sys.argv[2]}/kills{i}.png", full_page=True)
            for j, f in enumerate(("e=>e.x.bio", "e=>!e.x.bio")):
                k = pg.evaluate(f"foes(sheet).findIndex(f=>({f})(foe_entry(f)))")
                if k >= 0: pg.evaluate("k=>document.querySelector(`[data-foe=\"${k}\"]`).click()", k); pg.wait_for_selector("#dlg[open]"); pg.screenshot(path=f"{sys.argv[2]}/kills{i}-{j}.png"); pg.evaluate("document.querySelector('#dlg').close()")
    print("page errors", errs, "questions sent", len(asked), "failed:", bad); b.close()
sys.exit(bool(bad or errs or asked))
