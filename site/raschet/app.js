import {MAX_AMOUNT,today,localDay,balance,debtOverview,validateBook,addEntry,demoBook,activeEntries,previewOperation,monthlyPayments,demoCapacity,checkDemoCapacity} from './ledger.js';
import { filterHistory, historyPage, HISTORY_PAGE_SIZE } from './history.js';
import { download, historyCsv } from './demo-export.js';
import { bindLegacyExport } from './legacy-export.js';
import { bookDays, calendarDays, collectionRows } from './demo-analytics.js';
import { bindStatistics } from './statistics-view.js';

const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const blank=()=>({version:2,clients:[],entries:[]});
const mode='demo';
let book=blank(),filter='all',entryClient='',entryType='debt',detailId='',reverseEntryId='';
let writing=false;
let statsReturn='book';
const wholeRubles=new Intl.NumberFormat('ru-RU',{style:'currency',currency:'RUB',maximumFractionDigits:0});
const fractionalRubles=new Intl.NumberFormat('ru-RU',{style:'currency',currency:'RUB',maximumFractionDigits:2});
const rub=n=>(n%100?fractionalRubles:wholeRubles).format(n/100);
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const shortDate=new Intl.DateTimeFormat('ru-RU',{day:'numeric',month:'short',year:'numeric'});
const monthDate=new Intl.DateTimeFormat('ru-RU',{month:'long',year:'numeric'});
const dateText=s=>shortDate.format(new Date(s.length===10?s+'T12:00:00':s));
const id=()=>crypto.randomUUID();
function toast(message){const error=$('dialog[open] .dialog-error');if(error){error.textContent=message;error.hidden=false;}$('#toast').textContent=message;$('#toast').classList.add('show');clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('#toast').classList.remove('show'),5500);}
function load() {
  book = demoBook();
  render();
}
async function save(next) {
  if (writing) throw Error('Действие уже выполняется.');
  checkDemoCapacity(next);
  writing = true;
  try {
    book = validateBook(next);
    render();
  } finally { writing = false; }
}
function switchView(view){
  if(view==='dates')view='book';
  if(!['book','clients','history','statistics','settings','collections'].includes(view))view='book';
  const changed=$('#view-'+view).hidden;
  if(changed&&view==='statistics'){
    const previous=$('.view:not([hidden])')?.id.replace('view-','')||'book';
    statsReturn=['book','clients','history','settings','collections'].includes(previous)?previous:'book';
    $('#stats-back').textContent='← '+({book:'Книга',clients:'Клиенты',history:'История',settings:'Настройки',collections:'Возврат долгов'})[statsReturn];
  }
  $$('.view').forEach(el=>el.hidden=el.id!=='view-'+view);
  $$('.sidebar nav [data-view]').forEach(el=>{const active=el.dataset.view===(['statistics','collections'].includes(view)?'book':view);el.classList.toggle('active',active);if(active)el.setAttribute('aria-current','page');else el.removeAttribute('aria-current')});
  if(location.hash!=='#'+view)location.hash=view;
  if(changed)window.scrollTo(0,0);
  if(changed&&view==='settings')refreshLegacyBackups();
  if(changed&&view==='collections')renderCollections();
  if(changed&&view==='statistics')renderStats();
}
$('#stats-back').onclick=()=>{switchView(statsReturn);statsReturn='book'};
$('#book-collections').onclick=()=>{switchView('collections');$('#collection-search').focus()};
$('#collections-back').onclick=()=>switchView('book');
$$('.report-link').forEach(b=>b.onclick=()=>{statistics.selectSection('reports');switchView('statistics');$('#stats-history').focus()});
$('#today').textContent=new Intl.DateTimeFormat('ru-RU',{day:'numeric',month:'long',year:'numeric'}).format(new Date());
$$('[data-view]').forEach(b=>b.addEventListener('click',()=>switchView(b.dataset.view)));
window.addEventListener('hashchange',()=>switchView(location.hash.slice(1)));
function resetDemo() {
  if (writing) return;
  lastDemoPayment = null;
  training = null;trainingEntry = false;
  demoEntry = false;entryReturnToDetail=false;entryClient='';detailId='';reverseEntryId='';
  quickKind='debt';$('#quick-client').value='';
  dismissScenario();
  filter = 'all';
  $('#search').value = '';
  historyForm.reset();
  $('#collection-search').value='';$('#collection-mode').value='all';
  $('#book-client').value='';$('#book-from').value='';$('#book-to').value='';$('#book-filter-panel').open=false;
  statsReturn='book';statistics.reset();
  dateKind='debt';dateMode='list';dateSelected=today();dateMonth=dateSelected.slice(0,7);
  currentHistoryPage = 0;
  load();
  switchView('book');
  toast('Демонстрация начата заново.');
}
$('#switch-mode').onclick = () => { $('#confirm-dialog').showModal(); };
$$('[data-filter]').forEach(b=>b.onclick=()=>{filter=b.dataset.filter;renderClients();});
$('#search').oninput=()=>renderClients();
$('#client-filter-reset').onclick=()=>{filter='all';$('#search').value='';renderClients();$('#search').focus();};
$$('[data-open-filter]').forEach(button => button.onclick = () => {
  filter = button.dataset.openFilter;
  $('#search').value = '';
  renderClients();
  switchView('clients');$('#client-panel').focus();
});

function deadlineNote(client) {
  if (filter === 'soon' && client.soonDate) {
    return `<small class="deadline-note">До ${dateText(client.soonDate)} · ${rub(client.soon)} за 7 дней</small>`;
  }
  if (client.overdue) return `<small class="deadline-note deadline-late">Просрочено ${rub(client.overdue)}</small>`;
  if (client.nextDue) return `<small class="deadline-note">Ближайший срок: ${dateText(client.nextDue)}</small>`;
  return '';
}
function historyRows(entries){
  if(!entries.length)return '<div class="empty"><p>Операций пока нет.</p></div>';
  const reversed=new Set(book.entries.filter(e=>e.type==='reversal').map(e=>e.reverses));
  const clients = new Map(book.clients.map(client => [client.id, client]));
  const originals = new Map(book.entries.map(entry => [entry.id, entry]));
  return [...entries].reverse().map(e=>{const c=clients.get(e.clientId),cancelled=reversed.has(e.id),original=e.type==='reversal'?originals.get(e.reverses):null;
    const label=original?`Отмена ${original.type==='debt'?'долга':'оплаты'}`:e.type==='payment'?'Принята оплата':'Записан долг';
    const sign=original?(original.type==='debt'?'−':'+'):e.type==='payment'?'−':'+';
    return `<div data-operation-id="${esc(e.id)}" class="history-row ${cancelled?'cancelled':''}"><div><strong>${esc(c.name)}</strong><small>${label} · ${dateText(e.date)}${cancelled?' · Отменено':''}</small>${e.note?`<small>${esc(e.note)}</small>`:''}${e.due?`<small>Вернуть до ${dateText(e.due)}</small>`:''}</div><div class="history-amount ${e.type}"><strong>${sign}${rub(e.amount)}</strong></div></div>`;
  }).join('');
}
const historyForm = $('#history-filters');
const historyControls = historyForm.elements;
for(const field of [historyControls.from,historyControls.to])field.max=today();
const historyExport = $('#history-export');
let currentHistoryPage = 0;

function historySelection() {
  const { query, kind, from, to, clientId } = historyControls;
  const rangeError = Boolean((from.value && to.value && from.value > to.value)||from.value>today()||to.value>today());
  return {
    rangeError,
    entries: rangeError ? [] : filterHistory(book, {
      query: query.value, kind: kind.value, from: from.value, to: to.value, clientId: clientId.value,
    }),
  };
}

function refreshClientSelect(select,label){
  const current=select.value;
  select.innerHTML='<option value="">'+label+'</option>'+book.clients.map(c=>'<option value="'+esc(c.id)+'">'+esc(c.name)+'</option>').join('');
  select.value=book.clients.some(c=>c.id===current)?current:'';
}
function openHistoryScope(clientId='',range=null){
  historyForm.reset();historyControls.clientId.value=clientId;
  if(range){historyControls.from.value=range.from;historyControls.to.value=range.to;}
  currentHistoryPage=0;renderHistory();switchView('history');$('#history-filters').focus();
}
function renderHistory() {
  const { rangeError, entries } = historySelection();
  $('#history-error').hidden = !rangeError;
  historyControls.from.setAttribute('aria-invalid', String(rangeError));
  historyControls.to.setAttribute('aria-invalid', String(rangeError));
  $('#history-count').textContent = rangeError ? '' : `Найдено: ${entries.length} из ${book.entries.length}`;
  historyExport.disabled = !entries.length;
  const slice = historyPage(entries, currentHistoryPage);
  currentHistoryPage = slice.page;
  $('#history-pagination').hidden = rangeError || slice.pages <= 1;
  $('#history-page-status').textContent = `Страница ${slice.page + 1} из ${slice.pages}`;
  $('#history-newer').disabled = slice.page === 0;
  $('#history-older').disabled = slice.page + 1 >= slice.pages;
  $('#history').innerHTML = rangeError ? '' : entries.length || !book.entries.length
    ? historyRows(slice.entries)
    : '<div class="empty"><p>По этим фильтрам ничего не найдено.</p></div>';
}

historyForm.addEventListener('submit', event => event.preventDefault());
historyForm.addEventListener('input', () => { currentHistoryPage = 0; renderHistory(); });
$('#history-newer').onclick = () => { currentHistoryPage--; renderHistory(); };
$('#history-older').onclick = () => { currentHistoryPage++; renderHistory(); };
$('#history-reset').addEventListener('click', () => {
  historyForm.reset();
  currentHistoryPage = 0;
  renderHistory();
});
historyExport.addEventListener('click', () => {
  const { entries } = historySelection();
  if (entries.length) exportHistoryCsv([...entries].reverse(), true);
});

const demoGuide = $('#demo-guide');
const demoPayment = $('#demo-payment');
const demoOperation = $('#demo-operation');
let demoCustomer;
let demoEntry = false;
let lastDemoPayment = null;
let training = null;
let trainingEntry = false;

function renderDemoOperation() {
  const payment = lastDemoPayment
    ? activeEntries(book).find(entry => entry.id === lastDemoPayment.id)
    : null;
  if (!payment) lastDemoPayment = null;
  demoOperation.hidden = !payment;
  $('#demo-result').hidden = !payment;
  if (payment) {
    $('#demo-result-summary').textContent = `Записано ${rub(payment.amount)}. Остаток после оплаты — ${rub(lastDemoPayment.remaining)}.`;
  }
}

function showPaymentOperation(paymentId) {
  if (!activeEntries(book).some(entry => entry.id === paymentId && entry.type === 'payment')) return false;
  historyForm.reset();
  const index = book.entries.findIndex(entry => entry.id === paymentId);
  currentHistoryPage = Math.floor((book.entries.length - 1 - index) / HISTORY_PAGE_SIZE);
  switchView('history');
  renderHistory();
  const row = $$('#history [data-operation-id]').find(item => item.dataset.operationId === paymentId);
  if (!row) return false;
  row.tabIndex = -1;
  row.focus({ preventScroll: true });
  row.scrollIntoView({ block: 'center' });
  return true;
}
demoOperation.onclick = () => {
  if (lastDemoPayment) showPaymentOperation(lastDemoPayment.id);
};

$('#demo-return').onclick = () => {
  switchView('book');
  demoOperation.focus();
};
function renderDemoGuide(clients) {
  demoGuide.hidden = false;
  demoCustomer = clients.find(client => client.id === 'demo-0' && client.balance > 1)
    ?? clients.find(client => client.balance > 1);
  const copy = $('#demo-guide-description');
  if (demoCustomer) {
    copy.textContent = `У клиента ${demoCustomer.name} остаток ${rub(demoCustomer.balance)}. Отметьте частичную оплату и посмотрите, сколько останется.`;
  } else {
    copy.textContent = 'В этой книге больше нет долга, который можно погасить частично. Начните пример заново, чтобы повторить.';
  }
  demoPayment.disabled = !demoCustomer||!demoCapacity(book).entries;
}

function openGuidePayment(fromTraining = false) {
  if (!demoCustomer || demoPayment.disabled || writing || $('dialog[open]')) return;
  const amount = Math.min(100_000, Math.floor(demoCustomer.balance / 2));
  openEntry(demoCustomer.id, 'payment', { fromDemoGuide: true, fromTraining, returnFocus: fromTraining ? '#training-action' : null });
  if (!entryDialog.open) return;
  entryAmount.value = (amount / 100).toFixed(2).replace('.', ',');
  updateEntryBalance();
}
demoPayment.onclick = () => openGuidePayment();

// The optional training holds only UI state. All writes still use the existing
// confirmed entry form, bounded ledger, validation and render path.
const trainingPanel = $('#training-panel');
const trainingAction = $('#training-action');
const trainingStart = $('#training-start');
function trainingPayment() {
  return training?.paymentId
    ? activeEntries(book).find(entry => entry.id === training.paymentId && entry.type === 'payment')
    : null;
}
function renderTraining() {
  trainingPanel.hidden = !training;
  trainingStart.disabled = Boolean(training);
  trainingStart.setAttribute('aria-hidden',String(Boolean(training)));
  $('#training-history-next').hidden = training?.step !== 3;
  if (!training) return;
  const feedback = $('#training-feedback');
  const payment = trainingPayment();
  if (training.paymentId && !payment) {
    training = { step: 1, paymentId: null, notice: 'Учебная оплата отменена. Запишите новую, чтобы продолжить.' };
    $('#training-history-next').hidden = true;
  }
  const descriptions = {
    1: ['Запишите тестовую оплату', 'Выберите предложенную сумму или измените её. Подтвердите оплату в форме — до подтверждения книга не изменится.', 'Открыть форму оплаты'],
    2: ['Найдите запись в истории', 'Оплата записана. Откройте именно эту операцию, чтобы сверить сумму и клиента.', 'Найти учебную оплату'],
    3: ['Посмотрите статистику клиента', 'Операция найдена. Откройте статистику того же клиента за день учебной оплаты.', 'Открыть статистику'],
    4: ['Обучение завершено', 'Вы записали оплату, нашли её в истории и открыли статистику клиента. Можно продолжить знакомство с книгой.', 'Вернуться к книге'],
  };
  const [title, description, action] = descriptions[training.step];
  $('#training-progress').textContent = training.step === 4 ? '3 из 3 · завершено' : 'Шаг ' + training.step + ' из 3';
  $('#training-title').textContent = title;
  $('#training-description').textContent = description;
  trainingAction.textContent = action;
  trainingAction.disabled = training.step === 1 && demoPayment.disabled;
  feedback.textContent = trainingAction.disabled
    ? 'Нет доступной тестовой оплаты. Сбросьте демо, чтобы восстановить пример.'
    : training.notice || (payment ? 'Записано: ' + rub(payment.amount) + ' · текущий остаток клиента: ' + rub(balance(book, payment.clientId)) : '');
  feedback.hidden = !feedback.textContent;
}
function startTraining() {
  if (writing || $('dialog[open]')) return;
  dismissScenario();
  training = { step: 1, paymentId: null };
  switchView('book');
  renderTraining();
  scenarioFocus('#training-title');
}
function closeTraining() {
  if (writing || $('dialog[open]')) return;
  training = null;
  trainingEntry = false;
  renderTraining();
  scenarioFocus('#training-start');
}
trainingStart.onclick = startTraining;
$('#training-close').onclick = closeTraining;
trainingAction.onclick = () => {
  if (!training || writing || $('dialog[open]')) return;
  if (training.step === 1) {
    switchView('book');
    openGuidePayment(true);
    return;
  }
  const payment = trainingPayment();
  if (!payment) { renderTraining(); return; }
  if (training.step === 2) {
    if (showPaymentOperation(payment.id)) {
      training.step = 3;
      renderTraining();
    }
  } else if (training.step === 3) {
    const day = localDay(payment.date);
    $('#stats-period').value = day === today() ? 'today' : 'custom';
    if (day !== today()) { $('#stats-from').value = day; $('#stats-to').value = day; }
    $('#stats-client').value = payment.clientId;
    statistics.selectSection('summary');
    switchView('statistics');
    training.step = 4;
    renderTraining();
    scenarioFocus('#stats-period');
  } else {
    switchView('book');
    closeTraining();
  }
};
$('#demo-restart').onclick = () => {
  $('#confirm-dialog').showModal();
};
$('#training-history-next').onclick = () => { if (training?.step === 3) trainingAction.click(); };

let quickKind='debt';
function renderQuickActions(overview=debtOverview(book)){
  const select=$('#quick-client'),selected=select.value,capacity=demoCapacity(book);
  const clients=book.clients.filter(c=>quickKind==='debt'||overview.get(c.id).balance>0);
  select.innerHTML=clients.map(c=>'<option value="'+esc(c.id)+'">'+esc(c.name)+' — '+esc(rub(overview.get(c.id).balance))+'</option>').join('');
  if(clients.some(c=>c.id===selected))select.value=selected;
  $('#quick-continue').disabled=!select.value||!capacity.entries;
  $('#quick-new').disabled=!capacity.clients;
  $('#quick-payment').disabled=!capacity.entries||!book.clients.some(c=>overview.get(c.id).balance>0);
  $('#quick-debt').disabled=!capacity.entries;
  $('#quick-empty').hidden=clients.length>0&&capacity.entries>0;
  $('#quick-empty').textContent=capacity.entries?'Нет подходящих клиентов.':'Лимит операций достигнут. Начните демо заново.';
}
function openQuick(kind){
  quickKind=kind;renderQuickActions();
  $('#quick-title').textContent=kind==='debt'?'Записать долг':'Принять оплату';
  $('#quick-new').hidden=kind==='payment';
  $('#quick-dialog').showModal();
}
$('#quick-client').onchange=()=>$('#quick-continue').disabled=!$('#quick-client').value||!demoCapacity(book).entries;
$('#quick-debt').onclick=()=>openQuick('debt');
$('#quick-payment').onclick=()=>openQuick('payment');
$('#quick-continue').onclick=()=>{const id=$('#quick-client').value;if(!id)return;$('#quick-dialog').close();openEntry(id,quickKind,{returnFocus:'#quick-'+quickKind})};
$('#quick-new').onclick=()=>{$('#quick-dialog').close();openClient()};
function render(){
  $('#mode-label').textContent='ДЕМО · ВЫМЫШЛЕННЫЕ ДАННЫЕ';$('#mode-label').classList.add('demo');
  const summary = debtOverview(book);
  const items = book.clients.map(client => ({ ...client, ...summary.get(client.id) }));
  renderDemoGuide(items);
  renderDemoOperation();
  renderTraining();
  const total = field => rub(items.reduce((sum, client) => sum + client[field], 0));
  $('#total').textContent = total('balance');
  $('#overdue').textContent = total('overdue');
  $('#due-soon').textContent = total('soon');
  $('#active-count').textContent = `Должников: ${items.filter(client => client.balance > 0).length}`;
  $('#paid-month').textContent=rub(monthlyPayments(book));
  $('#client-count').textContent = book.clients.length;
  renderQuickActions(summary);
  const capacity=demoCapacity(book);
  $('#add-client').disabled=!capacity.clients;
  $('#demo-capacity').textContent='Можно добавить: '+capacity.clients+' клиентов · '+capacity.entries+' операций. После сброса лимиты восстановятся.';
  $('#demo-capacity').hidden=capacity.clients>5&&capacity.entries>10;
  $('#book-capacity').hidden=capacity.entries>10;
  $('#book-capacity').textContent=capacity.entries?'Осталось тестовых операций: '+capacity.entries+'.':'Лимит операций достигнут. Начните демо заново.';
  renderClients(items);
  refreshClientSelect($('#history-client'),'Все клиенты');refreshClientSelect($('#book-client'),'Все клиенты');
  renderHistory();
  statistics.refreshClients();
  renderStats();
  renderDates();
  if(!$('#view-collections').hidden)renderCollections();
  $('#book-note').textContent='Это интерактивный пример Android-приложения. Изменения живут только до перезагрузки страницы; реальные данные не вводятся.';
}
function renderClients(items=null){
  const capacity=demoCapacity(book);
  if(!items){const summary=debtOverview(book);items=book.clients.map(client=>({...client,...summary.get(client.id)}));}
  $$('[data-filter]').forEach(button => {
    const selected = filter === button.dataset.filter;
    button.classList.toggle('selected', selected);
    button.setAttribute('aria-pressed', String(selected));
  });
  const q = $('#search').value.trim().toLowerCase();
  const matches = {
    all: () => true,
    debt: c => c.balance > 0,
    overdue: c => c.overdue > 0,
    soon: c => c.soon > 0,
    closed: c => c.balance === 0,
  };
  const shown = items.filter(c => `${c.name} ${c.phone}`.toLowerCase().includes(q) && matches[filter](c))
    .sort((a, b) => (filter === 'soon' ? a.soonDate.localeCompare(b.soonDate) : b.overdue - a.overdue)
      || b.balance - a.balance || a.name.localeCompare(b.name, 'ru'));
  $('#client-filter-count').textContent='Найдено: '+shown.length+' из '+book.clients.length;
  $('#client-filter-reset').hidden=filter==='all'&&!q;
  $('#clients').innerHTML=shown.length?shown.map(c=>`<div class="client-row"><button class="client-person" data-detail="${esc(c.id)}"><span class="avatar">${esc(c.name.split(/\s+/).slice(0,2).map(n=>n[0]).join(''))}</span><span><strong>${esc(c.name)}</strong><small>${esc(c.phone||'Открыть историю клиента')}</small></span></button><div class="balance">${rub(c.balance)}<small>${c.balance?'остаток долга':'всё оплачено'}</small>${deadlineNote(c)}</div><div class="status ${c.overdue?'late':''}">${c.overdue?'◷ Срок прошёл':c.balance?'Ведём учёт':'✓ Расчёт закрыт'}</div><div class="row-actions"><button class="debt" data-entry="debt" data-client="${esc(c.id)}" ${capacity.entries?'':'disabled'}>＋ В долг</button><button class="pay" data-entry="payment" data-client="${esc(c.id)}" ${c.balance&&capacity.entries?'':'disabled'}>Принять оплату</button></div></div>`).join(''):`<div class="empty"><div class="empty-symbol">д.</div><h3>${book.clients.length?'Ничего не найдено':'Начните с первого клиента'}</h3><p>${book.clients.length?'Попробуйте другое имя или измените фильтр.':'Добавьте имя, запишите сумму — остаток посчитается автоматически.'}</p>${book.clients.length?'':'<button class="secondary" id="empty-add">＋ Добавить клиента</button>'}</div>`;
  $('#empty-add')?.addEventListener('click',openClient);$$('[data-entry]').forEach(b=>b.onclick=()=>openEntry(b.dataset.client,b.dataset.entry));$$('[data-detail]').forEach(b=>b.onclick=()=>openDetail(b.dataset.detail));

}


function renderCollections(){
  const overview=debtOverview(book),items=book.clients.map(c=>({...c,...overview.get(c.id)}));
  $('#collection-overdue').textContent=rub(items.reduce((n,c)=>n+c.overdue,0));
  $('#collection-soon').textContent=rub(items.reduce((n,c)=>n+c.soon,0));
  const shown=collectionRows(items,$('#collection-search').value,$('#collection-mode').value),capacity=demoCapacity(book);
  $('#collection-count').textContent='Должников: '+shown.length;
  $('#collection-list').innerHTML=shown.length?shown.map(c=>'<article class="card collection-row"><div><button type="button" class="collection-name" data-collection-client="'+esc(c.id)+'">'+esc(c.name)+'</button><p class="muted">'+(c.overdue?'Просрочено '+rub(c.overdue):c.soon?'За 7 дней '+rub(c.soon):'Без срочного срока')+'</p></div><strong>'+rub(c.balance)+'</strong><button type="button" class="primary collection-pay" data-collection-pay="'+esc(c.id)+'" '+(capacity.entries?'':'disabled')+'>Принять оплату</button></article>').join(''):'<p class="empty">Нет должников по выбранным условиям.</p>';
  $$('[data-collection-client]').forEach(b=>b.onclick=()=>openDetail(b.dataset.collectionClient));
  $$('[data-collection-pay]').forEach(b=>b.onclick=()=>openEntry(b.dataset.collectionPay,'payment'));
}
$('#collection-search').oninput=renderCollections;
$('#collection-mode').onchange=renderCollections;
let dateKind='debt',dateMode='list',dateSelected=today(),dateMonth=dateSelected.slice(0,7);
function renderDates(){
  const from=$('#book-from').value,to=$('#book-to').value,clientId=$('#book-client').value;
  const invalid=!!((from&&to&&from>to)||(from&&from>today())||(to&&to>today()));
  const groups=invalid?[]:bookDays(book,dateKind,{from,to,clientId});
  $('#book-filter-error').hidden=!invalid;
  $('#book-from').setAttribute('aria-invalid',String(invalid));$('#book-to').setAttribute('aria-invalid',String(invalid));
  const filtered=!!(from||to||clientId);
  $('#book-filter-status').hidden=!filtered||invalid;
  $('#book-filter-status').textContent='По фильтру: '+rub(groups.reduce((sum,g)=>sum+g.total,0))+' · записей '+groups.reduce((sum,g)=>sum+g.entries.length,0);
  for(const [id,active] of [['dates-debt',dateKind==='debt'],['dates-payment',dateKind==='payment'],['dates-list',dateMode==='list'],['dates-calendar',dateMode==='calendar']])$('#'+id).setAttribute('aria-pressed',String(active));
  $('#calendar-panel').hidden=dateMode!=='calendar';$('#week-grid').hidden=dateMode==='calendar';$('#dates-list').hidden=dateMode==='list';$('#dates-calendar').hidden=dateMode==='calendar';$('#dates-heading').textContent=dateKind==='payment'?'Полученные оплаты':'Записи по датам';
  const counts=new Map(groups.map(g=>[g.day,g.entries.length]));
  $('#calendar-month').textContent=monthDate.format(new Date(dateMonth+'-01T12:00:00'));
  const monday=new Date(dateSelected+'T12:00:00Z');monday.setUTCDate(monday.getUTCDate()-(monday.getUTCDay()+6)%7);
  const week=Array.from({length:7},(_,i)=>{const d=new Date(monday);d.setUTCDate(d.getUTCDate()+i);return d.toISOString().slice(0,10)});
  $('#calendar-next').disabled=dateMode==='calendar'?dateMonth>=today().slice(0,7):week.at(-1)>=today();
  const weekdays=['пн','вт','ср','чт','пт','сб','вс'];
  const dateDescription=(day,id)=>'<span hidden id="'+id+'">'+dateText(day)+', записей: '+(counts.get(day)||0)+'</span>';
  $('#week-grid').innerHTML=week.map((day,i)=>{
    const number=Number(day.slice(-2)),count=counts.get(day)||'—',id='week-date-description-'+day;
    return '<button type="button" class="calendar-day week-day" data-day="'+day+'" aria-describedby="'+id+'" aria-pressed="'+(day===dateSelected)+'" '+(day>today()?'disabled':'')+'><small>'+weekdays[i]+'</small> <strong>'+number+'</strong> <small>'+count+'</small>'+dateDescription(day,id)+'</button>';
  }).join('');
  $('#calendar-grid').innerHTML=['Пн','Вт','Ср','Чт','Пт','Сб','Вс'].map(x=>'<span class="calendar-weekday">'+x+'</span>').join('')+
    calendarDays(dateMonth).map(day=>{
      if(!day)return '<span></span>';
      const number=Number(day.slice(-2)),count=counts.get(day),id='month-date-description-'+day;
      return '<button type="button" class="calendar-day" data-day="'+day+'" aria-describedby="'+id+'" aria-pressed="'+(day===dateSelected)+'" '+(day>today()?'disabled':'')+'>'+number+(counts.has(day)?' <small>'+count+'</small>':'')+dateDescription(day,id)+'</button>';
    }).join('');
  const panel=$('#date-entries'),opened=new Set([...panel.querySelectorAll('details[open]')].map(x=>x.dataset.date));
  if(invalid)panel.textContent='Исправьте даты фильтра.';
  else if(dateMode==='calendar'||dateMode==='day'){const g=groups.find(g=>g.day===dateSelected);panel.innerHTML='<h3>'+dateText(dateSelected)+'</h3><p>Действительные записи: '+rub(g?.total||0)+'</p>'+historyRows(g?.entries||[])}
  else panel.innerHTML=groups.length?groups.map(g=>'<details class="date-group" data-date="'+g.day+'" '+(opened.has(g.day)?'open':'')+'><summary><span>'+dateText(g.day)+' · '+g.entries.length+' зап.</span><strong>'+rub(g.total)+'</strong></summary>'+historyRows(g.entries)+'</details>').join(''):'<p>Нет записей.</p>';
  $$('[data-day]').forEach(b=>b.onclick=()=>{dateSelected=b.dataset.day;dateMonth=dateSelected.slice(0,7);if(dateMode!=='calendar')dateMode='day';renderDates();$$('[data-day]').find(x=>x.dataset.day===dateSelected&&!x.closest('[hidden]'))?.focus()});
}
function moveMonth(delta){const d=new Date((dateMode==='calendar'?dateMonth+'-01':dateSelected)+'T12:00:00Z');if(dateMode==='calendar')d.setUTCMonth(d.getUTCMonth()+delta);else d.setUTCDate(d.getUTCDate()+7*delta);dateSelected=[d.toISOString().slice(0,10),today()].sort()[0];dateMonth=dateSelected.slice(0,7);renderDates()}
$('#dates-debt').onclick=()=>{dateKind='debt';renderDates()};
$('#dates-payment').onclick=()=>{dateKind='payment';renderDates()};
$('#dates-list').onclick=()=>{dateMode='list';renderDates()};
$('#dates-calendar').onclick=()=>{dateMode='calendar';renderDates()};
$('#calendar-prev').onclick=()=>moveMonth(-1);
$('#calendar-next').onclick=()=>moveMonth(1);
$('#calendar-today').onclick=()=>{dateSelected=today();dateMonth=dateSelected.slice(0,7);if(dateMode!=='calendar')dateMode='day';renderDates()};
for(const field of ['book-from','book-to'])$('#'+field).max=today();
for(const field of ['book-client','book-from','book-to'])$('#'+field).onchange=renderDates;
$('#book-filter-reset').onclick=()=>{$('#book-client').value='';$('#book-from').value='';$('#book-to').value='';renderDates()};
const statistics=bindStatistics({queryOne:$, queryAll:$$, getBook:()=>book, rub, esc, dateText, openHistoryScope});
function renderStats(){statistics.render();}

function openClient(){
  if(writing)return;
  if(!demoCapacity(book).clients)return toast('Лимит клиентов достигнут. Начните демо заново.');
  $('#client-form').reset();
  $('#client-dialog .dialog-error').hidden=true;
  $('#client-form [name=name]').value='Демо-клиент '+(book.clients.length+1);
  $('#client-submit-debt').disabled=!demoCapacity(book).entries;
  $('#client-dialog').showModal();
}
$('#add-client').onclick=()=>openClient();
$('#client-form').onsubmit=async e=>{e.preventDefault();if(writing)return;try{
  const name='Демо-клиент '+(book.clients.length+1),newClientId=id();
  await save({...book,clients:[...book.clients,{id:newClientId,name,phone:''}]});
  const addDebt=e.submitter?.id==='client-submit-debt';
  $('#client-dialog').close();
  if(addDebt)openEntry(newClientId,'debt');else toast('Карточка клиента создана.');
}catch(err){toast(err.message);}};
const entryDialog = $('#entry-dialog');
const entryForm = $('#entry-form');
const entryAmount = entryForm.elements.amount;
const entrySubmit = $('#entry-submit');
const entryError = $('#entry-error');
const paymentActions = $('#payment-actions');
const paymentRemaining = $('#payment-remaining');
const fullPayment = $('#full-payment');

function updateEntryBalance() {
  const current = balance(book, entryClient);
  $('#entry-balance').textContent = 'Текущий остаток: ' + rub(current);
  fullPayment.disabled = current <= 0 || current > MAX_AMOUNT;
  paymentRemaining.textContent = '';
  entryAmount.removeAttribute('aria-invalid');
  if (!entryAmount.value.trim()) return;
  try {
    const {remaining}=previewOperation(entryAmount.value,current,entryType);
    paymentRemaining.textContent = entryType==='debt' ? 'После записи: '+rub(remaining)
      : remaining === 0 ? 'После оплаты: долг закрыт.' : 'После оплаты останется: ' + rub(remaining);
  } catch (error) {
    entryAmount.setAttribute('aria-invalid', 'true');
    paymentRemaining.textContent = error.message;
  }
}

let entryReturnToDetail=false,entryReturnFocus=null;
function openEntry(clientId, type, { fromDemoGuide = false, fromTraining = false, returnToDetail = false, returnFocus = null } = {}) {
  if(writing)return;
  if(!book.clients.some(c=>c.id===clientId))return toast('Клиент больше не найден.');
  if(!demoCapacity(book).entries)return toast('Лимит операций достигнут. Начните демо заново.');
  if(type==='payment'&&balance(book,clientId)<=0)return toast('У клиента нет долга.');
  const active=document.activeElement;
  entryReturnFocus=returnFocus || (active?.id?'#'+CSS.escape(active.id):active?.dataset.entry?'[data-entry="'+CSS.escape(type)+'"][data-client="'+CSS.escape(clientId)+'"]':active?.dataset.collectionPay?'[data-collection-pay="'+CSS.escape(clientId)+'"]':null);
  demoEntry = fromDemoGuide;
  trainingEntry = fromTraining;
  entryReturnToDetail=returnToDetail;
  entryClient = clientId;
  entryType = type;
  const client = book.clients.find(item => item.id === clientId);
  entryForm.reset();
  paymentRemaining.textContent = '';
  entryError.hidden = true;
  $('#entry-client').textContent = client.name;
  $('#entry-title').textContent = type === 'debt' ? 'Записать долг' : 'Принять оплату';
  $('#due-label').hidden = type === 'payment';
  paymentActions.hidden = type !== 'payment';
  entryAmount.removeAttribute('aria-invalid');
  entrySubmit.textContent = type === 'debt' ? 'Записать долг' : 'Сохранить оплату';
  updateEntryBalance();
  entryDialog.showModal();
  entryAmount.focus();
}

entryAmount.addEventListener('input', () => {
  entryError.hidden = true;
  updateEntryBalance();
});

fullPayment.onclick = () => {
  const current = balance(book, entryClient);
  if (current <= 0 || current > MAX_AMOUNT) return;
  entryAmount.value = Math.floor(current / 100) + ',' + String(current % 100).padStart(2, '0');
  entryError.hidden = true;
  updateEntryBalance();
};

entryForm.onsubmit = async event => {
  event.preventDefault();
  if (!entryDialog.open || entrySubmit.disabled || writing) return;
  entryError.hidden = true;

  const fields = new FormData(entryForm);
  let amount;
  try {
    amount = previewOperation(fields.get('amount'), balance(book, entryClient),entryType).amount;
  } catch (error) {
    entryAmount.setAttribute('aria-invalid', 'true');
    entryError.textContent = error.message;
    entryError.hidden = false;
    entryAmount.focus();
    return;
  }

  entrySubmit.disabled = true;
  try {
    const operation = {
      id: id(), clientId: entryClient, type: entryType, amount,
      date: new Date().toISOString(), due: entryType === 'debt' ? fields.get('due') : '',
      note: entryType === 'debt' ? 'Демо: покупка в долг' : 'Демо: оплата',
    };
    await save(addEntry(book, operation));
    entryDialog.close();
    if (demoEntry) {
      lastDemoPayment = { id: operation.id, remaining: balance(book, operation.clientId) };
      renderDemoOperation();
      if (trainingEntry && training?.step === 1 && operation.type === 'payment') {
        training = { step: 2, paymentId: operation.id };
        renderTraining();
        scenarioFocus('#training-action');
      } else {
        demoOperation.focus();
      }
    }
    trainingEntry = false;
    if(entryReturnToDetail)openDetail(entryClient);
    else if(!demoEntry)focusEntryOrigin();
    toast(entryType === 'debt' ? 'Долг записан.' : 'Оплата сохранена. Остаток пересчитан.');
  } catch (error) {
    entryError.textContent = error.message;
    entryError.hidden = false;
  } finally {
    entrySubmit.disabled = false;
  }
};
function openDetail(clientId){
  detailId=clientId;const c=book.clients.find(c=>c.id===clientId),last=activeEntries(book).filter(e=>e.clientId===clientId).at(-1);
  if(!c)return toast('Клиент больше не найден.');
  $('#detail-name').textContent=c.name;
  const capacity=demoCapacity(book),current=balance(book,clientId);
  $('#detail-balance').textContent='Остаток: '+rub(current);$('#detail-payment').disabled=current<=0||!capacity.entries;
  $('#detail-debt').disabled=!capacity.entries;
  $('#detail-content').innerHTML=`<h3>История клиента</h3><p>${esc(prefs.shop)} · ${esc(c.phone)} · Выписка на ${dateText(today())} · ДЕМО</p><p class="muted">Долги и оплаты из книги магазина. Не является кассовым чеком.</p>${historyRows(book.entries.filter(e=>e.clientId===clientId))}`;
  $('#detail-reverse').disabled=!last||!capacity.entries;$('#detail-dialog').showModal();
}
$('#detail-debt').onclick=()=>{if(writing)return;$('#detail-dialog').close();openEntry(detailId,'debt',{returnToDetail:true})};
$('#detail-payment').onclick=()=>{if(writing)return;$('#detail-dialog').close();openEntry(detailId,'payment',{returnToDetail:true})};
$('#detail-history').onclick=()=>{if(writing)return;$('#detail-dialog').close();openHistoryScope(detailId)};
$('#detail-statistics').onclick=()=>{if(writing)return;$('#detail-dialog').close();$('#stats-client').value=detailId;switchView('statistics');statistics.selectSection('summary');$('#stats-client').focus()};
$('#detail-reverse').onclick=()=>{
  const e=activeEntries(book).filter(e=>e.clientId===detailId).at(-1);if(!e)return;
  reverseEntryId=e.id;$('#detail-dialog').close();$('#reverse-form').reset();$('#reverse-dialog .dialog-error').hidden=true;
  const after=balance(book,detailId)+(e.type==='debt'?-e.amount:e.amount);
  $('#reverse-description').textContent=`${book.clients.find(c=>c.id===detailId).name}: ${e.type==='debt'?'долг':'оплата'} ${rub(e.amount)} от ${dateText(e.date)}. Остаток после отмены: ${rub(after)}.`;
  $('#reverse-dialog').showModal();
};
$('#reverse-form').onsubmit=async e=>{e.preventDefault();if(writing)return;try{
  const original=book.entries.find(e=>e.id===reverseEntryId),reason='Демо: ошибочная запись';if(!original||!reason)throw Error('Укажите причину отмены.');
  await save(addEntry(book,{id:id(),clientId:original.clientId,type:'reversal',amount:original.amount,date:new Date().toISOString(),due:'',note:reason,reverses:original.id}));
  $('#reverse-dialog').close();openDetail(original.clientId);
}catch(err){toast(err.message);}};
function focusEntryOrigin(){
  const target=entryReturnFocus?$(entryReturnFocus):null;
  if(target&&!target.disabled&&target.getClientRects().length)target.focus({preventScroll:true});
  else if(!$('#view-clients').hidden)$('#client-panel').focus({preventScroll:true});
  else if(!$('#view-collections').hidden)$('#collection-search').focus({preventScroll:true});
  else if(!$('#view-book').hidden)$('#book-title').focus({preventScroll:true});
}
function dismissDialog(dialog){
  if(writing)return;
  dialog.close();
  if(dialog===entryDialog){
    trainingEntry = false;
    if(entryReturnToDetail){openDetail(entryClient);$('#detail-'+entryType).focus();}
    else focusEntryOrigin();
  }
  if(dialog.id==='reverse-dialog'){openDetail(detailId);$('#detail-reverse').focus();}
}
$('#print-statement').onclick=()=>window.print();
$$('[data-close]').forEach(b=>b.onclick=()=>dismissDialog(b.closest('dialog')));
$$('dialog').forEach(dialog=>dialog.addEventListener('cancel',event=>{
  if(writing||dialog===entryDialog||dialog.id==='reverse-dialog'){event.preventDefault();dismissDialog(dialog);}
}));
function exportHistoryCsv(entries, filtered = false) {
  download(`dolgbook-${mode}${filtered ? '-history' : ''}-${today()}.csv`, historyCsv(book, entries, filtered), 'text/csv;charset=utf-8');
  toast('CSV передан браузеру для скачивания.');
}
const {refreshLegacyBackups} = bindLegacyExport({$, dateText, toast});
$('#confirm-cancel').onclick=()=>$('#confirm-dialog').close();
$('#confirm-import').onclick=()=>{$('#confirm-dialog').close();resetDemo();};
let prefs={shop:'Демо-магазин',tablet:false};
function applyPrefs(){document.body.classList.toggle('tablet-mode',prefs.tablet);$('#tablet-mode').setAttribute('aria-pressed',String(prefs.tablet));$('#tablet-mode').textContent=prefs.tablet?'Обычный режим':'Крупный режим';$('#shop-title').textContent=prefs.shop;}
$('#tablet-mode').onclick=()=>{prefs.tablet=!prefs.tablet;applyPrefs();};
// Entry URLs are an allowlisted navigation hint, never a financial instruction.
const scenarioDefinitions = new Map([
  ['debt', {view:'book',title:"Записать долг",description:"Выберите вымышленного клиента и внесите сумму покупки. Остаток изменится только после подтверждения.",action:"Записать долг"}],
  ['payment', {view:'book',title:"Отметить оплату",description:"Попробуйте частичный возврат долга с предложенной тестовой суммой.",action:"Попробовать оплату"}],
  ['deadlines', {view:'collections',title:"Проверить сроки",description:"Открыт рабочий список просроченных долгов. Можно переключиться на ближайшие семь дней.",action:"Ближайшие 7 дней"}],
  ['history', {view:'history',title:"Найти операцию",description:"Выберите клиента, период или тип операции в фильтрах истории.",action:"К фильтрам"}],
  ['calendar', {view:'book',title:"Книга по датам",description:"Выберите день календаря, затем переключитесь между долгами и оплатами.",action:"К календарю"}],
  ['statistics', {view:'statistics',title:"Открыть статистику",description:"Выберите период и клиента, изучите динамику и рейтинг должников.",action:"К показателям"}],
]);
let activeScenario = null;
function dismissScenario(){
  activeScenario = null;
  $('#scenario-panel').hidden = true;
  const url = new URL(location.href);
  if(url.searchParams.has('scenario')){
    url.searchParams.delete('scenario');
    history.replaceState(history.state,'',url);
  }
}
function scenarioFocus(selector){
  const element=$(selector);
  if(!element)return;
  element.scrollIntoView({block:'center'});
  element.focus({preventScroll:true});
}
function enterScenario(){
  const url=new URL(location.href);
  const values=url.searchParams.getAll('scenario');
  const key=values.length===1?values[0]:'';
  const config=scenarioDefinitions.get(key);
  const requestedView=url.hash.slice(1);
  if (key === 'training' && (!requestedView || requestedView === 'book')) {
    startTraining();
    return;
  }
  if(!config || (requestedView && requestedView!==config.view)){
    if(values.length)dismissScenario();
    switchView(requestedView||'book');
    return;
  }
  activeScenario=key;
  if(key==='deadlines'){$('#collection-mode').value='overdue';$('#collection-search').value='';}
  if(key==='calendar'){dateMode='calendar';renderDates();}
  url.hash=config.view;
  history.replaceState(history.state,'',url);
  switchView(config.view);
  $('#scenario-title').textContent=config.title;
  $('#scenario-description').textContent=config.description;
  $('#scenario-action').textContent=config.action;
  $('#scenario-panel').hidden=false;
}
$('#scenario-dismiss').onclick=()=>{dismissScenario();scenarioFocus('#switch-mode');};
$('#scenario-action').onclick=()=>{
  const config=scenarioDefinitions.get(activeScenario);
  if(!config)return;
  switchView(config.view);
  switch(activeScenario){
    case 'debt': if(!$('#quick-dialog').open)openQuick('debt'); break;
    case 'payment': if(!$('#entry-dialog').open)demoPayment.click(); break;
    case 'deadlines': $('#collection-mode').value='soon';renderCollections();scenarioFocus('#collection-mode');break;
    case 'history': scenarioFocus('#history-filters');break;
    case 'calendar': dateMode='calendar';renderDates();scenarioFocus('#dates-calendar');if($('#dates-calendar').hidden)scenarioFocus('#calendar-today');break;
    case 'statistics': scenarioFocus('#stats-period');break;
  }
};
applyPrefs();load();enterScenario();
