// Stands between the app's page and the network: what the app asks its server for comes from the prepared files. Your place stays in this browser.
(()=>{
  const real=window.fetch.bind(window),kept={},json=(d,s=200)=>new Response(JSON.stringify(d),{status:s,headers:{'Content-Type':'application/json'}});
  const file=f=>kept[f]||=real('/d/'+f+'.json').then(r=>{if(r.status==401){location.href='/login';return new Promise(()=>{})}if(!r.ok)throw Error("The demo didn't answer. Try again in a moment.");return r.json()}).catch(e=>{delete kept[f];throw e});
  const count=what=>{real('/api/seen',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({what}),keepalive:true}).catch(()=>{})};
  function places(B){let p=[];try{p=JSON.parse(localStorage.place)}catch{}       // [[book, chapters finished], ...], the one being read first
    return Array.isArray(p)&&p.length==2&&p.every(x=>Array.isArray(x)&&Number.isInteger(x[1])&&x[1]>=0&&x[1]<=B.books[x[0]]?.chapters)&&p[0][0]!=p[1][0]?p:B.start}
  window.fetch=async(to,o={})=>{
    const u=new URL(to,location.href);if(u.origin!=location.origin||!u.pathname.startsWith('/api/'))return real(to,o);
    const what=u.pathname.slice(5),d=o.body?JSON.parse(o.body):{};if(what=='seen'){count(d.what);return json({ok:true})}
    const B=await file('books'),pl=places(B),id=d.book||u.searchParams.get('book'),i=id?B.books.findIndex(b=>b.id==id):pl[0][0];
    if(i<0)return json({error:"That book isn't in the demo."},400);
    const n=pl.find(x=>x[0]==i)[1];
    if(what=='place'&&o.method=='POST'){if(!Number.isInteger(d.done)||d.done<0||d.done>B.books[i].chapters)return json({error:"That place isn't in the demo."},400);
      localStorage.place=JSON.stringify([[i,d.done],...pl.filter(x=>x[0]!=i)]);count(`place: ${B.books[i].series}, ${d.done} of ${B.books[i].chapters}`);return json({ok:true})}
    if(what=='ask'){const q=String(d.q||'').trim().slice(0,200),x=(await file(`${i}-${n}`)).examples.find(x=>x.q==q);let r;
      if(x){count('question: an example');r=[{sources:x.src,fixed:{},engine:'local',model:x.model},{t:x.a},...(x.lines?[{lines:x.lines}]:[]),{done:true}]}
      else{const s=Search.find(await file(`${i}-${n}-text`),q);count('question: own, '+(s.lines.length?'lines found':'nothing found'));r=[{sources:s.sources,fixed:s.fixed,engine:'none',model:''},{lines:s.lines,done:true}]}
      return new Response(r.map(x=>'data: '+JSON.stringify(x)+'\n\n').join(''),{headers:{'Content-Type':'text/event-stream'}})}
    const P=await file(`${i}-${n}`);
    if(what=='state')return json({...P.state,examples:P.examples.map(x=>x.q),who:B.who.filter(w=>w[1]==pl.find(x=>x[0]==w[0])[1]).map(w=>({...w[2],live:w[0]==i}))});
    return what in P&&what!='examples'?json(P[what]):json({error:"This isn't part of the demo."},404)};
})();
