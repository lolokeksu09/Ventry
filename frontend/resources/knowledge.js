// Shared local-only search across the directory, documentation and support.
function normalizeKnowledge(value) {
  return String(value).normalize('NFKC').toLocaleLowerCase('ru').replace(/ё/g,'е')
    .replace(/[^\p{L}\p{N}]+/gu,' ').trim();
}
function knowledgeTerms(value) {
  return normalizeKnowledge(String(value).slice(0,120)).split(/\s+/).filter(Boolean);
}
function matchKnowledge(item, terms, category) {
  return (category==='all'||item.category===category)&&terms.every(term=>item.text.includes(term));
}
function initKnowledge() {
  const knowledge = document.querySelector('[data-knowledge]');
  if (!knowledge) return;
  const controls = knowledge.querySelector('[data-knowledge-controls]');
  const search = controls.querySelector('[data-knowledge-search]');
  const filters = [...controls.querySelectorAll('[data-knowledge-filter]')];
  const items = [...knowledge.querySelectorAll('[data-knowledge-item]')];
  const count = controls.querySelector('[data-knowledge-count]');
  const empty = controls.querySelector('[data-knowledge-empty]');
  const indexed = items.map(el=>({el,text:normalizeKnowledge(el.textContent+' '+(el.dataset.knowledgeKeywords||'')),category:el.dataset.knowledgeItem}));
  let category='all';
  const refresh=()=>{
    const terms=knowledgeTerms(search.value);
    let shown=0;
    for(const item of indexed){
      const match=matchKnowledge(item,terms,category);
      item.el.hidden=!match;
      if(match)shown++;
    }
    for(const button of filters)button.setAttribute('aria-pressed',String(button.dataset.knowledgeFilter===category));
    count.textContent='Найдено: '+shown+' из '+items.length;
    empty.hidden=shown!==0;
  };
  const reset=()=>{search.value='';category='all';refresh();};
  search.addEventListener('input',refresh);
  filters.forEach(button=>button.addEventListener('click',()=>{category=button.dataset.knowledgeFilter;refresh();}));
  controls.querySelector('[data-knowledge-reset]').addEventListener('click',()=>{reset();search.focus();});
  const revealAnchor=(hash,focus=false)=>{
    let target;
    try{target=document.getElementById(decodeURIComponent(hash.slice(1)));}catch{return false;}
    if(!target||!knowledge.contains(target))return false;
    const hiddenItem=target.closest('[data-knowledge-item][hidden]');
    if(hiddenItem)reset();
    const answer=target.closest('details[data-knowledge-item]');
    if(answer)answer.open=true;
    if(hiddenItem||answer||focus)target.scrollIntoView({block:'start'});
    if(focus){
      const destination=answer?.querySelector('summary')||target;
      if(!destination.hasAttribute('tabindex')&&!destination.matches('summary,a,button,input,select,textarea'))destination.tabIndex=-1;
      destination.focus({preventScroll:true});
    }
    return true;
  };
  window.addEventListener('hashchange',()=>revealAnchor(location.hash));
  knowledge.addEventListener('click',event=>{
    const link=event.target.closest('a[href^="#"]');
    if(!link||event.defaultPrevented||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||event.button!==0)return;
    if(revealAnchor(link.hash,true)){
      event.preventDefault();
      if(location.hash!==link.hash)history.pushState(history.state,'',link.hash);
    }
  });
  controls.hidden=false;
  refresh();
  if(location.hash)revealAnchor(location.hash);
}
