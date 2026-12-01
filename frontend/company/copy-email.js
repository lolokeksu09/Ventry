function initCopyEmail() {
const copyEmailButton = document.querySelector('[data-copy-email]');
const copyEmailStatus = document.querySelector('#copy-email-status');
const emailLink = document.querySelector('.reach-email');
if (copyEmailButton && copyEmailStatus && emailLink) {
  const email = emailLink.getAttribute('href').slice('mailto:'.length);
  let statusTimer;
  let copying = false;

  copyEmailButton.hidden = false;
  copyEmailButton.addEventListener('click', async () => {
    if (copying) return;
    copying = true;
    clearTimeout(statusTimer);
    copyEmailStatus.textContent = '';
    try {
      await navigator.clipboard.writeText(email);
      copyEmailStatus.textContent = 'Адрес скопирован';
      statusTimer = setTimeout(() => { copyEmailStatus.textContent = ''; }, 3000);
    } catch {
      emailLink.focus({ preventScroll: true });
      const range = document.createRange();
      range.selectNodeContents(emailLink.firstElementChild);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      copyEmailStatus.textContent = 'Адрес выделен. Скопируйте его вручную.';
    } finally {
      copying = false;
    }
  });
}
}
