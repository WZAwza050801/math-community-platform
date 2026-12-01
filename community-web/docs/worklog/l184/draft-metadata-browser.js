async page => {
  const browser = page.context().browser(), results = [];
  for (const [path, selector, value] of [
    ['/communities/number-theory/compose', '[name=problemUid]', 'P-123'],
    ['/discussions/102/reply?postNumber=3', '[name=excerpt]', '更改过的引用片段']
  ]) {
    const context = await browser.newContext({viewport: {width: 390, height: 844}}), p = await context.newPage();
    await p.goto('http://127.0.0.1:18978/login?next=' + encodeURIComponent(path));
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL(url => url.pathname === path.split('?')[0]);
    await p.waitForLoadState('load');
    await p.evaluate(() => {
      const form = document.querySelector('form[data-editor-draft]');
      const quote = form.elements.postNumber ? form.elements.postNumber.value : '';
      const key = 'community-editor-v1:' + JSON.stringify([['user', form.dataset.draftOwner], form.getAttribute('action'), quote]);
      const fields = {sourceMarkdown: '旧稿正文', intentId: 'legacy-intent-123', attachmentId: '', attachmentIdsJson: '[]'};
      if (form.elements.excerpt) fields.excerpt = '旧稿引用';
      if (form.elements.problemUid) fields.problemUid = 'P-OLD';
      localStorage.setItem(key, JSON.stringify({submitted: true, fields}));
    });
    await p.reload();
    await p.waitForLoadState('load');
    await p.locator(selector).fill(value);
    let prompted = false;
    p.once('dialog', async dialog => { prompted = true; await dialog.dismiss(); });
    await p.getByRole('button', {name: '恢复待确认的草稿'}).click();
    if (!prompted || await p.locator(selector).inputValue() !== value) throw new Error('changed metadata lost: ' + path);
    results.push({path, modifiedMetadataProtected: true});
    await context.close();
  }
  return results;
}
