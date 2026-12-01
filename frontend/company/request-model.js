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
  // URLSearchParams normalizes malformed Unicode; mailto requires percent-encoded spaces.
  const encode = value => new URLSearchParams([['v', value]]).toString().slice(2).replace(/\+/g, '%20');
  function buildRequestDraft(input) {
    const [subject, guidance] = topics.get(input.topic) || topics.get('raschet');
    const clean = (field, max) => field.slice(0, max).replace(/[\r\n\t]+/g, ' ').trim();
    const lines = [];
    if (input.topic === 'raschet' && purposes.has(input.purpose)) lines.push('Цель обращения: ' + purposes.get(input.purpose));
    if (input.topic !== 'partner') {
      for (const [label, field, max] of [['Модель', input.device, 80], ['Android', input.android, 24], ['Версия приложения', input.version, 64]]) {
        const value = clean(field, max);
        if (value) lines.push(label + ': ' + value);
      }
    }
    const messageBody = input.message.slice(0, 800).trim().replace(/\r?\n/g, '\r\n');
    const body = [lines.join('\r\n'), messageBody].filter(Boolean).join('\r\n\r\n');
    return {subject, guidance, body, text: 'Кому: ' + recipient + '\nТема: ' + subject + '\n\n' + body};
  }
