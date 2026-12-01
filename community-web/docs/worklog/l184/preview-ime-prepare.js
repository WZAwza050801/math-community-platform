async page => {
  return await page.evaluate(() => {
    const toggle = document.querySelector('[data-preview-toggle]');
    const input = document.querySelector('textarea[name=sourceMarkdown]');
    const snapshot = label => {
      const r = toggle.getBoundingClientRect(), v = visualViewport;
      return {label, innerHeight, visualHeight: v.height, visualOffsetTop: v.offsetTop, scrollY,
        buttonTop: r.top, buttonBottom: r.bottom, active: document.activeElement === input ? 'source' :
          document.activeElement === toggle ? 'toggle' : document.activeElement.tagName};
    };
    window.__previewIme = [snapshot('before-touch')];
    visualViewport.addEventListener('resize', () => window.__previewIme.push(snapshot('visual-resize')));
    toggle.addEventListener('click', () => window.__previewIme.push(snapshot('touch-click')));
    return {...snapshot('ready'), dpr: devicePixelRatio, source: input.value};
  });
}
