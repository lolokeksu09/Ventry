// Restore plain navigation if the deferred runtime cannot load.
window.addEventListener('error', event => {
  const script = event.target;
  if (script instanceof HTMLScriptElement && new URL(script.src, location.href).pathname === '/company-nav.js') {
    document.documentElement.classList.remove('ventry-js');
    delete document.documentElement.dataset.requestTopic;
  }
}, true);
