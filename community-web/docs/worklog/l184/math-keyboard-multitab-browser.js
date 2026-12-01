async page => {
  const browser = page.context().browser(), results = [], base = 'http://127.0.0.1:18966';
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), a = await context.newPage();
    await a.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    const login = a.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    await a.waitForURL('**/discussions/102/reply');
    const b = await context.newPage(); await b.goto(base + '/discussions/102/reply');
    async function open(p) {
      await p.locator('summary').filter({hasText: '公式'}).click();
      await p.getByRole('button', {name: '数学键盘', exact: true}).click();
      await p.locator('math-field').waitFor({state: 'visible'});
      await p.waitForFunction(() => window.mathVirtualKeyboard?.visible);
      await p.waitForTimeout(250);
    }
    async function formula(p) { return await p.locator('math-field').evaluate(el => el.value); }
    async function enter(p, count) {
      for (let i = 0; i < count; i++) await p.locator('[data-keycap-value="x"]').first().click();
      await p.waitForFunction(expected => document.querySelector('math-field')?.value === expected, 'x'.repeat(count));
    }
    await a.locator('textarea[name=sourceMarkdown]').fill('草稿甲独立正文');
    await open(a); await enter(a, 1); await a.getByRole('button', {name: '关闭', exact: true}).click();
    await b.locator('textarea[name=sourceMarkdown]').fill('草稿乙独立正文');
    await open(b); await enter(b, 2); await b.getByRole('button', {name: '关闭', exact: true}).click();
    await a.reload(); await b.reload();
    await open(a); await open(b);
    if (await formula(a) !== 'x' || await formula(b) !== 'xx' ||
        await a.locator('textarea[name=sourceMarkdown]').inputValue() !== '草稿甲独立正文' ||
        await b.locator('textarea[name=sourceMarkdown]').inputValue() !== '草稿乙独立正文') throw new Error('tabs mixed text or formula');
    await a.getByRole('button', {name: '关闭', exact: true}).click();
    await b.getByRole('button', {name: '关闭', exact: true}).click();
    const details = b.locator('[data-draft-others]'); await details.waitFor({state: 'visible'}); await details.locator('summary').click();
    const select = b.locator('[data-draft-other-choice]');
    async function restore(text) {
      const option = select.locator('option').filter({hasText: text}).first();
      try { await option.waitFor({state: 'attached', timeout: 5000}); }
      catch (_) {
        const state = await b.evaluate(() => ({status: document.querySelector('[data-draft-status]').textContent,
          scratch: document.querySelector('[name=mathScratch]').value,
          options: [...document.querySelectorAll('[data-draft-other-choice] option')].map(o => o.textContent),
          drafts: Object.keys(localStorage).filter(k => k.includes(':snapshot:')).map(k => {
            try { const v = JSON.parse(localStorage.getItem(k)); return {body: v.fields?.sourceMarkdown, scratch: v.fields?.mathScratch}; }
            catch (_) { return {bad: true}; }
          })}));
        throw new Error('copy not offered: ' + text + ' ' + JSON.stringify(state));
      }
      await select.selectOption(await option.getAttribute('value'));
      b.once('dialog', dialog => dialog.accept());
      await b.getByRole('button', {name: '恢复所选本机草稿'}).click();
    }
    await restore('草稿甲独立正文');
    if (await formula(b) !== 'x' || await b.locator('textarea[name=sourceMarkdown]').inputValue() !== '草稿甲独立正文') throw new Error('restored other formula mismatch');
    await restore('草稿乙独立正文');
    if (await formula(b) !== 'xx') throw new Error('replaced formula not archived');
    await b.locator('textarea[name=sourceMarkdown]').fill('');
    const first = select.locator('option').filter({hasText: '草稿甲独立正文'}).first();
    await first.waitFor({state: 'attached'});
    await select.selectOption(await first.getAttribute('value'));
    await b.evaluate(() => {
      window.__originalScratchSetItem = Storage.prototype.setItem;
      Storage.prototype.setItem = function(key, value) {
        if (String(key).includes(':snapshot:')) throw new Error('quota');
        return window.__originalScratchSetItem.call(this, key, value);
      };
      document.querySelector('textarea[name=sourceMarkdown]').dispatchEvent(new Event('input', {bubbles: true}));
    });
    await b.getByRole('button', {name: '恢复所选本机草稿'}).click();
    if (await formula(b) !== 'xx' || await b.locator('textarea[name=sourceMarkdown]').inputValue() !== '' ||
        !(await b.locator('[data-draft-status]').textContent()).includes('本机存储不可用')) throw new Error('quota failure replaced formula-only draft');
    await b.evaluate(() => { Storage.prototype.setItem = window.__originalScratchSetItem; });
    const acceptRetry = dialog => dialog.accept();
    b.on('dialog', acceptRetry);
    await b.getByRole('button', {name: '恢复所选本机草稿'}).click();
    b.off('dialog', acceptRetry);
    if (await formula(b) !== 'xx' || await b.locator('textarea[name=sourceMarkdown]').inputValue() !== '' ||
        !(await b.locator('[data-draft-status]').textContent()).includes('本机存储不可用')) throw new Error('recovery proceeded while storage was marked unavailable');
    await b.reload(); await b.waitForLoadState('load');
    if (!await b.locator('[data-math-pending-status]').isVisible()) throw new Error('last saved formula missing after reload');
    await open(b);
    if (await formula(b) !== 'xx') throw new Error('quota reload lost last saved formula');
    await b.getByRole('button', {name: '关闭', exact: true}).click();
    await details.waitFor({state: 'visible'}); await details.locator('summary').click();
    await restore('草稿甲独立正文');
    await restore('未插入公式：xx');
    if (await formula(b) !== 'xx' || await b.locator('textarea[name=sourceMarkdown]').inputValue() !== '') throw new Error('formula-only working draft not archived');
    await b.reload(); await b.waitForLoadState('load');
    if (await b.locator('textarea[name=sourceMarkdown]').inputValue() !== '' || !await b.locator('[data-math-pending-status]').isVisible()) throw new Error('formula-only draft not restored on refresh');
    await open(b);
    if (await formula(b) !== 'xx') throw new Error('formula-only scratch lost on refresh');
    await b.getByRole('button', {name: '关闭', exact: true}).click();
    await details.waitFor({state: 'visible'}); await details.locator('summary').click();
    await b.evaluate(() => {
      const form = document.querySelector('form[data-editor-draft]');
      const base = 'community-editor-v1:' + JSON.stringify([['user', form.dataset.draftOwner], form.getAttribute('action'), '']);
      localStorage.setItem(base + ':snapshot:legacy-math-test', JSON.stringify({fields: {sourceMarkdown: '旧版本无键盘草稿', intentId: 'legacy-math-test'}, unconfirmed: [], updatedAt: Date.now() + 1000}));
    });
    await b.locator('textarea[name=sourceMarkdown]').fill('触发副本列表更新');
    await restore('旧版本无键盘草稿');
    if (await formula(b) !== '' || await b.locator('[data-math-pending-status]').isVisible()) throw new Error('legacy draft inherited another formula');
    results.push({width, independentTabs: true, switching: true, quotaProtected: true, formulaOnlyArchived: true, formulaOnlyRefresh: true, legacyCleared: true});
    await context.close();
  }
  return {browser: browser.browserType().name(), results};
}
