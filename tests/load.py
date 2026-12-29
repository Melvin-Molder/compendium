import sqlite3,json,sys
d=sqlite3.connect(sys.argv[1]); 
for pos,*files in [x.split(",") for x in sys.argv[2:]]:
    b=d.execute("select id from book where pos=? and series='Azarinth Healer'",(int(pos),)).fetchone()[0]
    for f in files:
        for c,g in json.load(open(f)).items():
            d.execute("delete from moment where book=? and chap=?",(b,int(c))); d.execute("insert or replace into momentdone values(?,?,'3')",(b,int(c)))
            d.executemany("insert into moment values(?,?,?,?,?,?,?)",[(b,int(c),x,z,k,json.dumps(p,ensure_ascii=False)," ".join(w)) for x,z,k,p,w in g])
d.commit(); print(sys.argv[1],d.execute("select book,count(*),count(distinct chap) from moment group by book").fetchall())
