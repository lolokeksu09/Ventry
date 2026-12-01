import {today} from './ledger.js';
import {download} from './demo-export.js';

// Owns only the read-only legacy export boundary; never writes storage.
export function bindLegacyExport({$, dateText, toast}) {
// Legacy export is read-only and independent of the demo.
const legacyKey='dolgbook-v1-own';
let legacyRequest=0;
function refreshLegacyBackups() {
  const request=++legacyRequest;
  const status=$('#legacy-status'), backupStatus=$('#legacy-backup-status'), list=$('#legacy-backups');
  list.replaceChildren();
  backupStatus.textContent='Проверяем прежние автоматические копии…';
  try {
    const raw=localStorage.getItem(legacyKey);
    $('#legacy-export').disabled=raw===null;
    status.textContent=raw===null?'Прежняя локальная книга на этом адресе не найдена.':'Найдена прежняя локальная книга. Можно скачать её, не открывая и не изменяя записи.';
  } catch {
    $('#legacy-export').disabled=true;
    status.textContent='Браузер не разрешил прочитать прежнее хранилище.';
  }
  import('./backups.js').then(({listBackups})=>{
    if(request!==legacyRequest)return null;
    return listBackups(legacyKey);
  }).then(copies=>{
    if(request!==legacyRequest||copies===null)return;
    if(!Array.isArray(copies))throw Error('Invalid legacy metadata');
    const readable=copies.filter(copy=>typeof copy?.raw==='string'&&typeof copy?.date==='string'&&!Number.isNaN(Date.parse(copy.date)));
    for(const copy of readable){
      const li=document.createElement('li'),button=document.createElement('button');
      button.type='button';button.className='secondary';
      button.textContent='Скачать копию от '+dateText(copy.date);
      button.onclick=()=>download('dolgbook-legacy-'+copy.date.replaceAll(':','-')+'.json',copy.raw,'application/json');
      li.append(button);list.append(li);
    }
    backupStatus.textContent=(readable.length?'Доступно копий: '+readable.length+'.':'Прежние автоматические копии не найдены.')+(readable.length!==copies.length?' Некоторые копии имеют некорректные метаданные.':'');
  }).catch(()=>{if(request===legacyRequest)backupStatus.textContent='Автоматические копии недоступны.';});
}
$('#legacy-export').onclick=()=>{
  try{
    const raw=localStorage.getItem(legacyKey);
    if(raw===null)return toast('Прежняя книга не найдена.');
    download('dolgbook-legacy-'+today()+'.json',raw,'application/json');
    toast('Файл передан браузеру для скачивания.');
  }catch{toast('Не удалось прочитать прежнюю книгу.');}
};

  return {refreshLegacyBackups};
}
