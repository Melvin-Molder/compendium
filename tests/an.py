import sys,json,re,time; sys.path[:0]=['/tmp/new']; import server as s
t=s.timeline; t0=time.time(); v=s.View(); Q=json.load(open("/tmp/qs.json")); b=v.book["id"]; names,_=s.vocab(v); hero="Ilea"; ms=t.heard(v); cov=0
print("setup %.1f"%(time.time()-t0)); R=[]
for i,q in enumerate(Q):
    w,_=s.terms(v,q["question"]); foc=[x if x in names else x.title() for x in w if x in names or x.title() in names]
    n=[x for x in w if x.lower() not in s.FILLER and x.lower()!="ilea"] or w
    c=all(any(m["s0"]<=k<=m["s1"] for m in ms) for k in q["keys"]); near=all(any(m["s0"]-4<=k<=m["s1"]+2 for m in ms) for k in q["keys"]); cov+=c
    # rank
    lst=t.pick(v,q["question"],n,[f for f in foc if f!=hero],False,400)
    full=None
    for top in (5,10,15,20,30,60,400):
        p=t.pick(v,q["question"],n,[f for f in foc if f!=hero],False,top)
        if all(any(m["s0"]-4<=k<=m["s1"]+2 for m in p) for k in q["keys"]): full=top; break
    R.append(full); 
    if i in (1,9,21,22,26,28,34,41,43,45): print(i,"ch",q["ch"],"covered",c,near,"top",full,"|",q["question"],"|",q["answer"][:150],"|",n)
print("covered exactly",cov,"of",len(Q),"found within",{k:sum(1 for r in R if r and r<=k) for k in (5,10,15,20,30,60,400)},"%.0fs"%(time.time()-t0))
