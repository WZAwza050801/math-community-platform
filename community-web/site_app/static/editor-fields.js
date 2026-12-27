// Load the editor only on pages offering a source field. No user text leaves the page.
(() => {
  const native = document.querySelector('[data-mi]');
  if (!native && !window.CommunityCodeMirror) return;
  const css = document.createElement('link');
  css.rel = 'stylesheet';
  css.href = '/static/vendor/codemirror/codemirror.css?v=mi1';
  document.head.append(css);
  if (!native) return;
  const mount = () => window.CommunityCodeMirror?.mountFields?.();
  if (window.CommunityCodeMirror) return mount();
  const script = document.createElement('script');
  script.src = '/static/vendor/codemirror/codemirror.js?v=mi1';
  script.onload = mount;
  document.head.append(script);
})();
