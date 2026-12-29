import sqlite3,json,sys,os
src,dst,marks=sys.argv[1:4]; os.makedirs(os.path.dirname(dst),exist_ok=True)
a=sqlite3.connect("file:/data/compendium.db?mode=ro",uri=True); d=sqlite3.connect(dst); a.backup(d)
sys.path[:0]=['/tmp/new']; import ingest
d.executescript(ingest.SCHEMA if hasattr(ingest,"SCHEMA") else open('/tmp/new/ingest.py').read().split('"""')[1] if 0 else "create table if not exists moment(book text, chap int, s0 int, s1 int, kind text, people text, find text);create table if not exists momentdone(book text, chap int, stamp text, primary key(book, chap));")
b=d.execute("select id from book where pos=2 and series='Azarinth Healer'").fetchone()[0]
d.execute("delete from moment"); n=0
for c,g in json.load(open(marks)).items():
    for x,z,k,p,f in g: d.execute("insert into moment values(?,?,?,?,?,?,?)",(b,int(c),x,z,k,json.dumps(p,ensure_ascii=False)," ".join(f))); n+=1
d.commit(); k=os.path.join(os.path.dirname(dst),"anthropic.key")
if not os.path.exists(k): os.symlink("/data/anthropic.key",k)
print(dst,n)
