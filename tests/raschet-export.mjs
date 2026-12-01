import test from 'node:test';
import assert from 'node:assert/strict';
import {historyCsv} from '../site/raschet/demo-export.js';
const debt={id:'d',clientId:'c',type:'debt',date:'2026-11-01',amount:12345,due:'',note:'=1+1'};
const reversal={id:'r',clientId:'c',type:'reversal',date:'2026-11-02',amount:12345,due:'',note:'"отмена"',reverses:'d'};
const book={clients:[{id:'c',name:'Анна',phone:'+123'}],entries:[debt,reversal]};
test('history CSV preserves cancellation, locale amount and formula safety',()=>{
  const text=historyCsv(book,[debt,reversal],true);
  assert.equal(text.charCodeAt(0),0xfeff);
  assert.match(text,/"Статус"/);
  assert.match(text,/"'\+123"/);
  assert.match(text,/"123,45"/);
  assert.match(text,/"'=1\+1"/);
  assert.match(text,/"Отменено"/);
  assert.match(text,/"""отмена"""/);
});
test('export only supplied entries and never mutates the book',()=>{
  const before=JSON.stringify(book);
  const text=historyCsv(book,[reversal]);
  assert.doesNotMatch(text,/"Статус"|"Записан долг"|"Долг"/);
  assert.equal(JSON.stringify(book),before);
  assert.equal(text.split('\r\n').length,2);
});

import {bindStatistics} from '../site/raschet/statistics-view.js';
import {readFileSync} from 'node:fs';
test('statistics entrypoint supplies both distinct DOM selectors and binds handlers',()=>{
  // Exercise the real call expression from app.js, without loading unrelated DOM handlers.
  const source=readFileSync(new URL('../site/raschet/app.js',import.meta.url),'utf8');
  const match=source.match(/^const statistics=(bindStatistics\([^\n]+\));$/m);
  assert.ok(match,'statistics binding must exist');
  const nodes=new Map();
  const $=selector=>{
    if(!nodes.has(selector))nodes.set(selector,{});
    return nodes.get(selector);
  };
  const button={dataset:{statsSection:'summary'}};
  const $$=selector=>selector==='[data-stats-section]'?[button]:[];
  assert.match(match[1], /queryOne:\s*\$,\s*queryAll:\s*\$\$/);
  const controller=bindStatistics({queryOne:$,queryAll:$$,getBook:()=>book,rub:String,esc:String,dateText:String,openHistoryScope(){}});
  assert.equal(typeof button.onclick,'function');
  assert.equal(typeof $('#stats-history').onclick,'function');
  assert.equal(typeof $('#stats-period').onchange,'function');
  assert.equal(typeof controller.render,'function');
  controller.reset();
  assert.equal($('#stats-period').value,'month');
});
