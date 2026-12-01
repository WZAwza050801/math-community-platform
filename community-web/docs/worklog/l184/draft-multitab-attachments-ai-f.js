async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), a = await context.newPage();
    await a.goto('http://127.0.0.1:18964/login?next=%2Fdiscussions%2F102%2Freply');
    await a.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await a.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await a.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await a.waitForURL('**/discussions/102/reply'); await a.waitForLoadState('load');
    const b = await context.newPage();
    await b.goto('http://127.0.0.1:18964/discussions/102/reply'); await b.waitForLoadState('load');
    await a.locator('textarea[name=sourceMarkdown]').fill('甲的待上传草稿');
    await a.route('**/api/v1/me/file-drafts/**', route => route.fulfill({status: 503, body: 'retry'}), {times: 1});
    await a.locator('[data-file-input]').setInputFiles({name: 'alpha.tex', mimeType: 'text/plain', buffer: Buffer.from('alpha proof')});
    await a.getByRole('button', {name: '重试', exact: true}).waitFor();
    await b.locator('textarea[name=sourceMarkdown]').fill('乙的已上传草稿');
    await b.locator('[data-file-input]').setInputFiles({name: 'beta.tex', mimeType: 'text/plain', buffer: Buffer.from('beta proof')});
    await b.locator('[data-file-list] li').filter({hasText: 'beta.tex'}).getByRole('button', {name: '插入正文'}).waitFor();
    await a.reload(); await a.waitForLoadState('load');
    await b.reload(); await b.waitForLoadState('load');
    if (await a.locator('[data-file-list] li').filter({hasText: 'alpha.tex'}).count() !== 1 ||
        await b.locator('[data-file-list] li').filter({hasText: 'beta.tex'}).count() !== 1 ||
        await b.locator('[data-file-list] li').filter({hasText: 'alpha.tex'}).count()) throw new Error('uploads mixed across tabs');
    const details = b.locator('[data-draft-others]');
    await details.waitFor({state: 'visible'}); await details.locator('summary').click();
    const select = b.locator('[data-draft-other-choice]');
    const alpha = select.locator('option').filter({hasText: '甲的待上传草稿'});
    await select.selectOption(await alpha.first().getAttribute('value'));
    b.once('dialog', dialog => dialog.accept());
    await b.getByRole('button', {name: '恢复所选本机草稿'}).click();
    if (await b.locator('[data-file-list] li').filter({hasText: 'alpha.tex'}).count() !== 1 ||
        await b.locator('[data-file-list] li').filter({hasText: 'beta.tex'}).count()) throw new Error('pending upload mixed during recovery');
    await b.getByRole('button', {name: '发表回复'}).click();
    if (!(await b.locator('[data-file-status]').textContent()).includes('完成附件上传')) throw new Error('pending upload did not block publication');
    await b.waitForFunction(() => [...document.querySelectorAll('[data-draft-other-choice] option')]
      .some(option => option.textContent.includes('乙的已上传草稿')));
    const beta = select.locator('option').filter({hasText: '乙的已上传草稿'});
    await select.selectOption(await beta.first().getAttribute('value'));
    b.once('dialog', dialog => dialog.accept());
    await b.getByRole('button', {name: '恢复所选本机草稿'}).click();
    if (await b.locator('[data-file-list] li').filter({hasText: 'beta.tex'}).count() !== 1 ||
        await b.locator('[data-file-list] li').filter({hasText: 'alpha.tex'}).count() ||
        await b.locator('textarea[name=sourceMarkdown]').inputValue() !== '乙的已上传草稿') throw new Error('replaced attachment draft lost');
    results.push({width, isolatedUploads: true, pendingBlocked: true, replacedAttachmentRecovered: true});
    await context.close();
  }
  return results;
}
