// Only fixed, reviewed route tokens can initialize the composer.
function readRequestRoute(search) {
  const params=new URLSearchParams(search);
  const single=name=>{const values=params.getAll(name);return values.length===1?values[0]:'';};
  const requested=single('topic');
  const topic=['raschet','support','partner'].includes(requested)?requested:'raschet';
  const issue=single('issue');
  const purpose=single('purpose');
  const templates=new Map([
    ['update','Проблема: установка или обновление Android-приложения.\nТочный текст ошибки: \nЧто уже проверено: '],
    ['availability','Проблема: не открывается сайт или демо.\nЧто не открывается: \nРезультат проверки доступности: '],
    ['backup','Проблема: резервная копия или перенос книги.\nНа каком шаге возникла ошибка: \nТочный текст ошибки: '],
    ['report','Что произошло: \nШаги воспроизведения: \nОжидаемый результат: ']
  ]);
  return {topic,purpose:topic==='raschet'&&['first','update','compatibility','terms'].includes(purpose)?purpose:'',
    message:topic==='support'?(templates.get(issue)||''):''};
}
  const topics = new Map([
    ['raschet', ['Расчёт: получение Android-приложения', 'Напишите, для каких задач нужен «Расчёт», и что хотите уточнить об Android-версии.']],
    ['support', ['Ventry: вопрос или ошибка', 'Укажите страницу или приложение, что произошло и как повторить проблему. Не указывайте данные клиентов.']],
    ['partner', ['Ventry: сотрудничество', 'Кратко опишите предложение и ожидаемый результат.']]
  ]);
  const purposes = new Map([
    ['first', 'Получение приложения впервые'],
    ['update', 'Обновление установленного приложения'],
    ['compatibility', 'Совместимость с устройством'],
    ['terms', 'Условия получения и использования']
  ]);
  // Fixed prompts, not answers. No draft fields are read from arbitrary URL parameters.
  const acquisitionPrompts = new Map([
    ['first', ['Опишите задачи магазина и уточните порядок получения Android-версии.', 'Для какого учёта нужно приложение: \nЧто хочу уточнить о получении: ']],
    ['update', ['Укажите установленную версию и модель устройства. Перед обновлением сохраните JSON-копию.', 'Текущая версия приложения: \nЧто хочу уточнить об обновлении: ']],
    ['compatibility', ['Укажите модель телефона и версию Android. Совместимость конкретного устройства уточняется в ответе.', 'Какие функции нужно проверить на устройстве: \nВопрос о совместимости: ']],
    ['terms', ['Опишите, какие условия использования хотите уточнить. Это не оформление покупки.', 'Планируемый способ использования: \nВопрос об условиях: ']]
  ]);
  function requestPrompt(topic, purpose) {
    if (topic === 'support') return {guidance: topics.get('support')[1], template: readRequestRoute('?topic=support&issue=report').message};
    if (topic === 'partner') return {guidance: topics.get('partner')[1], template: 'Предложение: \nОжидаемый результат: '};
    const prompt = topic === 'raschet' && acquisitionPrompts.get(purpose);
    if (prompt) return {guidance: prompt[0], template: prompt[1]};
    return {guidance: topics.get('raschet')[1], template: 'Для каких задач нужен Расчёт: \nЧто хочу уточнить: '};
  }
  function applyRequestTemplate(message, topic, purpose) {
    // Even an existing whitespace-only draft may be replaced; all meaningful text stays untouched.
    return message.trim() ? message : requestPrompt(topic, purpose).template;
  }
  const recipient = 'ventrybusinesswork@gmail.com';
  // URLSearchParams normalizes malformed Unicode; mailto requires percent-encoded spaces.
  const encode = value => new URLSearchParams([['v', value]]).toString().slice(2).replace(/\+/g, '%20');
  function buildRequestDraft(input) {
    const topic = topics.has(input.topic) ? input.topic : 'raschet';
    const [subject, guidance] = topics.get(topic);
    const clean = (field, max) => field.slice(0, max).replace(/[\r\n\t]+/g, ' ').trim();
    const lines = [];
    if (topic === 'raschet' && purposes.has(input.purpose)) lines.push('Цель обращения: ' + purposes.get(input.purpose));
    if (topic !== 'partner') {
      for (const [label, field, max] of [['Модель', input.device, 80], ['Android', input.android, 24], ['Версия приложения', input.version, 64]]) {
        const value = clean(field, max);
        if (value) lines.push(label + ': ' + value);
      }
    }
    const messageBody = input.message.slice(0, 800).trim().replace(/\r\n|\r|\n/g, '\r\n');
    const body = [lines.join('\r\n'), messageBody].filter(Boolean).join('\r\n\r\n');
    return {subject, guidance, body, text: 'Кому: ' + recipient + '\nТема: ' + subject + '\n\n' + body};
  }
