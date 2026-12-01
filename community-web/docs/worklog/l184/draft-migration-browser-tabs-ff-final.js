async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto('http://127.0.0.1:18971/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    await p.waitForLoadState('load');
    await p.evaluate(() => {
      const form = document.querySelector('form[data-editor-draft]');
      const key = 'community-editor-v1:' + JSON.stringify([['user', form.dataset.draftOwner], form.getAttribute('action'), '']);
      localStorage.setItem(key, JSON.stringify({submitted: true, fields: {
        sourceMarkdown: '旧格式待确认稿', intentId: 'legacy-intent-123', attachmentId: '', attachmentIdsJson: '[]'
      }}));
    });
    await p.reload();
    const source = p.locator('textarea[name=sourceMarkdown]');
    await p.getByRole('button', {name: '恢复待确认的草稿'}).waitFor();
    await source.fill('当前另有草稿');
    await p.reload();
    if (await source.inputValue() !== '当前另有草稿' || !await p.getByRole('button', {name: '恢复待确认的草稿'}).isVisible()) throw new Error('legacy migration');
    let release, reached;
    const started = new Promise(resolve => { reached = resolve; });
    await p.route('**/api/v1/me/file-drafts/**', async route => {
      reached();
      await new Promise(resolve => { release = resolve; });
      await route.continue();
    }, {times: 1});
    await p.locator('[data-file-input]').setInputFiles({name: 'inflight.tex', mimeType: 'text/plain', buffer: Buffer.from('proof')});
    await started;
    await p.getByRole('button', {name: '恢复待确认的草稿'}).click();
    if (!(await p.locator('[data-draft-status]').innerText()).includes('等待当前附件上传完成')) throw new Error('active upload not protected');
    if (await source.inputValue() !== '当前另有草稿') throw new Error('active upload switch lost body');
    release();
    await p.locator('[data-file-list] li').filter({hasText: 'inflight.tex'}).getByRole('button', {name: '插入正文'}).waitFor();
    p.once('dialog', dialog => dialog.dismiss());
    await p.getByRole('button', {name: '恢复待确认的草稿'}).click();
    if (await source.inputValue() !== '当前另有草稿') throw new Error('dismissed restore lost current draft');
    p.once('dialog', dialog => dialog.accept());
    await p.getByRole('button', {name: '恢复待确认的草稿'}).click();
    if (await source.inputValue() !== '旧格式待确认稿' || await p.locator('[data-file-list] li').count()) throw new Error('draft attachment state mixed');
    results.push({width, oldStorage: true, activeUploadProtected: true, noMixedAttachments: true});
    await context.close();
  }
  return results;
}

