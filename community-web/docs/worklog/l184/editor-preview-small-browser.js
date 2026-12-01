async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18934', results = [];
  const verifyAfter = true;
  const screens = [{width: 320, height: 568}, {width: 390, height: 360}];
  for (const viewport of screens) {
    for (const mode of ['reply', 'quote', 'topic']) {
      const context = await browser.newContext({viewport});
      const p = await context.newPage();
      const route = mode === 'topic' ? '/communities/number-theory/compose' : '/discussions/102/reply';
      await p.goto(base + '/login?next=' + encodeURIComponent(route));
      await p.locator('form[action="/login"] [name=email]').fill('lin.an@campus.example');
      await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
      await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
      await p.waitForURL(url => url.pathname === route);
      if (mode === 'quote') await p.goto(base + route + '?postNumber=3');
      const input = p.locator('textarea[name=sourceMarkdown]');
      const source = '中文预览第一行 \\(x^2+1\\)';
      await input.fill(source);
      const toggle = p.locator('[data-preview-toggle]');
      await toggle.focus();
      await p.keyboard.press('Enter');
      const output = p.locator('[data-preview-output]');
      await output.waitFor({state: 'visible'});
      const measurement = await p.evaluate(() => {
        const first = document.querySelector('[data-preview-output] p');
        const r = first.getBoundingClientRect(), button = document.querySelector('[data-preview-toggle]').getBoundingClientRect();
        return {top: Math.round(r.top), bottom: Math.round(r.bottom), viewportHeight: innerHeight,
                firstLineVisible: r.top >= 0 && r.top + Math.min(r.height, 24) <= innerHeight,
                buttonTop: Math.round(button.top), buttonBottom: Math.round(button.bottom),
                buttonVisible: button.top >= 0 && button.bottom <= innerHeight,
                focusKept: document.activeElement.matches('[data-preview-toggle]')};
      });
      await p.screenshot({path: `docs/worklog/l184/editor-preview-small-${verifyAfter ? 'after' : 'before'}-${browser.browserType().name()}-${mode}-${viewport.width}x${viewport.height}.png`});
      if (verifyAfter && (!measurement.firstLineVisible || !measurement.focusKept || !measurement.buttonVisible)) throw new Error('small preview or focus unavailable: ' + JSON.stringify({mode, viewport, measurement}));
      await toggle.press('Enter');
      if (await input.inputValue() !== source || !await input.evaluate(el => document.activeElement === el)) throw new Error('editing lost');
      results.push({mode, ...viewport, ...measurement});
      await context.close();
    }
  }
  return results;
}
