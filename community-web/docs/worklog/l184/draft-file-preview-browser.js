async page => {
  const base = 'http://127.0.0.1:18958', browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}, acceptDownloads: true});
    const p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F5001%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/5001/reply');
    const input = p.locator('textarea[name=sourceMarkdown]'), picker = p.locator('[data-file-input]');
    await input.fill('中文草稿 ');
    await picker.setInputFiles('C:/Users/31168/AppData/Local/Temp/community-l184-mixed-acceptance-v1.pdf');
    const pdfRow = p.locator('[data-file-list] li').filter({hasText: 'community-l184-mixed-acceptance-v1.pdf'});
    await pdfRow.getByRole('button', {name: '插入正文'}).waitFor();
    await picker.setInputFiles({name: 'proof.tex', mimeType: 'text/plain', buffer: Buffer.from('synthetic proof')});
    const textRow = p.locator('[data-file-list] li').filter({hasText: 'proof.tex'});
    await textRow.getByRole('button', {name: '插入正文'}).waitFor();
    await picker.setInputFiles('D:/数学研究平台开发/community-web/site_app/static/emoji/compass-cat-wave.png');
    const imageRow = p.locator('[data-file-list] li').filter({hasText: 'compass-cat-wave.png'});
    await imageRow.getByRole('button', {name: '插入正文'}).waitFor();
    for (const row of [pdfRow, textRow, imageRow]) await row.getByRole('button', {name: '插入正文'}).click();
    const saved = await input.inputValue(), files = JSON.parse(await p.locator('[data-file-ids]').inputValue());
    const pdf = files.find(item => item.mediaType === 'application/pdf');
    const text = files.find(item => item.name === 'proof.tex');
    const image = files.find(item => item.mediaType === 'image/png');
    if (!pdf || !text || !image) throw new Error('staged files missing');
    await p.getByRole('button', {name: '整篇预览'}).click();
    const preview = p.locator('[data-preview-output]');
    const pdfPath = `/api/v1/me/file-drafts/${pdf.id}/content`, textPath = `/api/v1/me/file-drafts/${text.id}/content`;
    const imagePath = `/api/v1/me/file-drafts/${image.id}/content`;
    const pdfLink = preview.locator(`a[href="${pdfPath}"]`);
    await pdfLink.waitFor();
    if (await pdfLink.getAttribute('target') !== '_blank' || !(await pdfLink.getAttribute('rel')).includes('noopener')) throw new Error('PDF does not preserve editor');
    await preview.locator(`a[href="${textPath}"]`).waitFor();
    await preview.locator(`a[href="${imagePath}"] img[src="${imagePath}"]`).waitFor();
    const pdfResponse = await context.request.get(base + pdfPath), textResponse = await context.request.get(base + textPath);
    if (!pdfResponse.ok() || !pdfResponse.headers()['content-type'].startsWith('application/pdf') ||
        !pdfResponse.headers()['content-disposition'].startsWith('inline')) throw new Error('draft PDF preview');
    if (!textResponse.ok() || await textResponse.text() !== 'synthetic proof' ||
        !textResponse.headers()['content-disposition'].startsWith('attachment')) throw new Error('draft text download');
    const guest = await browser.newContext(), other = await guest.newPage();
    if ((await guest.request.get(base + pdfPath)).status() !== 401) throw new Error('guest accessed draft');
    await other.goto(base + '/login');
    await other.locator('form[action="/login"] [name=email]').fill('lin.an@campus.example');
    await other.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await other.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    if ((await guest.request.get(base + pdfPath)).status() !== 404 ||
        (await guest.request.get(base + textPath)).status() !== 404) throw new Error('other user accessed draft');
    await guest.close();
    let pdfPage;
    let pdfAction;
    if (browser.browserType().name() === 'firefox') {
      pdfPage = await context.newPage();
      const event = pdfPage.waitForEvent('download');
      try { await pdfPage.goto(base + pdfPath); } catch (error) {
        if (!String(error).includes('Download is starting')) throw error;
      }
      const download = await event;
      if (await download.failure() || !download.suggestedFilename().endsWith('.pdf')) throw new Error('Firefox PDF download');
      pdfAction = 'headless download';
    } else {
      const popup = context.waitForEvent('page');
      await pdfLink.click();
      pdfPage = await popup;
      await pdfPage.waitForURL('**' + pdfPath);
      await pdfPage.waitForLoadState('load');
      await pdfPage.waitForTimeout(1000);
      await pdfPage.screenshot({path: `docs/worklog/l184/draft-file-preview-pdf-${browser.browserType().name()}-${width}.png`});
      pdfAction = 'inline new tab';
    }
    await pdfPage.close();
    const downloadEvent = p.waitForEvent('download');
    await preview.locator(`a[href="${textPath}"]`).click();
    const download = await downloadEvent;
    if (await download.failure() || download.suggestedFilename() !== 'proof.tex') throw new Error('download action');
    if (await input.inputValue() !== saved) throw new Error('preview changed source');
    await p.screenshot({path: `docs/worklog/l184/draft-file-preview-${browser.browserType().name()}-${width}.png`, fullPage: true});
    for (const row of [pdfRow, textRow, imageRow]) await row.getByRole('button', {name: '移除'}).click();
    if (await input.inputValue() !== saved) throw new Error('remove changed source');
    results.push({width, pdfResponseInline: true, pdfAction, textDownloaded: true, imageLink: true, guestAndOtherDenied: true, sourceKept: true});
    await context.close();
  }
  return results;
}
