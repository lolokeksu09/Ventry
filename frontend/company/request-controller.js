function initRequestComposer() {
// Compose a local email draft; the website never submits or stores these fields.
const requestControls = document.querySelector('#request-controls');
if (requestControls) {
  const topic = document.querySelector('#request-topic');
  const message = document.querySelector('#request-message');
  const hint = document.querySelector('#request-hint');
  const limit = document.querySelector('#request-limit');
  const mail = document.querySelector('#request-mail');
  const copy = document.querySelector('#request-copy');
  const status = document.querySelector('#request-status');
  const fallback = document.querySelector('#request-fallback');
  const manual = document.querySelector('#request-text');
  const preview = document.querySelector('#request-preview');
  const context = document.querySelector('#request-context');
  const purposeGroup = document.querySelector('#request-purpose-group');
  const purpose = document.querySelector('#request-purpose');
  const device = document.querySelector('#request-device');
  const android = document.querySelector('#request-android');
  const version = document.querySelector('#request-version');
  const help = document.querySelector('#request-help');
  const template = document.querySelector('#request-template');
  const templateHint = document.querySelector('#request-template-hint');
  let revision = 0;
  const route=readRequestRoute(location.search);
  topic.value=route.topic;
  purpose.value=route.purpose;
  message.value=route.message;
  const draft = () => buildRequestDraft({topic:topic.value,purpose:purpose.value,message:message.value,device:device.value,android:android.value,version:version.value});
  const refresh = () => {
    revision += 1;
    const value = draft();
    const assistance = getRequestAssistance(topic.value, purpose.value);
    hint.textContent = value.guidance;
    help.href = assistance.href;
    help.textContent = assistance.label + ' ↗';
    template.disabled = message.value.length !== 0;
    templateHint.textContent = template.disabled ? 'Ваш текст сохранён; шаблон доступен только для пустого сообщения.' : 'Можно начать с готовых вопросов или написать свой текст.';
    context.hidden = topic.value === 'partner';
    purposeGroup.hidden = topic.value !== 'raschet';
    limit.textContent = Math.min(message.value.length, 800) + ' / 800 символов';
    mail.href = 'mailto:' + recipient + '?subject=' + encode(value.subject) + '&body=' + encode(value.body);
    status.textContent = '';
    fallback.hidden = true;
    preview.setAttribute('aria-expanded','false');
    manual.value = '';
  };
  topic.addEventListener('change', refresh);
  purpose.addEventListener('change', refresh);
  message.addEventListener('input', refresh);
  template.addEventListener('click', () => {
    if (message.value.length !== 0) return;
    message.value = getRequestAssistance(topic.value, purpose.value).template;
    refresh();
    message.focus();
    message.setSelectionRange(message.value.length, message.value.length);
  });
  [device, android, version].forEach(field => field.addEventListener('input', refresh));
  const revealDraft = value => {
    manual.value=value.text;
    fallback.hidden=false;
    preview.setAttribute('aria-expanded','true');
    manual.focus();
    manual.select();
  };
  preview.addEventListener('click',()=>{
    revealDraft(draft());
    status.textContent='Черновик готов. Его можно выделить и скопировать вручную.';
  });
  copy.addEventListener('click', async () => {
    const value = draft();
    const currentRevision = revision;
    copy.disabled = true;
    try {
      await navigator.clipboard.writeText(value.text);
      if (currentRevision === revision) status.textContent = 'Письмо скопировано. Вставьте его в почтовое приложение.';
    } catch {
      if (currentRevision !== revision) return;
      revealDraft(value);
      status.textContent = 'Автокопирование недоступно. Скопируйте выделенный текст вручную.';
    } finally {
      copy.disabled = false;
    }
  });
  refresh();
  requestControls.hidden = false;
}
}
