'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('frontend/company/request-model.js','utf8');
const build = vm.runInNewContext(source + '\nbuildRequestDraft;', {URLSearchParams});
const base = {topic:'raschet',purpose:'first',device:'Galaxy\nA57',android:'15',version:'1',message:'Привет\nВопрос'};
test('draft contract preserves recipient, context, line endings and purpose', () => {
  const d = build(base);
  assert.match(d.text,/Кому: ventrybusinesswork@gmail\.com/);
  assert.match(d.body,/Цель обращения: Получение приложения впервые\r\nМодель: Galaxy A57/);
  assert.match(d.body,/Привет\r\nВопрос/);
});
test('partner never includes purpose or device context', () => {
  const d = build({...base,topic:'partner'});
  assert.equal(d.body,'Привет\r\nВопрос');
  assert.match(d.subject,/сотрудничество/);
});
test('support retains context but not acquisition purpose', () => {
  const d = build({...base,topic:'support'});
  assert.match(d.body,/Android: 15/);
  assert.doesNotMatch(d.body,/Цель обращения/);
});
test('length limits and unknown topic fallback remain bounded', () => {
  const d = build({...base,topic:'unknown',device:'x'.repeat(100),message:'z'.repeat(900)});
  assert.match(d.subject,/получение Android/);
  assert.match(d.body,/Модель: x{80}\r\n/);
  assert.equal(d.body.split('\r\n\r\n').at(-1).length,800);
});
