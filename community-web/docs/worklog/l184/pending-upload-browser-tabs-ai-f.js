async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18964/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    const source = p.locator('textarea[name=sourceMarkdown]');
    await source.fill('正文和待上传文件');
    let acceptedId, firstUrl;
    await p.route('**/api/v1/me/file-drafts/**', async route => {
      firstUrl = route.request().url();
      const accepted = await route.fetch();
      if (!accepted.ok()) throw new Error('fixture upload was not accepted');
      acceptedId = (await accepted.json()).attachmentId;
      await route.fulfill({status: 503, body: 'response lost'});
    }, {times: 1});
    await p.locator('[data-file-input]').setInputFiles({name: 'pending.tex', mimeType: 'text/plain', buffer: Buffer.from('proof')});
    await p.getByRole('button', {name: '重试', exact: true}).waitFor();
    await p.reload();
    if (await source.inputValue() !== '正文和待上传文件') throw new Error('body lost');
    let restored = p.locator('[data-file-list] li').filter({hasText: 'pending.tex'});
    if (await restored.count() !== 1) throw new Error('pending attachment disappeared after refresh');
    const storedDraft = await p.evaluate(() => Object.keys(localStorage).filter(k => k.startsWith('community-editor-v1:')).map(k => localStorage.getItem(k)).join(''));
    if (storedDraft.includes('proof')) throw new Error('local draft unexpectedly contains file bytes');
    const switcher = await context.newPage();
    async function switchTo(email) {
      await switcher.goto('http://127.0.0.1:18964/login');
      await switcher.locator('form[action="/login"] [name=email]').fill(email);
      await switcher.locator('form[action="/login"] [name=password]').fill('fixture-password');
      await switcher.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    }
    await switchTo('lin.an@campus.example');
    await p.reload();
    if (await source.inputValue() || await restored.count()) throw new Error('draft crossed accounts');
    await switchTo('qiao.bei@outside.example');
    await p.reload();
    restored = p.locator('[data-file-list] li').filter({hasText: 'pending.tex'});
    if (await source.inputValue() !== '正文和待上传文件' || await restored.count() !== 1) throw new Error('original account draft lost');
    await switcher.close();
    await p.screenshot({path: `docs/worklog/l184/pending-upload-${browser.browserType().name()}-${width}.png`, fullPage: true});
    await p.getByRole('button', {name: '发表回复'}).click();
    if (!(await p.locator('[data-file-status]').innerText()).includes('完成附件上传')) throw new Error('pending upload did not block submit');
    const picker = () => restored.getByLabel('重新选择 pending.tex');
    async function select(name, contents) {
      await picker().setInputFiles({name, mimeType: 'text/plain', buffer: Buffer.from(contents)});
    }
    await select('other.tex', 'proof');
    if (!(await p.locator('[data-file-status]').innerText()).includes('名称和大小')) throw new Error('wrong file accepted');
    let retryUrl;
    await p.route('**/api/v1/me/file-drafts/**', async route => {
      retryUrl = route.request().url();
      await route.continue();
    }, {times: 1});
    await select('pending.tex', 'wrong');
    await p.getByRole('button', {name: '重试', exact: true}).waitFor();
    if (retryUrl !== firstUrl || !(await p.locator('[data-file-status]').innerText()).includes('不同文件')) throw new Error('mismatched bytes did not conflict');
    await select('pending.tex', 'proof');
    await restored.getByRole('button', {name: '插入正文'}).waitFor();
    const attached = JSON.parse(await p.locator('[data-file-ids]').inputValue());
    if (attached.length !== 1 || attached[0].id !== acceptedId) throw new Error('retry did not reuse server upload');
    if (JSON.parse(await p.locator('[data-file-pending]').inputValue()).length) throw new Error('pending not cleared');
    await p.reload();
    if (await source.inputValue() !== '正文和待上传文件' || await restored.count() !== 1 ||
        await restored.getByRole('button', {name: '插入正文'}).count() !== 1) throw new Error('confirmed upload did not survive second refresh');
    await p.getByRole('button', {name: '发表回复'}).click();
    const number = new URL(p.url()).searchParams.get('postNumber');
    const link = p.locator('#post-' + number).getByRole('link', {name: '查看附件：pending.tex'});
    await link.waitFor();
    const content = await p.request.get('http://127.0.0.1:18964' + await link.getAttribute('href'));
    if (!content.ok() || await content.text() !== 'proof') throw new Error('published file differs');
    results.push({width, bodyRestored: true, pendingRestored: true, blockedSubmit: true,
      mismatchRejected: true, idempotentRetry: true, accountIsolation: true, published: true});
    await context.close();
  }
  return results;
}

