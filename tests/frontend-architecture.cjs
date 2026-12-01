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

const route = vm.runInNewContext(source + '\nreadRequestRoute;', {URLSearchParams});
const knowledgeSource = fs.readFileSync('frontend/resources/knowledge.js','utf8');
const searchModel = vm.runInNewContext(knowledgeSource + '\n({normalizeKnowledge,knowledgeTerms,matchKnowledge});');
test('diagnostic links initialize only fixed editable templates', () => {
  const update=route('?topic=support&issue=update&message=SECRET');
  assert.equal(update.topic,'support');
  assert.match(update.message,/Точный текст ошибки/);
  assert.doesNotMatch(update.message,/SECRET/);
  assert.equal(route('?topic=support&issue=update&issue=backup').message,'');
  assert.equal(route('?topic=partner&issue=update').message,'');
  assert.equal(route('?topic=support&topic=partner').topic,'raschet');
  assert.equal(route('?topic=raschet&purpose=compatibility').purpose,'compatibility');
  assert.equal(route('?topic=support&purpose=update').purpose,'');
});
test('draft normalizes carriage returns without adding untrusted subject fields',()=>{
  const d=build({...base,message:'Строка 1\rСтрока 2\r\nСтрока 3\nСтрока 4'});
  assert.match(d.body,/Строка 1\r\nСтрока 2\r\nСтрока 3\r\nСтрока 4/);
});
test('shared knowledge search tolerates punctuation, ё and full-width text',()=>{
  const {normalizeKnowledge,knowledgeTerms,matchKnowledge}=searchModel;
  const item={category:'data',text:normalizeKnowledge('Резервная копия книги БЭКАП JSON Расчёт')};
  assert.ok(matchKnowledge(item,knowledgeTerms('бэкап—ＪＳＯＮ'),'data'));
  assert.ok(matchKnowledge(item,knowledgeTerms('расчет копия'),'all'));
  assert.equal(matchKnowledge(item,knowledgeTerms('расчет копия'),'demo'),false);
  assert.equal(matchKnowledge(item,knowledgeTerms('неизвестный'),'all'),false);
  assert.equal(knowledgeTerms('x'.repeat(121))[0].length,120);
});

const prompts = vm.runInNewContext(source + '\n({requestPrompt,applyRequestTemplate});', {URLSearchParams});
test('acquisition prompts are fixed, relevant and non-destructive',()=>{
  const {requestPrompt,applyRequestTemplate}=prompts;
  for(const purpose of ['first','update','compatibility','terms']){
    const p=requestPrompt('raschet',purpose);
    assert.ok(p.guidance.length>0&&p.template.length>0&&p.template.length<=800);
    assert.equal(applyRequestTemplate('', 'raschet',purpose),p.template);
    assert.equal(applyRequestTemplate('  Мой текст\n ', 'raschet',purpose),'  Мой текст\n ');
  }
  assert.notEqual(requestPrompt('raschet','first').template,requestPrompt('raschet','update').template);
  assert.match(requestPrompt('raschet','update').guidance,/JSON/);
  assert.match(requestPrompt('support','update').template,/Шаги воспроизведения/);
  assert.match(requestPrompt('partner','first').template,/Предложение/);
  assert.doesNotMatch(requestPrompt('raschet','SECRET').template,/SECRET/);
  assert.equal(applyRequestTemplate('  ', 'raschet','first'),requestPrompt('raschet','first').template);
});
