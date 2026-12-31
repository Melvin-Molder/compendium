// The app's search (quotes.py and parts of server.py), for the browser: a question never leaves the visitor's device.
// T is the text up to the visitor's place: {b, p: [[chapter, time, text]], names: {name: times}, low: {word: times}}. It holds nothing later, so nothing later can be found.
const Search=(()=>{
  const STOP=new Set(__STOP__),FILLER=new Set(__FILLER__),RECENT=/\b(recent|recently|lately|latest|last|just|now|currently|nowadays|today|newest)\b/i;
  const END=/(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bSt\.)(?<!\bvs\.)(?<=[.!?…])["”’')\]]*\s+(?=["“‘'([]*[A-Z0-9])|\n+/g,WORD=/[\p{L}\p{N}_’'-]+/gu;
  const own=(o,k)=>Object.hasOwn(o,k)?o[k]:0,len=s=>s.split(/\s+/).filter(Boolean).length;
  const stem=w=>{w=w.toLowerCase().replaceAll('’',"'");if(w.endsWith("'s"))w=w.slice(0,-2);for(const e of['ing','ied','ed','ies','es','s','er','e'])if(w.length>e.length+2&&w.endsWith(e))return w.slice(0,-e.length);return w};
  const stems=t=>new Set((t.match(WORD)||[]).filter(w=>w.length>2&&!STOP.has(w.toLowerCase())).map(stem));
  const bag=t=>(t.toLowerCase().match(/[\p{L}\p{N}]+/gu)||[]).map(stem);
  const sentences=t=>{const o=[];let at=0;for(const m of t.matchAll(END)){o.push(t.slice(at,m.index+m[0].length).trim());at=m.index+m[0].length}o.push(t.slice(at).trim());return o.filter(Boolean)};
  const sound=w=>{w=w.toLowerCase().replace(/[^a-z]/g,'');for(const[a,b]of[['ph','f'],['ck','k'],['c','k'],['q','k'],['z','s'],['x','ks'],['y','i'],['gh','g'],['th','t'],['wh','w'],['j','g'],['v','f'],['d','t'],['b','p']])w=w.replaceAll(a,b);
    return(w&&!'aeiou'.includes(w[0])?w[0]:'a')+w.slice(1).replace(/[aeiouh]/g,'').replace(/(.)\1+/g,'$1')};
  const same=(a,b)=>{let n=0,x=0,y=0;for(let i=0;i<a.length;i++)for(let j=0;j<b.length;j++){let k=0;while(i+k<a.length&&j+k<b.length&&a[i+k]==b[j+k])k++;if(k>n)[n,x,y]=[k,i,j]}
    return n?n+same(a.slice(0,x),b.slice(0,y))+same(a.slice(x+n),b.slice(y+n)):0},ratio=(a,b)=>2*same(a,b)/(a.length+b.length);
  function terms(T,q){      // the search words, with misspelled names corrected
    const by={},out=[],fixed={};for(const n in T.names)by[n.toLowerCase()]=n;const all=Object.keys(by);
    for(let w of q.match(WORD)||[]){w=w.replace(/[’']s$/,'');const l=w.toLowerCase();if(STOP.has(l)||l.length<3)continue;
      if(!own(by,l)&&own(T.low,l)<2&&all.length&&l.length<30){let top=0,is;
        for(const n of all){const r=ratio(l,n),s=(sound(n)==sound(l)&&r>=.55?r+.2:r>=.8?r:0),x=s+Math.min(T.names[by[n]],50)/1000;if(x>top)[top,is]=[x,s>=.75&&n]}
        if(is){fixed[w]=by[is];w=by[is]}}
      out.push(w)}
    return[[...new Set(out)],fixed]}
  function best(text,want,worth,most,least){    // the few sentences that share most with the wanted words
    const ss=sentences(text),has=ss.map(stems),size=ss.map(len);let top=[0,''];
    for(let i=0;i<ss.length;i++){const got=new Set();let n=0;
      for(let j=i;j<ss.length;j++){n+=size[j];if(j>i&&(n>most||j>i+2&&n-size[j]>=least))break;
        for(const w of has[j])if(want.has(w))got.add(w);let s=0;for(const w of got)s+=worth(w);s/=(12+n)**.35;
        if(s>top[0]&&(n>=least||j==ss.length-1||n+size[j+1]>most))top=[s,ss.slice(i,j+1).join(' ')]}}
    return top}
  function find(T,q){
    let[words,fixed]=terms(T,q);const rest=words.filter(w=>!FILLER.has(w.toLowerCase()));if(rest.length)words=rest;if(!words.length)return{sources:[],lines:[],fixed};
    if(!T.bags){T.bags=T.p.map(p=>{const m=new Map();let n=0;for(const w of bag(p[2])){m.set(w,(m.get(w)||0)+1);n++}return[m,n]});T.mean=T.bags.reduce((a,b)=>a+b[1],0)/(T.bags.length||1);
      T.n=new Map();for(const o of[T.low,T.names])for(const w in o){const s=stem(w);T.n.set(s,(T.n.get(s)||0)+o[w])}T.total=[...T.n.values()].reduce((a,b)=>a+b,0)||1}
    const fresh=RECENT.test(q),title=w=>w.toLowerCase().replace(/(^|[^\p{L}])\p{L}/gu,m=>m.toUpperCase()),rows=[];
    for(const n of words.map(w=>own(T.names,w)?w:title(w)).filter(n=>own(T.names,n)).slice(0,2)){const f=p=>p[2].includes(n);rows.push(fresh?T.p.findLastIndex(f):T.p.findIndex(f))}
    const keys=words.map(w=>[...new Set(bag(w))]).filter(k=>k.length),hit=(b,k)=>k.every(w=>b[0].has(w));
    if(fresh){const idx=T.p.map((_,i)=>i).reverse(),all=idx.filter(i=>keys.every(k=>hit(T.bags[i],k))),any=idx.filter(i=>keys.some(k=>hit(T.bags[i],k)));rows.push(...[...new Set([...all.slice(0,6),...any])].slice(0,6))}
    const score=T.bags.map(()=>0),N=T.p.length;for(const k of keys){const df=T.bags.filter(b=>hit(b,k)).length;if(!df)continue;const g=Math.max(Math.log((N-df+.5)/(df+.5)),1e-6);
      T.bags.forEach((b,i)=>{if(hit(b,k)){const f=Math.min(...k.map(w=>b[0].get(w)));score[i]+=g*f*2.2/(f+1.2*(.25+.75*b[1]/T.mean))}})}
    rows.push(...score.map((s,i)=>[s,i]).filter(x=>x[0]>0).sort((a,b)=>b[0]-a[0]).slice(0,24).map(x=>x[1]));
    const ids=[...new Set(rows.filter(i=>i>=0))].slice(0,24).sort((a,b)=>a-b),sources=ids.map((i,n)=>({n:n+1,b:T.b,c:T.p[i][0],t:Math.round(T.p[i][1]),text:T.p[i][2]}));
    const worth=w=>Math.log(1+T.total/(20+20*(T.n.get(w)||0))),want=stems(words.join(' ')),out=new Map();
    for(const s of sources){const[x,t]=best(s.text,want,worth,60,25);if(t&&(!out.has(t)||out.get(t)[0]<x))out.set(t,[x,s.n])}
    let top=[...out].sort((a,b)=>b[1][0]-a[1][0]);const most=top.length?top[0][1][0]:0;
    if(want.size==1&&!fresh&&rows[0]>=0){const n=ids.indexOf(rows[0])+1,f=top.find(k=>k[1][1]==n);if(f)top=[f,...top.filter(k=>k!=f)]}      // "who is ...": where they come in says most
    const lines=[];for(const[t,[x,n]]of top){if(x<most*.5&&lines.length||lines.length==8)break;if(!lines.some(k=>t.includes(k.text)||k.text.includes(t)))lines.push({n,text:t})}
    return{sources,lines,fixed}}
  return{find};
})();
