async page => {
  const browser = page.context().browser(), results = [];
  for (const [path, width] of [['/communities/number-theory/compose', 1100], ['/discussions/102/reply?postNumber=3', 390]]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18974/login?next=' + encodeURIComponent(path));
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    const source = p.locator('textarea[name=sourceMarkdown]');
    if (path.includes('/compose')) await p.locator('input[name=title]').fill('附件草稿恢复测试');
    await source.fill('待处理文件与正文');
    await p.route('**/api/v1/me/file-drafts/**', route => route.fulfill({status: 503, body: 'unavailable'}), {times: 1});
    await p.locator('[data-file-input]').setInputFiles({name: 'boundary.txt', mimeType: 'text/plain', buffer: Buffer.from('hello')});
    await p.getByRole('button', {name: '重试', exact: true}).waitFor();
    await p.reload();
    if (await source.inputValue() !== '待处理文件与正文' ||
        await p.locator('[data-file-list] li').filter({hasText: 'boundary.txt'}).count() !== 1) throw new Error('draft restoration');
    if (path.includes('/compose') && await p.locator('input[name=title]').inputValue() !== '附件草稿恢复测试') throw new Error('title lost');
    await p.evaluate(() => {
      const form = document.querySelector('form[data-editor-draft]');
      const base = 'community-editor-v1:' + JSON.stringify([['user', form.dataset.draftOwner], form.getAttribute('action'), form.elements.postNumber?.value || '']);
      const key = sessionStorage.getItem(base + ':current-tab');
      const saved = JSON.parse(localStorage.getItem(key));
      saved.fields.pendingAttachmentJson = '{broken';
      localStorage.setItem(key, JSON.stringify(saved));
    });
    await p.reload();
    const invalid = p.locator('[data-file-list] li').filter({hasText: '无法识别的待上传文件'});
    if (await invalid.count() !== 1) throw new Error('corrupt pending record silently discarded');
    await p.locator('form[data-editor-draft] button[type=submit]').click();
    if (!(await p.locator('[data-file-status]').innerText()).includes('完成附件上传')) throw new Error('corrupt record did not block submit');
    await invalid.getByRole('button', {name: '移除'}).click();
    if (await invalid.count() || await source.inputValue() !== '待处理文件与正文') throw new Error('remove lost content');
    await p.evaluate(() => {
      const form = document.querySelector('form[data-editor-draft]');
      const base = 'community-editor-v1:' + JSON.stringify([['user', form.dataset.draftOwner], form.getAttribute('action'), form.elements.postNumber?.value || '']);
      const key = sessionStorage.getItem(base + ':current-tab');
      const saved = JSON.parse(localStorage.getItem(key));
      saved.fields.attachmentIdsJson = '{broken';
      localStorage.setItem(key, JSON.stringify(saved));
    });
    await p.reload();
    const invalidUploaded = p.locator('[data-file-list] li').filter({hasText: '无法识别的已上传附件记录'});
    if (await invalidUploaded.count() !== 1 || await p.locator('[data-file-ids]').inputValue() !== '{broken') throw new Error('corrupt uploaded record was discarded');
    await p.locator('[data-file-input]').setInputFiles({name: 'new.txt', mimeType: 'text/plain', buffer: Buffer.from('new')});
    if (!(await p.locator('[data-file-status]').innerText()).includes('请先处理')) throw new Error('corrupt record allowed a new upload');
    await p.locator('form[data-editor-draft] button[type=submit]').click();
    if (!(await p.locator('[data-file-status]').innerText()).includes('请先处理')) throw new Error('corrupt uploaded record allowed submit');
    await invalidUploaded.getByRole('button', {name: '移除'}).click();
    if (await source.inputValue() !== '待处理文件与正文' || await p.locator('[data-file-ids]').inputValue() !== '[]') throw new Error('clearing corrupt uploaded record lost body');
    results.push({path, width, restored: true, corruptFailsClosed: true, remove: true, uploadedRecordProtected: true});
    await context.close();
  }
  return results;
}

