async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18942', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    const input = p.locator('textarea[name=sourceMarkdown]'), picker = p.locator('[data-file-input]');
    await input.fill('多页 PDF 预览 ');
    const sample = 'C:/Users/31168/AppData/Local/Temp/community-l184-pdf-preview-multipage-v2.pdf';
    const row = p.locator('[data-file-list] li').filter({hasText: 'community-l184-pdf-preview-multipage-v2.pdf'});
    async function uploadAndInsert() {
      await picker.setInputFiles(sample);
      await row.getByRole('button', {name: '插入正文'}).waitFor();
      await input.evaluate(el => {el.focus(); el.setSelectionRange(el.value.length, el.value.length);});
      await row.getByRole('button', {name: '插入正文'}).click();
      const files = JSON.parse(await p.locator('[data-file-ids]').inputValue());
      return files.find(file => file.name === 'community-l184-pdf-preview-multipage-v2.pdf').id;
    }
    const draftId = await uploadAndInsert();
    await p.getByRole('button', {name: '整篇预览'}).click();
    const previewLink = p.locator(`[data-preview-output] a[href="/pdf-preview/draft/${draftId}"]`);
    await previewLink.waitFor();
    const popup = p.waitForEvent('popup');
    await previewLink.click();
    const viewer = await popup;
    await viewer.locator('[data-pdf-page]').getByText('第 1 / 3 页').waitFor({timeout: 30000});
    const first = await viewer.locator('canvas').evaluate(c => ({width: c.width, height: c.height}));
    if (!first.width || !first.height || first.width * first.height > 6000000) throw new Error('invalid canvas dimensions');
    await viewer.getByRole('button', {name: '下一页'}).click();
    await viewer.locator('[data-pdf-page]').getByText('第 2 / 3 页').waitFor();
    await viewer.getByRole('button', {name: '放大页面'}).click();
    await viewer.locator('[data-pdf-zoom]').getByText('125%').waitFor();
    await viewer.screenshot({path: `docs/worklog/l184/pdf-session-regression-${browser.browserType().name()}-${width}.png`});
    await p.getByRole('button', {name: '返回编辑'}).click();
    await row.getByRole('button', {name: '移除'}).click();
    await row.waitFor({state: 'detached'});
    await viewer.evaluate(() => window.dispatchEvent(new Event('focus')));
    await viewer.getByRole('status').getByText('附件已不可访问，请返回原讨论核对。').waitFor();
    if (await viewer.locator('canvas').evaluate(c => c.width !== 0)) throw new Error('revoked page still visible');
    await viewer.close();
    await input.fill('发表多页 PDF ');
    const publishedId = await uploadAndInsert();
    await p.getByRole('button', {name: '发表回复'}).click();
    await p.waitForURL(/\/discussions\/102\?postNumber=\d+/);
    const number = new URL(p.url()).searchParams.get('postNumber'), floor = p.locator('#post-' + number);
    const viewerPath = `/pdf-preview/public/${publishedId}`;
    await floor.locator(`[data-pdf-post-body] a[href="${viewerPath}"]`).waitFor();
    await floor.locator(`a[href="/api/v1/attachments/${publishedId}/content"]`).waitFor();
    await floor.locator(`[data-pdf-post-body] a[href="${viewerPath}"]`).click();
    await p.locator('[data-pdf-page]').getByText('第 1 / 3 页').waitFor({timeout: 30000});
    results.push({width, staged: true, pages: 3, revoked: true, published: number, oldDownloadLink: true});
    await context.close();
  }
  return results;
}
