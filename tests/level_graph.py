"""Classes, skills and stats all have the same tappable line, ending at the level they have now: python level_graph.py <address> [folder for pictures]."""
import sys
from playwright.sync_api import sync_playwright
bad = 0
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 390, "height": 844}); pg.set_default_timeout(15000)
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(sys.argv[1]); pg.wait_for_function("typeof S!='undefined'&&S&&S.book")
    for w in pg.evaluate("S.who"):
        pg.evaluate("w=>{tab='sheet';return visit(w)}", w)
        pg.wait_for_function("w=>S.book.series==w.series&&sheet&&sheet.name==w.name&&document.querySelector('#p-sheet .hero')", arg=w)
        r = pg.evaluate("""async()=>{const n={cl:0,sk:0,st:0},wrong=[];
          for(const s of ['stats','skills','gen']){sec=s;await vSheet();
            for(const k of ['cl','sk','st'])for(const i of new Set([...document.querySelectorAll(`#p-sheet [data-${k}]`)].map(b=>b.dataset[k]))){
              const x=k=='cl'?sheet.classes[i]:k=='sk'?sheet.skills[i]:sheet.stats[i];if(k=='sk'&&sheet.style&&!x.levels)continue;
              document.querySelector(`#p-sheet [data-${k}="${i}"]`).click();const l=document.querySelectorAll('#dl .line'),want=x.history.length>1?1:0;
              if(l.length!=want)wrong.push([k,i,'lines',l.length]);
              else if(want){const pts=JSON.parse(l[0].dataset.pts),v=x.history.at(-1)[1],end=Array.isArray(v)?v[1]:v.toLocaleString('en-US'),q=l[0].getBoundingClientRect();
                l[0].dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:q.right-1,clientY:q.top+9}));const said=document.querySelector('#pick').textContent;
                if(!said.replace(/(\\d),(?=\\d)/g,'$1').includes(String(end).replace(/,/g,'')+' since ')||pts.length!=x.history.length||pts.some((p,j)=>!(p[0]>=0&&p[1]<=500.1&&p[0]<=p[1])||p[1]!=(pts[j+1]?.[0]??500)||/undefined|NaN/.test(p[2]))||!document.querySelector('#dl .here').getAttribute('d'))wrong.push([k,i,said]);
                // near both ends of every stretch of a few pixels, the tap gives that stretch
                for(const p of pts)if(p[1]-p[0]>6)for(const t of [p[0]+2.9,p[1]-2.9]){l[0].dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:q.left+t/500*q.width,clientY:q.top+9}));const a=document.createElement('p');a.innerHTML=p[2];if(document.querySelector('#pick').textContent!=a.textContent)wrong.push([k,i,t,a.textContent])}
                n[k]++}
              document.querySelector('#dlg').close()}}
          return{n,wrong}}""")
        bad += bool(r["wrong"]); print("BAD " if r["wrong"] else "ok  ", w["series"], "lines: classes {cl}, skills {sk}, stats {st}".format(**r["n"]), r["wrong"][:4])
        if w["live"] and len(sys.argv) > 2:
            pg.evaluate("()=>{sec='skills';return vSheet()}")
            for n, q in (("class", '[data-cl="0"]'), ("skill", '[data-sk]')):
                pg.locator("#p-sheet " + q).first.click(); s = pg.locator("#dl .line").bounding_box(); pg.mouse.click(s["x"] + s["width"] * .55, s["y"] + 40); pg.wait_for_timeout(300)
                pg.screenshot(path=f"{sys.argv[2]}/line-{n}.png"); pg.click("#dl [data-close]")
    print("page errors", errs, "failed:", bad); b.close()
sys.exit(bool(bad or errs))
