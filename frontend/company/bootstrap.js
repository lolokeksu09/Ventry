'use strict';

// Set the mobile layout before the body is parsed; no-JS retains inline links.
document.documentElement.classList.add('ventry-js');
// Preserve initial contact form geometry before its handlers are installed.
if (/^\/contact(?:\/index\.html|\/)?$/.test(location.pathname)) {
  const requested = new URLSearchParams(location.search).get('topic');
  document.documentElement.dataset.requestTopic = ['raschet','support','partner'].includes(requested) ? requested : 'raschet';
}
