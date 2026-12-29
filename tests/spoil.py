# every line of book text sent must come from what's heard; no chapter title or name from later may show up
import sys,random,re,json,time; sys.path[:0]=['/tmp/new']; import server as s
random.seed(int(sys.argv[1])); t=s.timeline; d=s.db(); bs={r["pos"]:dict(r) for r in d.execute("select * from book where series='Azarinth Healer'")}; Q=[q["question"] for f in ("/tmp/qs.json","/tmp/qs2.json") for q in json.load(open(f))]
norm=lambda x:re.sub(r"\W+"," ",x).strip(); bad=n=pieces=0; t0=time.time()
while time.time()-t0<50:
    pos=random.choice([1,2,2]); b=bs[pos]; cut=random.uniform(600,b["duration"]*.99 if pos==1 else 25000); v=s.View(b["id"],cut)
    if pos==1: v.limits={b["id"]:cut}
    heard=norm(" ".join(r["text"] for r in v.q("order by book,idx",cols="text")))
    for q in random.sample(Q,4):
        n+=1; _,_,src,_=s.build(v,q,None,[],random.random()<.5)
        for x in src:
            if x.get("note"): continue
            pieces+=1
            for y in x["text"].split("\n"):
                if norm(y) and norm(y) not in heard: bad+=1; print("NOT HEARD",pos,round(cut),x["n"],y[:80])
        for m in t.pick(v,q,s.terms(v,q)[0],[],False,40):
            e=d.execute("select max(rel) from sent where book=? and idx<=?",(m["book"],m["s1"])).fetchone()[0]; pieces+=1
            w=norm(t.words_of(v,m).replace("\n"," "))
            if not all(norm(z) in heard for z in t.words_of(v,m).split("\n")): bad+=1; print("PIECE NOT HEARD",pos,round(cut),w[:80])
print("questions",n,"pieces",pieces,"past the position:",bad)
