async page => {
  const browser = page.context().browser(), results = [];
  for (const mode of ['read-blocked', 'write-blocked', 'submit-blocked']) {
    for (const width of [1100, 390]) {
      const context = await browser.newContext({viewport: {width, height: 844}});
      await context.addInitScript(mode => {
        if (mode === 'read-blocked') Object.defineProperty(window, 'localStorage', {get() { throw new Error('blocked'); }});
        else if (mode === 'write-blocked') Storage.prototype.setItem = function() { throw new Error('quota'); };
      }, mode);
      const p = await context.newPage();
      await p.goto('http://127.0.0.1:18974/login?next=%2Fdiscussions%2F102%2Freply');
      await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
      await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
      await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
      await p.waitForURL('**/discussions/102/reply');
      await p.waitForLoadState('load');
      const input = p.locator('textarea[name=sourceMarkdown]');
      await input.fill('存储不可用时的正文');
      if (mode === 'submit-blocked') await p.evaluate(() => { Storage.prototype.setItem = function() { throw new Error('quota'); }; });
      else if (!(await p.locator('[data-draft-status]').textContent()).includes('无法')) throw new Error('missing storage warning');
      let submitted = false, prompted = false;
      await p.route('**/discussions/102/reply', async route => {
        if (route.request().method() === 'POST') { submitted = true; await route.fulfill({status: 200, body: 'unexpected submission'}); }
        else await route.continue();
      });
      p.once('dialog', async dialog => { prompted = true; await dialog.dismiss(); });
      await p.getByRole('button', {name: '发表回复'}).click();
      if (!prompted || submitted || await input.inputValue() !== '存储不可用时的正文' ||
          !(await p.locator('[data-draft-status]').textContent()).includes('无法')) throw new Error('storage failure did not protect draft: ' + mode);
      p.once('dialog', async dialog => dialog.accept());
      await p.getByRole('button', {name: '发表回复'}).click();
      if (!submitted) throw new Error('explicit retry did not submit: ' + mode);
      results.push({mode, width, cancelPreserved: true, explicitSubmit: true});
      await context.close();
    }
  }
  return results;
}

