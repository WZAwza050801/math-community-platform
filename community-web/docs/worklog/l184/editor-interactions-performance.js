async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto('http://127.0.0.1:18970/login?next=%2Fdiscussions%2F102%2Freply');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply'); await p.waitForLoadState('load');
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill('输入和表情测试。');
    await p.evaluate(() => {
      const form = document.querySelector('form[data-editor-draft]');
      const base = 'community-editor-v1:' + JSON.stringify([['user', form.dataset.draftOwner], form.getAttribute('action'), '']);
      for (let i = 0; i < 20; i++) {
        const key = base + ':snapshot:interactions-' + i;
        localStorage.setItem(key, JSON.stringify({fields: {sourceMarkdown: '副本 ' + i + ' 数学内容'.repeat(4000)},
          submitted: false, unconfirmed: [], writer: key, updatedAt: i + 1}));
      }
    });
    await p.reload(); await p.waitForLoadState('load'); await p.waitForTimeout(300);
    await p.evaluate(() => {
      window.__listTimings = [];
      let started = 0;
      document.querySelector('textarea[name=sourceMarkdown]').addEventListener('input', () => { started = performance.now(); }, {capture: true});
      new MutationObserver(() => { if (started) { window.__listTimings.push(performance.now() - started); started = 0; } })
        .observe(document.querySelector('[data-draft-other-choice]'), {childList: true});
    });
    await input.focus(); await input.press('End');
    for (let i = 0; i < 6; i++) {
      await p.keyboard.insertText('数');
      await p.waitForFunction(expected => window.__listTimings.length >= expected, i + 1);
    }
    const listMs = await p.evaluate(() => window.__listTimings.slice());
    const openStart = Date.now();
    await p.locator('[data-emoji-menu] summary').click();
    await p.waitForFunction(() => {
      const image = document.querySelector('[data-emoji-grid] img');
      return image && image.complete && image.naturalWidth > 0;
    });
    const firstOpenMs = Date.now() - openStart;
    const tabs = p.locator('[data-emoji-groups] [role=tab]'), switchMs = [];
    for (let i = 0; i < 6; i++) {
      const index = i % 2 ? 0 : 1, start = Date.now();
      await tabs.nth(index).click();
      await p.waitForFunction(selected => {
        const tab = document.querySelectorAll('[data-emoji-groups] [role=tab]')[selected];
        const image = document.querySelector('[data-emoji-grid] img');
        return tab && tab.getAttribute('aria-selected') === 'true' && image && image.complete && image.naturalWidth > 0;
      }, index);
      switchMs.push(Date.now() - start);
    }
    const insertStart = Date.now();
    await p.locator('[data-emoji-grid] button').first().click();
    if (!(await input.inputValue()).includes(':emoji[')) throw new Error('emoji not inserted');
    const insertMs = Date.now() - insertStart;
    results.push({width, copies: 20, snapshotCharactersEach: 16000, inputToListUpdateMs: listMs,
      listDebounceMs: 150, firstOpenMs, switchMs, insertMs});
    await context.close();
  }
  return {browser: browser.browserType().name(), version: browser.version(), localOnly: true, results};
}
