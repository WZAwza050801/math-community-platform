async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18934', results = [];
  for (const zoom of [1, 2]) {
    const context = await browser.newContext({viewport: {width: 320, height: 568}});
    const p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('lin.an@campus.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    await p.evaluate(value => { document.body.style.zoom = String(value); }, zoom);
    const input = p.locator('textarea[name=sourceMarkdown]');
    const source = '$$' + 'x+'.repeat(80) + 'x$$';
    await input.fill(source);
    const toggle = p.locator('[data-preview-toggle]');
    await toggle.press('Enter');
    const formula = p.locator('[data-preview-output] .formula-scroll');
    await formula.waitFor({state: 'visible'});
    await formula.locator('.katex').first().waitFor();
    const data = await formula.evaluate(el => {
      const r = el.getBoundingClientRect();
      const start = el.scrollLeft;
      el.scrollLeft = 80;
      const button = document.querySelector('[data-preview-toggle]').getBoundingClientRect();
      return {top: Math.round(r.top), viewport: innerHeight, width: el.clientWidth, scrollWidth: el.scrollWidth,
              scrolled: el.scrollLeft > start, firstLineVisible: r.top >= 0 && r.top + Math.min(r.height, 24) <= innerHeight,
              buttonVisible: button.top >= 0 && button.bottom <= innerHeight,
              focusKept: document.activeElement.matches('[data-preview-toggle]')};
    });
    if (!data.firstLineVisible || !data.buttonVisible || !data.focusKept || !data.scrolled || data.scrollWidth <= data.width) throw new Error('formula view failed: ' + JSON.stringify({zoom, data}));
    await p.screenshot({path: `docs/worklog/l184/editor-preview-small-formula-${browser.browserType().name()}-${zoom}x.png`});
    await toggle.press('Enter');
    if (await input.inputValue() !== source) throw new Error('formula source changed');
    results.push({zoom, ...data, sourceRestored: true});
    await context.close();
  }
  return results;
}
