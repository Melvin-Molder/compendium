// The demo's additions to the page: a line on top, the two books, and example questions. Nothing here is in the app itself.
(()=>{
  const send=(u,d)=>fetch('/api/'+u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)});
  const once=new Set(),seen=w=>{if(!once.has(w)){once.add(w);send('seen',{what:w}).catch(()=>{})}};   // each thing once per page, so it says how many, not how often
  const top=document.createElement('div');top.className='demo';
  top.innerHTML='<p>This is a demo with two books. Change how far you are in a book, and see everything after that disappear. Your own questions search the book. The example questions, people and summaries were made by an AI beforehand, and corrected where it was wrong. <a href="https://github.com/Melvin-Molder/compendium" target="_blank" rel="noopener" data-w="went to: GitHub">Get Compendium</a> · <a href="/privacy" data-w="went to: privacy">Privacy</a></p><div class="books"></div>';
  document.querySelector('header').after(top);
  top.addEventListener('click',e=>{const a=e.target.closest('[data-w]');if(a)seen(a.dataset.w)});
  const bar=top.querySelector('.books');
  const render0=render;render=()=>{render0();seen('tab: '+tab);     // drawn anew after every change of book or place
    bar.replaceChildren(...S.books.map(b=>{const o=document.createElement('button');o.textContent=b.title;o.setAttribute('aria-pressed',b.id==S.book.id);
      o.onclick=async()=>{const p=await(await fetch('/api/place?book='+b.id)).json();await send('place',{book:b.id,done:p.done});sel={};load()};return o}),
      Object.assign(document.createElement('button'),{textContent:'Change my place',onclick:()=>choose(S.book.id)}))};
  const show0=show;show=t=>{show0(t);seen('tab: '+t)};
  const draw0=draw;draw=()=>{draw0();const p=pane('ask');
    p.querySelectorAll('.meta span').forEach(s=>s.textContent=s.textContent.replace(/, \d+s$/,''));
    const left=(S.examples||[]).filter(q=>!chat.some(m=>m.q==q));if(!left.length||busy)return;
    const d=document.createElement('div');d.innerHTML='<h2>Example questions, answered beforehand</h2><div class="quick"></div>';
    d.lastChild.append(...left.map(q=>Object.assign(document.createElement('button'),{className:'chip',textContent:q,onclick:()=>ask(q)})));p.append(d)};
  document.addEventListener('click',e=>{if(e.target.closest('[data-pp]'))seen('opened: a person');else if(e.target.closest('[data-sk],[data-st],[data-cl]'))seen('opened: a skill or stat');else if(e.target.closest('[data-term]'))seen('opened: a name in the text')},true);
})();
