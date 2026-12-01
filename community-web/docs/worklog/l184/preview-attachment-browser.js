async page => {
  const base = 'http://127.0.0.1:18960', browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    const input = p.locator('textarea[name=sourceMarkdown]'), fileInput = p.locator('[data-file-input]');
    const output = p.locator('[data-preview-output]'), previewStatus = p.locator('[data-preview-status]');
    await input.fill('公式 \\(x>0\\) 附图 ');
    await fileInput.setInputFiles('D:/数学研究平台开发/community-web/site_app/static/emoji/compass-cat-wave.png');
    let row = p.locator('[data-file-list] li').filter({hasText: 'compass-cat-wave.png'});
    await row.getByRole('button', {name: '插入正文'}).waitFor();
    await row.getByRole('button', {name: '插入正文'}).click();
    const source = await input.inputValue();
    await p.getByRole('button', {name: '整篇预览'}).click();
    await output.locator('img').waitFor();
    await output.locator('.katex').waitFor();
    await row.getByRole('button', {name: '插入正文'}).click();
    await p.locator('[data-file-status]').getByText('请先返回编辑，再插入附件。').waitFor();
    if (await input.inputValue() !== source || !await output.isVisible()) throw new Error('preview insert altered source');
    await row.getByRole('button', {name: '移除'}).click();
    await row.waitFor({state: 'detached'});
    await previewStatus.getByText('附件已变化，请重新预览。').waitFor();
    if (await output.isVisible() || await output.locator('img').count() || !(await input.isVisible()) ||
        await input.inputValue() !== source) throw new Error('removed image remained in preview or source changed');
    await p.screenshot({path: `docs/worklog/l184/preview-attachment-${browser.browserType().name()}-${width}.png`, fullPage: true});
    await p.reload();
    await p.waitForFunction(value => document.querySelector('textarea[name=sourceMarkdown]').value === value, source);
    if (await p.locator('[data-file-list] li').count()) throw new Error('removed file restored');

    await input.fill('保留中文 \\(x^2>0\\)');
    await fileInput.setInputFiles({name: 'race.txt', mimeType: 'text/plain', buffer: Buffer.from('race')});
    row = p.locator('[data-file-list] li').filter({hasText: 'race.txt'});
    await row.getByRole('button', {name: '插入正文'}).waitFor();
    let start, release;
    const started = new Promise(resolve => {start = resolve;}), gate = new Promise(resolve => {release = resolve;});
    await p.route('**/api/v1/content/preview', async route => {start(); await gate; await route.continue();}, {times: 1});
    await p.getByRole('button', {name: '整篇预览'}).click();
    await started;
    const response = p.waitForResponse(resp => resp.url().endsWith('/api/v1/content/preview'));
    await row.getByRole('button', {name: '移除'}).click();
    await previewStatus.getByText('附件已变化，请重新预览。').waitFor();
    release();
    await response;
    await p.evaluate(() => new Promise(resolve => setTimeout(resolve, 0)));
    if (await output.isVisible() || !(await input.isVisible()) || await input.inputValue() !== '保留中文 \\(x^2>0\\)') throw new Error('late preview restored');

    await p.getByRole('button', {name: '整篇预览'}).click();
    await output.locator('.katex').waitFor();
    await fileInput.setInputFiles({name: 'new.txt', mimeType: 'text/plain', buffer: Buffer.from('new')});
    await previewStatus.getByText('附件已变化，请重新预览。').waitFor();
    await p.locator('[data-file-list] li').filter({hasText: 'new.txt'}).getByRole('button', {name: '插入正文'}).waitFor();
    if (await output.isVisible() || !(await input.isVisible())) throw new Error('new upload left stale preview');
    await p.getByRole('button', {name: '整篇预览'}).click();
    await output.locator('.katex').waitFor();
    if (await input.inputValue() !== '保留中文 \\(x^2>0\\)') throw new Error('source changed');
    await p.getByRole('button', {name: '返回编辑'}).click();
    await p.locator('[data-file-list] li').filter({hasText: 'new.txt'}).getByRole('button', {name: '插入正文'}).click();
    const [{id}] = JSON.parse(await p.locator('[data-file-ids]').inputValue());
    await p.getByRole('button', {name: '整篇预览'}).click();
    await output.locator(`a[href="/api/v1/me/file-drafts/${id}/content"]`).waitFor();
    await p.getByRole('button', {name: '返回编辑'}).click();
    await p.getByRole('button', {name: '发表回复'}).click();
    await p.waitForURL(/\/discussions\/102\?postNumber=\d+/);
    const floor = p.locator('#post-' + new URL(p.url()).searchParams.get('postNumber'));
    await floor.locator(`a[href="/api/v1/attachments/${id}/content"]`).first().waitFor();
    const file = await context.request.get(base + `/api/v1/attachments/${id}/content`);
    if (!file.ok() || await file.text() !== 'new') throw new Error('published attachment missing');
    await p.goto(base + '/discussions/102/reply');
    await input.fill('旧附件草稿正文');
    await p.locator('[data-image-id]').evaluate(el => {
      el.value = 'img-00000000000000000000000000000001';
      el.dispatchEvent(new Event('change', {bubbles: true}));
    });
    const legacy = p.locator('[data-file-list] li').filter({hasText: '已恢复的旧版图片'});
    await legacy.waitFor();
    await p.getByRole('button', {name: '整篇预览'}).click();
    await output.getByText('旧附件草稿正文').waitFor();
    await legacy.getByRole('button', {name: '移除'}).click();
    await previewStatus.getByText('附件已变化，请重新预览。').waitFor();
    if (await output.isVisible() || await input.inputValue() !== '旧附件草稿正文') throw new Error('legacy removal left preview');
    results.push({width, previewInsertExplained: true, removalInvalidated: true, refresh: true,
      lateResponseIgnored: true, uploadInvalidated: true, repreviewAndPublish: true, legacyRemoval: true});
    await context.close();
  }
  return results;
}
