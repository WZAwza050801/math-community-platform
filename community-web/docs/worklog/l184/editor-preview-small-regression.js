async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18934', results = [];
  const verifyAfter = true;
  const modes = verifyAfter ? ['reply', 'quote', 'topic'] : ['reply'];
  for (const width of [1100, 390]) {
    for (const mode of modes) {
      const context = await browser.newContext({viewport: {width, height: 844}});
      const p = await context.newPage();
      const route = mode === 'topic' ? '/communities/number-theory/compose' : '/discussions/102/reply';
      await p.goto(base + '/login?next=' + encodeURIComponent(route));
      await p.locator('form[action="/login"] [name=email]').fill('lin.an@campus.example');
      await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
      await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
      await p.waitForURL(url => url.pathname === route);
      if (mode === 'quote') await p.goto(base + route + '?postNumber=3');
      const input = p.locator('textarea[name=sourceMarkdown]');
      const source = '中文预览示例： \\(x^2+1\\)';
      await input.fill(source);
      const files = Array.from({length: 8}, (_, index) => ({
        name: `preview-${index + 1}.txt`, mimeType: 'text/plain', buffer: Buffer.from('test ' + index),
      }));
      await p.locator('[data-file-input]').setInputFiles(files);
      await p.waitForFunction(() => document.querySelectorAll('[data-file-list] button').length === 16, null, {timeout: 30000});
      const ids = JSON.parse(await p.locator('[data-file-ids]').inputValue()).map(file => file.id);
      if (ids.length !== 8) throw new Error('files did not upload');
      const toggle = p.locator('[data-preview-toggle]');
      await toggle.focus();
      await p.keyboard.press('Enter');
      const output = p.locator('[data-preview-output]');
      await output.waitFor({state: 'visible'});
      const measurement = await output.evaluate(el => {
        const r = (el.querySelector('p, pre, table, .formula-scroll') || el).getBoundingClientRect();
        return {top: Math.round(r.top), bottom: Math.round(r.bottom), viewport: innerHeight,
                visibleInViewport: r.top >= 0 && r.bottom <= innerHeight};
      });
      if (!(await output.innerText()).includes('中文预览示例')) throw new Error('preview content missing');
      if (await p.locator('[data-editor-source]').isVisible()) throw new Error('source not hidden');
      if (await toggle.getAttribute('aria-pressed') !== 'true') throw new Error('preview state missing');
      if (verifyAfter && !measurement.visibleInViewport) throw new Error(`preview outside viewport: ${mode} ${width} ${JSON.stringify(measurement)}`);
      await p.screenshot({path: `docs/worklog/l184/editor-preview-small-regression-${verifyAfter ? 'after' : 'before'}-${browser.browserType().name()}-${mode}-${width}.png`});
      await toggle.press('Enter');
      if (await input.inputValue() !== source || await input.evaluate(el => document.activeElement === el) !== true) throw new Error('editing or focus not restored');
      if (JSON.parse(await p.locator('[data-file-ids]').inputValue()).length !== 8) throw new Error('attachments lost');
      await p.waitForTimeout(500);
      await p.reload();
      if (await input.inputValue() !== source || JSON.parse(await p.locator('[data-file-ids]').inputValue()).length !== 8) throw new Error('draft did not survive reload');
      if (mode === 'reply' && width === 390) {
        const fail = route => route.fulfill({status: 503, contentType: 'application/json', body: '{}'});
        await p.route('**/api/v1/content/preview', fail);
        await toggle.press('Enter');
        await p.getByText('暂时无法预览，正文仍在编辑框中。').waitFor();
        if (!await input.isVisible() || await input.inputValue() !== source) throw new Error('preview failure lost editing source');
        await p.unroute('**/api/v1/content/preview', fail);
        await toggle.press('Enter');
        await output.waitFor({state: 'visible'});
        await toggle.press('Enter');
      }
      const csrf = await p.locator('[data-image-upload]').getAttribute('data-image-csrf');
      for (const id of ids) {
        const response = await context.request.delete(base + '/api/v1/me/file-drafts/' + id, {headers: {'X-CSRF-Token': csrf}});
        if (!response.ok()) throw new Error('failed to clean up test attachment');
      }
      results.push({mode, width, ...measurement, sourceRestored: true, attachmentsRetained: true, focusRestored: true, reloadRestored: true, failureRetried: mode === 'reply' && width === 390});
      await context.close();
    }
  }
  return results;
}
