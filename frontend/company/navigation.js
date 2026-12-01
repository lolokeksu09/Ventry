function initNavigation() {
const year = document.querySelector('#year');
if (year) year.textContent = String(new Date().getFullYear());

// Recover the retired modal links in HTML that can still be cached on mobile.
if (document.getElementById('section-dialog')) {
  const oldSections = new Map([
    ['#about', '/about/'], ['#method', '/approach/'],
    ['#projects', '/projects/'], ['#contact', '/contact/'],
  ]);
  const openSectionPage = () => {
    const path = oldSections.get(window.location.hash);
    if (path) window.location.replace(path + window.location.search);
  };
  window.addEventListener('hashchange', openSectionPage);
  openSectionPage();
}

// One responsive corporate menu; plain links remain available without JavaScript.
const header = document.querySelector('.ventry-header');
if (header) {
  const button = header.querySelector('.ventry-menu-toggle');
  const nav = header.querySelector('#main-nav');
  const desktop = window.matchMedia('(min-width: 931px)');
  const setOpen = open => {
    nav.classList.toggle('is-open', open);
    button.setAttribute('aria-expanded', String(open));
    button.setAttribute('aria-label', open ? 'Закрыть меню' : 'Открыть меню');
  };
  const close = () => setOpen(false);
  button.addEventListener('click', () => setOpen(!nav.classList.contains('is-open')));
  desktop.addEventListener('change', close);
  nav.addEventListener('click', event => {
    if (event.target.closest('a') && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) close();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && nav.classList.contains('is-open')) {
      close();
      button.focus();
    }
  });
  document.addEventListener('click', event => {
    if (!nav.contains(event.target) && !button.contains(event.target)) close();
  });
  header.addEventListener('focusout', () => requestAnimationFrame(() => {
    if (!header.contains(document.activeElement)) close();
  }));
  window.addEventListener('pageshow', close);
}
}
