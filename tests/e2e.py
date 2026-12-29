# real answers, graded blind to which version wrote them. args: code dir, model, start, step
import sys,json,time,urllib.request; sys.path[:0]=[sys.argv[1]]; import server as s
from concurrent.futures import ThreadPoolExecutor
code,model,st,step=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4]); Q=json.load(open(sys.argv[5] if len(sys.argv)>5 else "/tmp/qs.json"))[st::step]; big=model in s.CLAUDE; v=s.View(); t0=time.time()
B=[s.build(v,q["question"],None,[],big) for q in Q]; print("built %.0fs"%(time.time()-t0),"avg words",sum(len(b[1][-1]["content"].split()) for b in B)//len(B),flush=True)
def ans(b):
    t=time.time(); a="".join(s.claude(b[1],b[0],model) if big else s.ollama(b[1],b[0])); return a,time.time()-t
def grade(x):
    q,(a,_)=x
    p=f"""Question about a novel: {q['question']}\nCorrect answer, from the book: {q['answer']}\nAnswer to grade: {a}\n\nGrade: right (has the point of the correct answer and nothing that contradicts it; extra details don't matter), partly (misses part of the point), missing (says it doesn't know), wrong (contradicts the correct answer)."""
    sc={"type":"object","additionalProperties":False,"required":["grade"],"properties":{"grade":{"type":"string","enum":["right","partly","missing","wrong"]}}}
    body={"model":"claude-sonnet-5-6","max_tokens":2000,"messages":[{"role":"user","content":p}],"output_config":{"effort":"low","format":{"type":"json_schema","schema":sc}}}
    r=json.load(urllib.request.urlopen(urllib.request.Request("https://api.anthropic.com/v1/messages",json.dumps(body).encode(),{"Content-Type":"application/json","x-api-key":open(s.KEYFILE).read().strip(),"anthropic-version":"2023-06-01"}),timeout=60))
    return json.loads("".join(c.get("text","") for c in r["content"]))["grade"]
with ThreadPoolExecutor(4 if big else 1) as ex: A=list(ex.map(ans,B))
with ThreadPoolExecutor(4) as ex: G=list(ex.map(grade,zip(Q,A)))
from collections import Counter
for q,(a,_),g in zip(Q,A,G):
    if g!="right": print(g.upper(),"|",q["question"],"| KEY",q["answer"][:170],"| GOT",a[:260].replace("\n"," "))
print("RESULT",code,model,dict(Counter(G)),"of",len(Q),"avg %.0fs per answer"%(sum(x for _,x in A)/len(A)),"%.0fs"%(time.time()-t0),flush=True)
