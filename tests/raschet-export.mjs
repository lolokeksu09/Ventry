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
