"""Every pop-up about something in the book says what it is, once, right under its name: python categories.py <address> [folder for pictures]."""
import sys
from collections import Counter
from playwright.sync_api import sync_playwright
bad = 0
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 390, "height": 844}); pg.set_default_timeout(8000)
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(sys.argv[1]); pg.wait_for_function("typeof S!='undefined'&&S&&S.book")
    for w in pg.evaluate("S.who"):
        pg.evaluate("w=>{tab='sheet';return visit(w)}", w)
        pg.wait_for_function("w=>S.book.series==w.series&&sheet&&sheet.name==w.name&&document.querySelector('#p-sheet .hero')", arg=w)
        r = pg.evaluate("""async()=>{await loadTerms();const said=[],wrong=[];
          const look=n=>{const c=[...document.querySelectorAll('#dl .cat')],t=c[0]?.textContent.split(', also ')[0];if(c.length!=1||!t||/undefined|null/.test(t)||c[0].previousElementSibling?.tagName!='HEADER')wrong.push([n,t,c.length]);said.push(t)};
          for(const s of ['stats','skills','gen']){sec=s;await vSheet();for(const e of document.querySelectorAll('#p-sheet [data-cl],#p-sheet [data-sk],#p-sheet [data-st]')){e.click();look(document.querySelector('#dl h1').textContent);document.querySelector('#dlg').close()}}
          sheet.classes.forEach(c=>c.was.forEach(n=>{old_class(c,n);look(n);document.querySelector('#dlg').close()}));
          ppl.people.forEach(x=>{person(x);look(x.name);document.querySelector('#dlg').close()});
          things.forEach(x=>{entry({x},x.name);look(x.name);document.querySelector('#dlg').close()});
          foes(sheet).forEach(f=>{entry(foe_entry(f),f.name);look(f.name);document.querySelector('#dlg').close()});
          return{said,wrong}}""")
        bad += bool(r["wrong"]); print("BAD " if r["wrong"] else "ok  ", w["series"], len(r["said"]), "pop-ups:", ", ".join(f"{k} {n}" for k, n in Counter(r["said"]).most_common()), r["wrong"][:4])
        if w["live"] and len(sys.argv) > 2:
            for n, js in (("a", "()=>{old_class(sheet.classes[1],'Ash Wielder')}"), ("b", "()=>person(ppl.people.find(x=>x.name.startsWith('Trian')))"), ("c", "async()=>{sec='skills';await vSheet();document.querySelector('#p-sheet [data-sk]').click()}")):
                pg.evaluate(js); pg.wait_for_timeout(300); pg.screenshot(path=f"{sys.argv[2]}/cat-{n}.png"); pg.evaluate("document.querySelector('#dlg').close()")
    print("page errors", errs, "failed:", bad); b.close()
sys.exit(bool(bad or errs))
