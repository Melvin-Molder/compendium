# is the sentence that answers the question in what the model gets? old = live way, new = with moments
import sys,json,re,os
code=sys.argv[1]; sys.path[:0]=[code]; import server as s
v=s.View(); norm=lambda x:re.sub(r"\W+"," ",x.lower()).strip(); Q=json.load(open("/tmp/qsq.json")); b=v.book["id"]; o={}
for big in (False,True):
    hit=0; ln=0; miss=[]
    for i,q in enumerate(Q):
        _,m,src,_=s.build(v,q["question"],None,[],big); t=norm(m[-1]["content"]); ln+=len(t.split())
        ks=[norm(r["text"]) for r in s.db().execute("select text from sent where book=? and idx in (%s)"%",".join(map(str,q["keys"])),(b,))]
        ok=all(k in t for k in ks); hit+=ok
        if not ok: miss.append(i)
    print(code,"Claude" if big else "Qwen","key sentences present %d/%d"%(hit,len(Q)),"avg words",ln//len(Q),"missing",miss)
print("position",v.book["pos"],v.chap,round(v.cut))
