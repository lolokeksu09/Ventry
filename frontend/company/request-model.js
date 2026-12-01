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
  const recipient = 'ventrybusinesswork@gmail.com';
  const requestAssistance = new Map([
    ['raschet:first', ['Опишите, для какого магазина или задачи нужна долговая книга. Модель телефона и Android можно указать ниже.', 'Для какой задачи нужно приложение: \nЧто хочу уточнить: ', '/docs/#get-app', 'Порядок получения приложения']],
    ['raschet:update', ['Укажите установленную версию и модель телефона. Перед обновлением сделайте внешнюю JSON-копию.', 'Установленная версия: \nЧто хочу уточнить об обновлении: ', '/support/#update-error', 'Помощь при обновлении']],
    ['raschet:compatibility', ['Укажите модель телефона и версию Android. Совместимость конкретной модели уточняется отдельно.', 'Что хочу уточнить о совместимости: ', '/support/#android-compatibility', 'Системные требования']],
    ['raschet:terms', ['Опишите интересующий вопрос об условиях доступа. Публичная продажа и автоматическая оплата пока не запущены.', 'Вопрос об условиях получения: ', '/releases/#signed-candidate', 'Статус подписанного кандидата']],
    ['raschet', ['Напишите, для каких задач нужен «Расчёт», и что хотите уточнить об Android-версии.', 'Для какой задачи нужен «Расчёт»: \nМой вопрос: ', '/docs/#get-app', 'Порядок получения приложения']],
    ['support', ['Укажите страницу или приложение, что произошло и как повторить проблему. Не указывайте данные клиентов.', 'Что произошло: \nШаги воспроизведения: \nОжидаемый результат: ', '/support/#support-faq', 'Ответы и инструкции']],
    ['partner', ['Кратко опишите предложение и ожидаемый результат.', 'Предложение: \nОжидаемый результат: ', '/about/', 'О компании Ventry']]
  ]);
  function getRequestAssistance(topic, purpose) {
    const safeTopic = topics.has(topic) ? topic : 'raschet';
    const key = safeTopic === 'raschet' && purposes.has(purpose) ? safeTopic + ':' + purpose : safeTopic;
    const [guidance, template, href, label] = requestAssistance.get(key);
    return {guidance, template, href, label};
  }
  // URLSearchParams normalizes malformed Unicode; mailto requires percent-encoded spaces.
  const encode = value => new URLSearchParams([['v', value]]).toString().slice(2).replace(/\+/g, '%20');
  function buildRequestDraft(input) {
    const topic = topics.has(input.topic) ? input.topic : 'raschet';
    const [subject] = topics.get(topic);
    const {guidance} = getRequestAssistance(topic, input.purpose);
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
