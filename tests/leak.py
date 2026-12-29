# does the index prompt itself carry anything from the books?
import sys,re; sys.path[:0]=['/tmp/new']; import server as s
t=s.timeline; w=lambda x:re.findall(r"[a-z']+",x.lower().replace("’","'")); p=w(t.PROMPT); g=lambda x,n:{tuple(x[i:i+n]) for i in range(len(x)-n+1)}
rows=s.db().execute("select k.title,k.pos,k.id from book k where k.series='Azarinth Healer' order by pos").fetchall(); names=set()
for r in rows:
    x=" ".join(q["text"] for q in s.db().execute("select text from sent where book=? order by idx",(r["id"],))); names|={m for m in re.findall(r"(?<=[a-z,;] )[A-Z][\w’'-]{2,}",x)}
    print(r["pos"],"shared 5-word runs:",[" ".join(k) for k in g(p,5)&g(w(x),5)],"| title in prompt:",r["title"].lower() in t.PROMPT.lower())
print("book names in prompt:",[n for n in names if re.search(r"(?<=[a-z,;(\"] )"+re.escape(n)+r"\b",t.PROMPT)])
