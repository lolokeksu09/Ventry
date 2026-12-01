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
