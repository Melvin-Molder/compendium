import sys,json,time; sys.path[:0]=['/tmp/new']
import server as s; t=s.timeline
from concurrent.futures import ThreadPoolExecutor
model,a,z,out=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),sys.argv[4]; t0=time.time()
b=dict(s.db().execute("select * from book where pos=2 and series='Azarinth Healer'").fetchone())
def one(ch):
    c=dict(s.db().execute("select * from chapter where book=? and idx=?",(b["id"],ch)).fetchone()); q=time.time(); g,k=t.mark(b,c,model); print(ch,len(g),"%.2fc %.0fs"%(k,time.time()-q),flush=True); return ch,g,k
with ThreadPoolExecutor(1 if model not in s.CLAUDE else 10) as ex: R=list(ex.map(one,range(a,z)))
json.dump({c:g for c,g,_ in R},open(out,"w")); print(model,"moments",sum(len(g) for _,g,_ in R),"cents %.1f"%sum(k for *_,k in R),"%.0fs"%(time.time()-t0),flush=True)
