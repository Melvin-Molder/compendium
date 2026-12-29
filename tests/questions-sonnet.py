import sys,json,urllib.request; sys.path[:0]=['/tmp/new']
import server as s
from concurrent.futures import ThreadPoolExecutor
t=s.timeline; b=s.db().execute("select id from book where pos=2 and series='Azarinth Healer'").fetchone()["id"]
P="""Below is one chapter of a novel, with a number before each sentence. Someone listened to it a few hours ago and has gone on listening. Write 4 questions they might ask a companion app now, in everyday words, the way people really talk (short, not quoting the book). Mix: something about a person, a deal or promise, how an ability or rule works, why someone did something, a detail about an item or place. Each must be answerable from this chapter, name who or what it's about so it can't be confused with another scene, and have one clear answer.
For each: question; answer (one or two sentences, exactly what the text supports); keys: the sentence numbers without which it can't be answered (1 to 3).

CHAPTER:
"""
SC=t._o({"q":t._l(t._o({"question":t.S,"answer":t.S,"keys":t._l(t.I)}))})
def one(ch):
    rows=s.db().execute("select idx,para,text from sent where book=? and chap=? order by idx",(b,ch)).fetchall()
    x="".join(("\n" if i and r["para"]!=rows[i-1]["para"] else " " if i else "")+f"[{i+1}] {r['text']}" for i,r in enumerate(rows))
    body={"model":"claude-sonnet-5-6","max_tokens":8000,"messages":[{"role":"user","content":P+x}],"output_config":{"effort":"low","format":{"type":"json_schema","schema":SC}}}
    r=json.load(urllib.request.urlopen(urllib.request.Request("https://api.anthropic.com/v1/messages",json.dumps(body).encode(),{"Content-Type":"application/json","x-api-key":open(s.KEYFILE).read().strip(),"anthropic-version":"2023-06-01"}),timeout=100))
    q=json.loads("".join(c.get("text","") for c in r["content"]))["q"]
    return [{"ch":ch,**a,"keys":[rows[k-1]["idx"] for k in a["keys"] if 0<k<=len(rows)]} for a in q],(r["usage"]["input_tokens"]*2+r["usage"]["output_tokens"]*10)/1e4
with ThreadPoolExecutor(6) as ex: R=list(ex.map(one,[1,2,3,5,6,7,8,9,10,11,12,13]))
json.dump([q for a,_ in R for q in a],open("/tmp/qs.json","w")); print("questions",sum(len(a) for a,_ in R),"cents %.1f"%sum(c for _,c in R))
