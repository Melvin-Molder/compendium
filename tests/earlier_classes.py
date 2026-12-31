"""What a class was before opens its own entry and goes back again; headings and [Class Names] are never links: python earlier_classes.py <address> [folder for pictures]."""
import sys
from playwright.sync_api import sync_playwright
bad = 0
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 390, "height": 844}); pg.set_default_timeout(6000)
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(sys.argv[1]); pg.wait_for_function("typeof S!='undefined'&&S&&S.book")
    for w in pg.evaluate("S.who"):
        pg.evaluate("w=>{tab='sheet';return visit(w)}", w)
        pg.wait_for_function("w=>S.book.series==w.series&&sheet&&sheet.name==w.name&&document.querySelector('#p-sheet .hero')", arg=w)
        pg.evaluate("async()=>{await loadTerms();sec='stats';await vSheet()}")
        n = text = 0; wrong = []
        for i in range(pg.evaluate("sheet.classes.length")):
            for sec in ("stats", "skills"):
                pg.evaluate("s=>{sec=s;return vSheet()}", sec)
                if pg.locator(f'#p-sheet [data-cl="{i}"]').count(): break
            else: wrong.append((i, "can't be opened")); continue
            c = pg.evaluate("i=>({name:sheet.classes[i].name,was:sheet.classes[i].was,texts:sheet.classes[i].texts||{}})", i)
            pg.locator(f'#p-sheet [data-cl="{i}"]').first.click()
            k = pg.locator("#dl [data-was]").count()
            if k < len(c["texts"]): wrong.append((c["name"], "not all can be tapped"))
            levels = []
            for j in range(k):
                x = pg.locator("#dl [data-was]").nth(j); name = x.inner_text(); x.click()
                got = pg.locator("#dl h1").inner_text(); body = pg.locator("#dl").inner_text(); n += 1; text += name in c["texts"]
                lv = pg.locator("#dl .lv").inner_text() if pg.locator("#dl .lv").count() else ""; levels.append(lv)
                if got != name or (name in c["texts"] and c["texts"][name][:40] not in body) or "undefined" in body: wrong.append((name, got))
                if w["live"] and i == 1 and j == 0 and len(sys.argv) > 2: pg.wait_for_timeout(300); pg.screenshot(path=f"{sys.argv[2]}/was-open.png")
                pg.click("#dl [data-back]")
                if pg.locator("#dl h1").inner_text() != c["name"]: wrong.append((name, "back"))
            ends = [[int(x) for x in l.replace("Up to level ", "").replace("Level ", "").split(" to ")] for l in levels if l]
            if any(a[-1] != b[0] for a, b in zip(ends, ends[1:])): wrong.append((c["name"], "gap", levels))
            if ends: print("      ", c["name"] + ":", ", ".join(levels))
            odd = pg.evaluate("[...document.querySelectorAll('#dl .txt b .tm')].map(x=>x.textContent).concat([...document.querySelectorAll('#dl .opt .tm')].filter(x=>x.previousSibling?.data?.endsWith('[')).map(x=>x.textContent))")
            if odd: wrong.append(("linked", odd))
            # no link may be a piece of a longer class name
            part = pg.evaluate("""()=>{const all=[...sheet.classes.flatMap(c=>[c.name,...c.was]),...sheet.options.map(o=>o.name)];return[...document.querySelectorAll('#dl .opt .tm')].filter(a=>{const p=a.previousSibling?.data||'',z=a.nextSibling?.data||'';
              return all.some(n=>{const k=n.indexOf(a.textContent.split(' ')[0]);return k>0&&n!=a.textContent&&p.endsWith(n.slice(0,k))&&(a.textContent+z).startsWith(n.slice(k))})}).map(a=>a.textContent)}""")
            if part: wrong.append(("part of a class name", part))
            if w["live"] and i == 1 and len(sys.argv) > 2:
                pg.evaluate("()=>{const d=[...document.querySelectorAll('#dl details')].at(-1);d.open=true;d.parentElement.querySelector('dl').scrollIntoView()}"); pg.wait_for_timeout(300); pg.screenshot(path=f"{sys.argv[2]}/was-list.png")
            pg.click("#dl [data-close]")
        bad += bool(wrong); print("BAD " if wrong else "ok  ", w["series"], f"{n} earlier classes opened, {text} with a text", wrong[:4])
    print("page errors", errs, "failed:", bad); b.close()
sys.exit(bool(bad or errs))
