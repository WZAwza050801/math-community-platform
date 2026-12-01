async page => {
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}});
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18978/login?next=%2Fdiscussions%2F102%2Freply');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    await p.waitForLoadState('load');
    const source = p.locator('textarea[name=sourceMarkdown]');
    await source.fill('证明正文 ');
    let failed = false;
    await p.route('**/api/v1/me/file-drafts/**', async route => {
      if (route.request().method() === 'POST' && !failed) {
        failed = true;
        await route.fulfill({status: 503, body: 'temporary failure'});
      } else await route.continue();
    });
    await source.evaluate(el => {
      const transfer = new DataTransfer();
      transfer.items.add(new File(['\\documentclass{article}\n\\begin{document}Proof.\\end{document}'], 'proof.tex', {type: 'text/plain'}));
      el.dispatchEvent(new ClipboardEvent('paste', {clipboardData: transfer, bubbles: true, cancelable: true}));
    });
    await p.getByRole('button', {name: '重试'}).waitFor({state: 'visible'});
    if (await source.inputValue() !== '证明正文 ') throw new Error('upload failure lost draft');
    await p.getByRole('button', {name: '重试'}).click();
    await p.getByRole('button', {name: '插入正文'}).waitFor({state: 'visible'});
    await source.evaluate(el => { el.focus(); el.setSelectionRange(el.value.length, el.value.length); });
    await p.getByRole('button', {name: '插入正文'}).click();
    if (!String(await source.inputValue()).includes('[proof.tex](/api/v1/attachments/file-')) throw new Error('attachment insertion');
    await source.evaluate(el => {
      const transfer = new DataTransfer();
      transfer.items.add(new File(['dragged proof'], 'dragged.txt', {type: 'text/plain'}));
      el.dispatchEvent(new DragEvent('drop', {dataTransfer: transfer, bubbles: true, cancelable: true}));
    });
    await p.locator('[data-file-list] li').filter({hasText: 'dragged.txt'}).getByRole('button', {name: '移除'}).waitFor({state: 'visible'});
    await p.locator('[data-file-list] li').filter({hasText: 'dragged.txt'}).getByRole('button', {name: '移除'}).click();
    await p.locator('[data-file-list] li').filter({hasText: 'dragged.txt'}).waitFor({state: 'detached'});
    const before = await source.inputValue();
    await p.reload();
    if (await source.inputValue() !== before || !await p.locator('[data-file-list] li').filter({hasText: 'proof.tex'}).count()) throw new Error('attachment draft recovery');
    await p.getByRole('button', {name: '发表回复'}).click();
    const link = p.getByRole('link', {name: 'proof.tex'}).first();
    await link.waitFor({state: 'visible'});
    const href = await link.getAttribute('href');
    const download = await p.request.get('http://127.0.0.1:18978' + href);
    if (download.status() !== 200 || !download.headers()['content-disposition'].startsWith('attachment')) throw new Error('published attachment download');
    results.push({width, syntheticPaste: true, syntheticDrop: true, retry: true, removal: true, draftRecovery: true, publishAndDownload: true});
    await context.close();
  }
  return results;
}

