# same chapters, same questions: index made by Qwen vs by Haiku; the rest of both books by Haiku
import sqlite3,json,glob,os,shutil,re
src=sqlite3.connect("file:/data/compendium.db?mode=ro",uri=True); os.makedirs("/tmp/tq",exist_ok=True); d=sqlite3.connect("/tmp/tq/c.db"); src.backup(d)
b=d.execute("select id from book where pos=2 and series='Azarinth Healer'").fetchone()[0]; ok=[]
for f in glob.glob("/tmp/mq7-*.json"):
    for c,g in json.load(open(f)).items():
        s=[y-x+1 for x,y,*_ in g]; same=0
        run=best=0; prev=None
        for x,y,k,p,w in g:
            run=run+(y-x+1) if (k,p,w)==prev else y-x+1; prev=(k,p,w); best=max(best,run)
        print("ch",c,"pieces",len(g),"sentences",sum(s),"longest under one label",best); ok.append(int(c))
        d.execute("delete from moment where book=? and chap=?",(b,int(c)))
        d.executemany("insert into moment values(?,?,?,?,?,?,?)",[(b,int(c),x,z,k,json.dumps(p,ensure_ascii=False)," ".join(w)) for x,z,k,p,w in g])
d.commit()
if not os.path.exists("/tmp/tq/anthropic.key"): os.symlink("/data/anthropic.key","/tmp/tq/anthropic.key")
Q=[q for q in json.load(open("/tmp/qs.json")) if q["ch"] in ok]; json.dump(Q,open("/tmp/qsq.json","w")); print("chapters",sorted(ok),"questions",len(Q))
