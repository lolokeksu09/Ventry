export const MAX_AMOUNT = 100000000000;
export const DEMO_LIMITS = Object.freeze({clients:30, entries:100});
export function localDay(timestamp) {
  if (/^\d{4}-\d{2}-\d{2}$/.test(timestamp)) return timestamp;
  const d = new Date(timestamp);
  return [String(d.getFullYear()).padStart(4,'0'),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
}
export function demoCapacity(book) {
  return {clients:Math.max(0,DEMO_LIMITS.clients-book.clients.length),entries:Math.max(0,DEMO_LIMITS.entries-book.entries.length)};
}
export function checkDemoCapacity(book) {
  if (book.clients.length > DEMO_LIMITS.clients || book.entries.length > DEMO_LIMITS.entries)
    throw Error('Лимит демонстрации достигнут. Начните пример заново.');
}
export function previewOperation(value, current, kind) {
  if (!Number.isSafeInteger(current) || current < 0 || !['debt','payment'].includes(kind)) throw Error('Некорректная операция.');
  const amount=moneyToCents(value);
  if (kind==='payment' && amount>current) throw Error('Оплата превышает остаток долга.');
  const remaining=current+(kind==='debt'?amount:-amount);
  if (!Number.isSafeInteger(remaining)) throw Error('Слишком большой остаток для точного расчёта.');
  return {amount,remaining};
}
export function monthlyPayments(book, day=today()) {
  const month=day.slice(0,7);
  return activeEntries(book).filter(e=>e.type==='payment' && localDay(e.date).slice(0,7)===month && localDay(e.date)<=day).reduce((sum,e)=>sum+e.amount,0);
}
export function today() { const d=new Date(); return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`; }
export function moneyToCents(value) {
  const s=String(value).trim().replace(/\s/g,'').replace(',','.');
  if(!/^\d{1,10}(?:\.\d{1,2})?$/.test(s)) throw Error('Введите сумму больше нуля, до двух знаков после запятой.');
  const [a,b='']=s.split('.'); const n=Number(a)*100+Number(b.padEnd(2,'0'));
  if(!Number.isSafeInteger(n)||n<=0||n>MAX_AMOUNT) throw Error('Сумма должна быть от 0,01 до 1 000 000 000 ₽.');
  return n;
}
export function activeEntries(book){const reversed=new Set(book.entries.filter(e=>e.type==='reversal').map(e=>e.reverses));return book.entries.filter(e=>e.type!=='reversal'&&!reversed.has(e.id));}
export const balance=(book,id)=>activeEntries(book).filter(e=>e.clientId===id).reduce((n,e)=>n+(e.type==='debt'?e.amount:-e.amount),0);
function upcomingCutoff(date) {
  const last = new Date(date + 'T12:00:00Z');
  last.setUTCDate(last.getUTCDate() + 6);
  return last.toISOString().slice(0, 10);
}

export function debtOverview(book, date = today()) {
  const lastDay = upcomingCutoff(date);
  const groups = new Map(book.clients.map(client => [client.id, { debts: [], paid: 0 }]));
  for (const entry of activeEntries(book)) {
    const group = groups.get(entry.clientId);
    if (entry.type === 'payment') group.paid += entry.amount;
    else group.debts.push(entry);
  }
  const summary = new Map();
  for (const [id, { debts, paid }] of groups) {
    const result = { balance: 0, overdue: 0, soon: 0, nextDue: '', soonDate: '' };
    let unallocated = paid;
    for (const entry of debts) {
      const allocated = Math.min(unallocated, entry.amount);
      unallocated -= allocated;
      const remaining = entry.amount - allocated;
      result.balance += remaining;
      if (!remaining || !entry.due) continue;
      if (!result.nextDue || entry.due < result.nextDue) result.nextDue = entry.due;
      if (entry.due < date) result.overdue += remaining;
      else if (entry.due <= lastDay) {
        result.soon += remaining;
        if (!result.soonDate || entry.due < result.soonDate) result.soonDate = entry.due;
      }
    }
    summary.set(id, result);
  }
  return summary;
}

export function overdue(book, id, date = today()) {
  return debtOverview(book, date).get(id)?.overdue ?? 0;
}
export function validateBook(book) {
  if(!book||![1,2].includes(book.version)||!Array.isArray(book.clients)||!Array.isArray(book.entries)||book.clients.length>10000||book.entries.length>100000)throw Error('Неверный формат книги. Нужна JSON-копия из этого приложения.');
  const clients=new Set(),entries=new Map(),balances=new Map(),stacks=new Map();let gross=0;
  const str=(v,max)=>typeof v==='string'&&v.length<=max;
  const validDate=v=>/^\d{4}-\d{2}-\d{2}$/.test(v)&&!Number.isNaN(Date.parse(v+'T12:00:00Z'))&&new Date(v+'T12:00:00Z').toISOString().slice(0,10)===v;
  for(const c of book.clients){if(!str(c.id,100)||!c.id||clients.has(c.id)||!str(c.name,80)||!c.name.trim()||!str(c.phone,30))throw Error('Некорректные данные клиента.');clients.add(c.id);balances.set(c.id,0);stacks.set(c.id,[]);}
  for(const e of book.entries){
    if(!str(e.id,100)||!e.id||entries.has(e.id)||!clients.has(e.clientId)||!['debt','payment','reversal'].includes(e.type)||!Number.isSafeInteger(e.amount)||e.amount<=0||e.amount>MAX_AMOUNT||!str(e.note,200)||!str(e.date,40)||Number.isNaN(Date.parse(e.date))||!str(e.due,10)||(e.due&&!validDate(e.due))||(e.type!=='debt'&&e.due))throw Error('Некорректная операция в книге.');
    let delta=e.type==='debt'?e.amount:-e.amount;
    if(e.type==='reversal'){
      const original=entries.get(e.reverses),stack=stacks.get(e.clientId);
      if(!original||original.type==='reversal'||original.clientId!==e.clientId||original.amount!==e.amount||stack.at(-1)!==original.id||!e.note.trim())throw Error('Можно отменить только последнюю действующую запись клиента. Укажите причину отмены.');
      stack.pop();delta=original.type==='debt'?-e.amount:e.amount;
    }else{if(e.reverses)throw Error('Неверная ссылка отмены.');stacks.get(e.clientId).push(e.id);}
    gross+=e.amount;if(!Number.isSafeInteger(gross))throw Error('Слишком большой оборот для точного расчёта.');entries.set(e.id,e);const n=balances.get(e.clientId)+delta;if(!Number.isSafeInteger(n)||n<0)throw Error('Оплата в книге превышает долг клиента.');balances.set(e.clientId,n);
  }
  return {version:2,clients:book.clients.map(c=>({id:c.id,name:c.name.trim(),phone:c.phone})),entries:book.entries.map(e=>({id:e.id,clientId:e.clientId,type:e.type,amount:e.amount,date:e.date,due:e.due,note:e.note,...(e.type==='reversal'?{reverses:e.reverses}:{})}))};
}
export function addEntry(book,entry){return validateBook({...book,entries:[...book.entries,entry]});}
export function demoBook(){
  const date=today(),ago=new Date();ago.setDate(ago.getDate()-4);const old=`${ago.getFullYear()}-${String(ago.getMonth()+1).padStart(2,'0')}-${String(ago.getDate()).padStart(2,'0')}`;
  const names=['Амина М.','Марат К.','Зарема А.','Руслан Б.'];
  const clients=names.map((name,i)=>({id:`demo-${i}`,name,phone:'Пример клиента'}));
  const entries=clients.map((c,i)=>({id:`d-${i}`,clientId:c.id,type:'debt',amount:[485000,270000,196000,85000][i],date:new Date(old+'T12:00:00').toISOString(),due:i===1?old:date,note:'Пример: продукты в долг'}));
  entries.push({id:'p-1',clientId:'demo-0',type:'payment',amount:150000,date:new Date().toISOString(),due:'',note:'Пример: часть оплаты'},{id:'p-2',clientId:'demo-3',type:'payment',amount:85000,date:new Date().toISOString(),due:'',note:'Пример: оплачено полностью'});
  return validateBook({version:1,clients,entries});
}
