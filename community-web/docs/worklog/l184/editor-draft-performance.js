async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    for (const copies of [0, 20]) {
      const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
      await p.goto('http://127.0.0.1:18970/login?next=%2Fdiscussions%2F102%2Freply');
      const login = p.locator('form[action="/login"]');
      await login.locator('[name=email]').fill('qiao.bei@outside.example');
      await login.locator('[name=password]').fill('fixture-password');
      await login.getByRole('button', {name: '登录'}).click();
      await p.waitForURL('**/discussions/102/reply'); await p.waitForLoadState('load');
      const input = p.locator('textarea[name=sourceMarkdown]');
      await input.fill('测量草稿的输入响应。');
      await p.evaluate(count => {
        const form = document.querySelector('form[data-editor-draft]');
        const base = 'community-editor-v1:' + JSON.stringify([['user', form.dataset.draftOwner], form.getAttribute('action'), '']);
        for (let i = 0; i < count; i++) {
          const key = base + ':snapshot:perf-' + i;
          localStorage.setItem(key, JSON.stringify({fields: {sourceMarkdown: '副本 ' + i + ' 数学内容'.repeat(4000)},
            submitted: false, unconfirmed: [], writer: key, updatedAt: i + 1}));
        }
      }, copies);
      await p.reload(); await p.waitForLoadState('load');
      await input.focus(); await input.press('End');
      await p.evaluate(() => {
        window.__draftTimings = [];
        document.querySelector('textarea[name=sourceMarkdown]').addEventListener('input', () => {
          const start = performance.now();
          requestAnimationFrame(() => requestAnimationFrame(() => window.__draftTimings.push(performance.now() - start)));
        }, {capture: true});
      });
      for (let i = 0; i < 8; i++) {
        await p.keyboard.insertText('数');
        await p.waitForFunction(expected => window.__draftTimings.length >= expected, i + 1);
        await p.waitForTimeout(200);
      }
      const typingMs = await p.evaluate(() => window.__draftTimings.slice());
      const formulaMs = [];
      for (let i = 0; i < 5; i++) {
        const start = Date.now();
        await input.fill(`样例 ${i}\n\\(\\frac{a+b}{\\sqrt{x^2+1}}\\)\n$$\n\\int_0^1 x^2\\,dx=\\frac{1}{3}\n$$`);
        await p.waitForFunction(() => document.querySelectorAll('[data-formula-live-output] .katex').length === 2);
        formulaMs.push(Date.now() - start);
      }
      const start = Date.now();
      await p.locator('[data-preview-toggle]').click();
      await p.locator('[data-preview-output] .katex').first().waitFor({state: 'visible'});
      const fullPreviewMs = Date.now() - start;
      results.push({width, copies, snapshotCharactersEach: copies ? 16000 : 0, typingInputToTwoFramesMs: typingMs, formulaMs, fullPreviewMs});
      await context.close();
    }
  }
  return {browser: browser.browserType().name(), version: browser.version(), localOnly: true,
    description: 'Synthetic insertText, two animation frames, fixed fraction/root plus integral; formula includes 450ms debounce', results};
}
