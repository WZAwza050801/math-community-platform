async page => {
  const output = page.locator('[data-preview-output]');
  await output.waitFor({state: 'visible', timeout: 15000});
  await output.locator('.katex').first().waitFor();
  return await page.evaluate(() => {
    const toggle = document.querySelector('[data-preview-toggle]');
    const input = document.querySelector('textarea[name=sourceMarkdown]');
    const output = document.querySelector('[data-preview-output]');
    const first = output.firstElementChild.getBoundingClientRect(), button = toggle.getBoundingClientRect(), v = visualViewport;
    return {events: window.__previewIme, source: input.value, previewText: output.innerText,
      innerHeight, visualHeight: v.height, visualOffsetTop: v.offsetTop, scrollY,
      firstTop: first.top, firstBottom: first.bottom, buttonTop: button.top, buttonBottom: button.bottom,
      firstLineVisible: first.top >= v.offsetTop && first.top + Math.min(first.height, 24) <= v.offsetTop + v.height,
      buttonVisible: button.top >= v.offsetTop && button.bottom <= v.offsetTop + v.height,
      active: document.activeElement === input ? 'source' : document.activeElement === toggle ? 'toggle' : document.activeElement.tagName};
  });
}
