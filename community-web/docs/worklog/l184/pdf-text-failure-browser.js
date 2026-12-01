async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18924', results = [];
  for (const mode of ['extract-error', 'late-extraction']) {
    const context = await browser.newContext({viewport: {width: 390, height: 844}}), p = await context.newPage();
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
    await viewer.route('**/static/pdf-preview.js?*', async route => {
      const response = await route.fetch();
      const script = await response.text();
      const inject = mode === 'extract-error'
        ? "const lib = await import('/static/vendor/pdfjs/6.5.438/pdf.min.js'); lib.TextLayer.prototype.render = () => Promise.reject(new Error('synthetic text failure'));\n"
        : "const lib = await import('/static/vendor/pdfjs/6.5.438/pdf.min.js'); const original = lib.TextLayer.prototype.render; lib.TextLayer.prototype.render = function() { return original.call(this).then(() => { window.pdfTextReady = true; return new Promise(resolve => setTimeout(resolve, 1200)); }); };\n";
      await route.fulfill({response, body: inject + script});
    });
    await viewer.goto(base + '/pdf-preview/draft/' + id);
    if (mode === 'extract-error') {
      await viewer.getByRole('status').getByText('页面文字暂时无法选择，仍可查看或下载原文件。').waitFor({timeout: 30000});
      if (!(await viewer.locator('[data-pdf-canvas]').evaluate(c => c.width > 0))) throw new Error('canvas unavailable on text failure');
      if (!(await viewer.getByRole('link', {name: '下载原文件'}).isVisible())) throw new Error('download unavailable on text failure');
    } else {
      await viewer.waitForFunction(() => window.pdfTextReady === true, null, {timeout: 30000});
      await viewer.evaluate(() => { Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => 'hidden'});
        document.dispatchEvent(new Event('visibilitychange')); });
      await viewer.waitForTimeout(1500);
      if (await viewer.locator('[data-pdf-text-layer] span').count()) throw new Error('late text extraction exposed hidden content');
      if (await viewer.locator('[data-pdf-canvas]').evaluate(c => c.width !== 0)) throw new Error('hidden canvas retained pixels');
    }
    await viewer.close();
    await row.getByRole('button', {name: '移除'}).click();
    await row.waitFor({state: 'detached'});
    results.push({mode, result: 'passed'});
    await context.close();
  }
  return results;
}
