import {today,debtOverview} from './ledger.js';
import {periodRange,previousRange,projectDemo,analyticsBuckets,analyticsRankValue} from './demo-analytics.js';
import {download} from './demo-export.js';

// Owns statistics view state and DOM handlers. The ledger remains the caller's single source of truth.
export function bindStatistics({queryOne: $, queryAll: $$, getBook, rub, esc, dateText, openHistoryScope}) {
$('#stats-from').value=today();$('#stats-to').value=today();
$('#stats-from').max=today();$('#stats-to').max=today();
let statsSection='summary',chartSelection=0,chartKey='',statsRange=null;
$$('[data-stats-section]').forEach(b=>b.onclick=()=>{statsSection=b.dataset.statsSection;renderStats()});
$('#stats-history').onclick=()=>{if(statsRange)openHistoryScope($('#stats-client').value,statsRange)};
function refreshClients(){
  const book=getBook(),select=$('#stats-client'),selected=select.value;
  const options='<option value="">Весь магазин</option>'+book.clients.map(c=>'<option value="'+esc(c.id)+'">'+esc(c.name)+'</option>').join('');
  if (select.innerHTML!==options) select.innerHTML=options;
  select.value=book.clients.some(c=>c.id===selected)?selected:'';
}
function renderStats(){
  if ($('#view-statistics').hidden) return;
  const book=getBook();
  const select=$('#stats-client');
  const scope=select.value,preset=$('#stats-period').value;
  $('#stats-custom').hidden=preset!=='custom';$('#stats-ranking-controls').hidden=!!scope||statsSection!=='details';
  $('#stats-actions').hidden=statsSection!=='reports';statsRange=null;$('#stats-history').disabled=true;
  $$('[data-stats-section]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.statsSection===statsSection)));
  $('#stats-csv').disabled=true;$('#stats-print').disabled=true;
  let range;
  try{range=periodRange(preset,today(),book.entries,{from:$('#stats-from').value,to:$('#stats-to').value})}catch(error){$('#stats-content').textContent=error.message;return}
  const previous=previousRange(preset,range),data=projectDemo(book,range,scope),t=data.totals;
  statsRange=range;$('#stats-history').disabled=false;$('#stats-csv').disabled=false;$('#stats-print').disabled=false;
  const balances=debtOverview(book),current=[...balances].filter(([id])=>!scope||id===scope).map(([,x])=>x);
  const sum=key=>current.reduce((n,x)=>n+x[key],0);
  const metric=(label,value)=>'<div class="stats-value"><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong></div>';
  const group=(title,items,desc='')=>'<section class="card stats-section"><h3>'+title+'</h3><div class="stats-grid">'+items.join('')+'</div>'+(desc?'<p class="stats-note">'+esc(desc)+'</p>':'')+'</section>';
  const mode=$('#stats-rank').value;
  const rankValue=c=>analyticsRankValue(c,mode,balances.get(c.id),range);
  const rank=data.customers.filter(c=>rankValue(c)>0).sort((a,b)=>rankValue(b)-rankValue(a)||a.name.localeCompare(b.name,'ru'));
  const ranking=scope?'':'<section class="card stats-section"><h3>Рейтинг клиентов · '+esc($('#stats-rank').selectedOptions[0].textContent)+'</h3>'+(rank.length?rank.map(c=>'<button type="button" class="stats-ranking" data-stats-client="'+esc(c.id)+'"><span>'+esc(c.name)+'<small>Долгов за период: '+c.debtCount+' · '+rub(c.debt)+'</small></span><strong>'+(mode==='debtCount'?rankValue(c)+' зап.':rub(rankValue(c)))+' ›</strong></button>').join(''):'<p>Нет клиентов с таким показателем.</p>')+'</section>';
  const prior=previous?projectDemo(book,previous,scope).totals:null;
  const compare=prior?group('Сравнение периодов',['debt','payment','end'].map((key,i)=>{const diff=t[key]-prior[key],percent=prior[key]?' · '+(diff/prior[key]*100).toLocaleString('ru-RU',{maximumFractionDigits:1})+'%':'';return metric(['Долги','Оплаты','Остаток'][i],(diff>0?'+':'')+rub(diff)+percent)}),'Предыдущий: '+dateText(previous.from)+' — '+dateText(previous.to)):'';
  const buckets=analyticsBuckets(data,range),key=scope+'|'+range.from+'|'+range.to;
  if(chartKey!==key){chartKey=key;chartSelection=buckets.length-1}
  chartSelection=Math.max(0,Math.min(chartSelection,buckets.length-1));
  const max=Math.max(1,...buckets.flatMap(b=>[b.opening,b.closing,b.debt,b.payment])),width=290/buckets.length;
  const x=i=>15+(i+.5)*width,y=n=>120-100*n/max;
  const svg='<svg class="stats-chart" viewBox="0 0 320 136" role="img" aria-label="Динамика задолженности, долгов и оплат"><path d="M15 120H305" class="chart-baseline"/><rect class="chart-selected" x="'+(15+chartSelection*width)+'" y="12" width="'+width+'" height="108"/>'+buckets.map((d,i)=>'<rect x="'+(x(i)-width*.36)+'" y="'+y(d.debt)+'" width="'+width*.32+'" height="'+(120-y(d.debt))+'" class="chart-debt"/><rect x="'+(x(i)+width*.04)+'" y="'+y(d.payment)+'" width="'+width*.32+'" height="'+(120-y(d.payment))+'" class="chart-payment"/>').join('')+'<polyline points="15,'+y(buckets[0].opening)+' '+buckets.map((d,i)=>x(i)+','+y(d.closing)).join(' ')+'" class="chart-balance"/></svg>';
  const chart='<section class="card stats-section"><h3>Динамика задолженности</h3><p class="stats-note">Шкала: 0 — '+rub(max)+'</p>'+svg+'<div class="chart-dates"><span>'+dateText(range.from)+'</span><span>'+dateText(range.to)+'</span></div><div class="chart-legend"><span>━ Остаток</span><span>■ Долги</span><span>■ Оплаты</span></div><div class="chart-controls no-print"><button type="button" class="secondary" id="chart-prev" aria-label="Предыдущий интервал">‹</button><label>Интервал<select id="chart-interval">'+buckets.map((b,i)=>'<option value="'+i+'" '+(i===chartSelection?'selected':'')+'>'+dateText(b.from)+(b.from!==b.to?' — '+dateText(b.to):'')+'</option>').join('')+'</select></label><button type="button" class="secondary" id="chart-next" aria-label="Следующий интервал">›</button></div><div id="chart-values" class="stats-grid" aria-live="polite"></div><p class="stats-note">Движение с учётом отмен; выберите интервал на графике или в списке.</p></section>';
  const daily='<section class="card stats-section"><h3>Операции по дням</h3>'+(data.days.length?data.days.map(d=>'<div class="stats-day"><strong>'+dateText(d.day)+'</strong><span>Долги '+rub(d.debt)+'</span><span>Оплаты '+rub(d.payment)+'</span><span>Отмены '+rub(d.cancelDebt+d.cancelPayment)+'</span><span>Остаток '+rub(d.closing)+'</span></div>').join(''):'<p>Нет операций за период.</p>')+'</section>';
  const customer=scope?data.customers[0]:null;
  const activity=scope?group('История клиента',[metric('Средняя запись долга',t.debtCount?rub(Math.round(t.debt/t.debtCount)):'Нет данных'),metric('Максимальная запись',t.debtCount?rub(t.maxDebt):'Нет данных'),metric('Последний долг',customer.lastDebt?dateText(customer.lastDebt):'Нет данных'),metric('Последняя оплата',customer.lastPayment?dateText(customer.lastPayment):'Нет данных')],'Даты последних действительных операций по конец периода.'):group('Активность клиентов',[metric('Клиентов с операциями',t.active),metric('Брали в долг',t.borrowers),metric('Впервые брали в долг',t.newBorrowers),metric('Погасили остаток',t.settled),metric('Средняя запись долга',t.debtCount?rub(Math.round(t.debt/t.debtCount)):'Нет данных'),metric('Максимальная запись',t.debtCount?rub(t.maxDebt):'Нет данных')]);
  const title=scope?esc(customer.name):'Весь магазин';
  const context='<p class="stats-context">ДЕМО · '+title+' · '+dateText(range.from)+' — '+dateText(range.to)+'</p>';
  const hero='<section class="card stats-hero"><span>Задолженность на сегодня</span><strong>'+rub(sum('balance'))+'</strong><div class="stats-grid">'+metric('Просрочено',rub(sum('overdue')))+(scope?'':metric('Должников',current.filter(x=>x.balance>0).length)+metric('С просрочкой',current.filter(x=>x.overdue>0).length))+'</div></section>';
  const effective=group('Действительные операции',[metric('Выдано в долг',rub(t.debt)),metric('Получено оплат',rub(t.payment)),metric('Записей долга',t.debtCount),metric('Записей оплаты',t.paymentCount)],'Без записей, отменённых к концу периода.');
  const movement=group('Движение за период',[metric('Остаток на начало',rub(t.start)),metric('Остаток на конец',rub(t.end)),metric('Изменение остатка',rub(t.end-t.start)),metric('Записано долгов',rub(t.movementDebt)),metric('Получено оплат',rub(t.movementPayment)),metric('Отменено долгов',rub(t.cancelDebt)),metric('Отменено оплат',rub(t.cancelPayment))],'Включает отмены по дате регистрации. Это движение задолженности, не выручка и не прибыль.');
  $('#stats-content').innerHTML=context+(statsSection==='summary'?hero+effective+chart+compare:statsSection==='details'?activity+ranking:movement+daily);
  $$('[data-stats-client]').forEach(b=>b.onclick=()=>{select.value=b.dataset.statsClient;statsSection='summary';renderStats();select.focus()});
  if(statsSection==='summary'){
    const updateChart=i=>{
      chartSelection=Math.max(0,Math.min(i,buckets.length-1));
      const d=buckets[chartSelection];
      $('#chart-interval').value=String(chartSelection);
      $('#chart-prev').disabled=chartSelection===0;$('#chart-next').disabled=chartSelection===buckets.length-1;
      $('.chart-selected').setAttribute('x',String(15+chartSelection*width));
      $('#chart-values').innerHTML=[metric('Остаток на начало',rub(d.opening)),metric('Остаток на конец',rub(d.closing)),metric('Долги',rub(d.debt)),metric('Оплаты',rub(d.payment)),metric('Отмены долгов',rub(d.cancelDebt)),metric('Отмены оплат',rub(d.cancelPayment))].join('');
    };
    $('#chart-prev').onclick=()=>updateChart(chartSelection-1);$('#chart-next').onclick=()=>updateChart(chartSelection+1);
    $('#chart-interval').onchange=e=>updateChart(Number(e.target.value));
    $('.stats-chart').onclick=e=>{const r=e.currentTarget.getBoundingClientRect();updateChart(Math.floor(((e.clientX-r.left)*320/r.width-15)/width))};
    updateChart(chartSelection);
  }

}
$('#stats-period').onchange=renderStats;
$('#stats-client').onchange=renderStats;
$('#stats-rank').onchange=renderStats;
$('#stats-from').onchange=renderStats;$('#stats-to').onchange=renderStats;

$('#stats-csv').onclick=()=>{
  const book=getBook();
  const scope=$('#stats-client').value,preset=$('#stats-period').value;
  const range=periodRange(preset,today(),book.entries,{from:$('#stats-from').value,to:$('#stats-to').value}),t=projectDemo(book,range,scope).totals;
  const rows=[['ДЕМО','Вымышленные данные'],['Клиент',scope?book.clients.find(c=>c.id===scope).name:'Весь магазин'],['Начало периода',range.from],['Конец периода',range.to],['Остаток на начало, ₽',t.start/100],['Остаток на конец, ₽',t.end/100],['Действительные долги, ₽',t.debt/100],['Записей долга',t.debtCount],['Действительные оплаты, ₽',t.payment/100],['Записей оплаты',t.paymentCount],['Отменено долгов, ₽',t.cancelDebt/100],['Отменено оплат, ₽',t.cancelPayment/100],['Записано долгов с отменёнными, ₽',t.movementDebt/100],['Получено оплат с отменёнными, ₽',t.movementPayment/100],['Клиентов с операциями',t.active],['Брали в долг',t.borrowers],['Впервые брали в долг',t.newBorrowers],['Погасили остаток',t.settled]];
  const csv='\ufeff'+rows.map(row=>row.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(';')).join('\r\n');
  download('raschet-demo-statistics-'+range.to+'.csv',csv,'text/csv;charset=utf-8');
};
$('#stats-print').onclick=()=>{document.body.classList.add('print-stats');try{window.print()}finally{document.body.classList.remove('print-stats')}};

  function selectSection(section) {
    statsSection=section;
    renderStats();
  }
  function reset() {
    statsSection='summary';chartSelection=0;chartKey='';statsRange=null;
    $('#stats-period').value='month';
    $('#stats-client').value='';$('#stats-rank').value='balance';
    $('#stats-from').value=today();$('#stats-to').value=today();
  }
  return {render:renderStats, refreshClients, selectSection, reset};
}
