async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18924', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL('**/discussions/102/reply'), p.locator('form[action="/login"] button').click()]);
    const filename = 'community-l184-pdf-preview-multipage-v2.pdf';
    await p.locator('[data-file-input]').setInputFiles('C:/Users/31168/AppData/Local/Temp/' + filename);
    const row = p.locator('[data-file-list] li').filter({hasText: filename});
    await row.getByRole('button', {name: '插入正文'}).waitFor();
    const id = JSON.parse(await p.locator('[data-file-ids]').inputValue()).find(file => file.name === filename).id;
    const viewer = await context.newPage();
    await viewer.goto(base + '/pdf-preview/draft/' + id);
    await viewer.locator('[data-pdf-page]').getByText('第 1 / 3 页').waitFor({timeout: 30000});
    const text = viewer.locator('[data-pdf-text-layer]');
    await text.getByText('数学社区 PDF 示例 第 1 页', {exact: false}).waitFor({timeout: 10000});
    const selection = await text.evaluate(el => {
      const node = [...el.querySelectorAll('span')].find(item => item.textContent.includes('数学社区'));
      const range = document.createRange(); range.selectNodeContents(node);
      const selected = window.getSelection(); selected.removeAllRanges(); selected.addRange(range);
      return selected.toString();
    });
    if (!selection.includes('数学社区')) throw new Error('Chinese text cannot be selected');
    const target = text.locator('span').filter({hasText: '数学社区 PDF 示例 第 1 页'}).first();
    const box = await target.boundingBox();
    if (!box || box.width < 20 || box.height < 5) throw new Error('text overlay is not laid out');
    await viewer.mouse.move(box.x + 1, box.y + box.height / 2);
    await viewer.mouse.down();
    await viewer.mouse.move(box.x + box.width - 1, box.y + box.height / 2, {steps: 10});
    await viewer.mouse.up();
    const dragSelection = await viewer.evaluate(() => window.getSelection().toString());
    if (!dragSelection.includes('数学社区')) throw new Error(`mouse selection failed: ${dragSelection}`);
    let clipboard = null;
    if (browser.browserType().name() === 'chromium') {
      await context.grantPermissions(['clipboard-read', 'clipboard-write'], {origin: base});
      await viewer.keyboard.press('Control+C');
      clipboard = await viewer.evaluate(() => navigator.clipboard.readText());
      if (!clipboard.includes('数学社区')) throw new Error('clipboard did not receive selected Chinese text');
    }
    await viewer.getByRole('button', {name: '下一页'}).click();
    await text.getByText('数学社区 PDF 示例 第 2 页', {exact: false}).waitFor();
    if ((await text.innerText()).includes('第 1 页')) throw new Error('old page text remained after turning');
    await viewer.getByRole('button', {name: '放大页面'}).click();
    await viewer.locator('[data-pdf-zoom]').getByText('125%').waitFor();
    await text.getByText('数学社区 PDF 示例 第 2 页', {exact: false}).waitFor();
    await viewer.screenshot({path: `docs/worklog/l184/pdf-text-${browser.browserType().name()}-${width}.png`});
    await text.evaluate(el => { const range = document.createRange(); range.selectNodeContents(el.querySelector('span'));
      const selected = window.getSelection(); selected.removeAllRanges(); selected.addRange(range); });
    await viewer.evaluate(() => { window.testVisibility = 'hidden'; Object.defineProperty(document, 'visibilityState',
      {configurable: true, get: () => window.testVisibility}); document.dispatchEvent(new Event('visibilitychange')); });
    if (await viewer.locator('[data-pdf-text-layer] span').count()) throw new Error('hidden viewer retained selectable text');
    if (await viewer.evaluate(() => window.getSelection().toString())) throw new Error('hidden viewer retained text selection');
    await row.getByRole('button', {name: '移除'}).click();
    await row.waitFor({state: 'detached'});
    await viewer.evaluate(() => { window.testVisibility = 'visible'; document.dispatchEvent(new Event('visibilitychange')); });
    await viewer.getByRole('status').getByText('附件已不可访问，请返回原讨论核对。').waitFor();
    if (await viewer.locator('[data-pdf-text-layer] span').count()) throw new Error('revoked viewer retained selectable text');
    await viewer.close();
    await p.bringToFront();
    await p.locator('textarea[name=sourceMarkdown]').fill('公开 PDF 阅读样本');
    await p.locator('[data-file-input]').setInputFiles('C:/Users/31168/AppData/Local/Temp/' + filename);
    await row.getByRole('button', {name: '插入正文'}).waitFor();
    const publishedId = JSON.parse(await p.locator('[data-file-ids]').inputValue()).find(file => file.name === filename).id;
    await row.getByRole('button', {name: '插入正文'}).click();
    await Promise.all([p.waitForURL(/\/discussions\/102\?postNumber=\d+/), p.getByRole('button', {name: '发表回复'}).click()]);
    await p.locator(`a[href="/pdf-preview/public/${publishedId}"]`).first().click();
    await p.locator('[data-pdf-text-layer]').getByText('数学社区 PDF 示例 第 1 页', {exact: false}).waitFor({timeout: 30000});
    results.push({width, selectedChinese: selection, mouseSelection: dragSelection, clipboard, page: 2, zoom: '125%', hiddenAndRevoked: 'cleared', published: 'readable'});
    await context.close();
  }
  return results;
}
