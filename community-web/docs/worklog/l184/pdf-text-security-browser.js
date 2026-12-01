async page => {
  const browser = page.context().browser(), context = await browser.newContext({viewport: {width: 1100, height: 844}});
  const dialogs = [], results = [], p = await context.newPage();
  context.on('page', child => child.on('dialog', async dialog => { dialogs.push(dialog.type()); await dialog.dismiss(); }));
  await p.goto('http://127.0.0.1:18924/login?next=%2Fdiscussions%2F102%2Freply');
  await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
  await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
  await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
  await p.waitForURL('**/discussions/102/reply');
  const files = [
    {name: 'large-image.pdf', input: 'C:/Users/31168/AppData/Local/Temp/community-l184-pdf-preview-large-image-v2.pdf', expected: 'inspect'},
    {name: 'damaged.pdf', input: {name: 'damaged.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4\n%%EOF\n')}, expected: 'error'},
    {name: 'action.pdf', input: 'C:/Users/31168/AppData/Local/Temp/community-l184-pdf-preview-action-v1.pdf', expected: 'page'},
  ];
  for (const item of files) {
    const filename = typeof item.input === 'string' ? item.input.split('/').pop() : item.input.name;
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill('测试附件 ');
    await p.locator('[data-file-input]').setInputFiles(item.input);
    const row = p.locator('[data-file-list] li').filter({hasText: filename});
    await row.getByRole('button', {name: '插入正文'}).waitFor();
    await input.evaluate(el => {el.focus();el.setSelectionRange(el.value.length,el.value.length);});
    await row.getByRole('button', {name: '插入正文'}).click();
    await p.getByRole('button', {name: '整篇预览'}).click();
    const popup = p.waitForEvent('popup');
    await p.locator('[data-preview-output] a').filter({hasText: filename}).click();
    const viewer = await popup;
    let center = null, status = null;
    if (item.expected === 'inspect') {
      await viewer.waitForFunction(() => document.querySelector('[data-pdf-page]')?.textContent.includes('1 / 1') || document.querySelector('[data-pdf-status]')?.textContent.includes('无法预览'), null, {timeout: 30000});
      status = await viewer.getByRole('status').innerText();
      center = await viewer.locator('[data-pdf-canvas]').evaluate(c => c.width ? [...c.getContext('2d').getImageData(Math.floor(c.width / 2), Math.floor(c.height / 2), 1, 1).data] : null);
      if (status || !center || center[2] < 80 || center[0] > 40 || center[1] > 40) throw new Error('large image was omitted or corrupted');
    } else if (item.expected === 'error') {
      await viewer.getByRole('status').getByText(/无法预览/).waitFor({timeout: 30000});
      if (await viewer.locator('[data-pdf-canvas]').evaluate(c => c.width !== 0 || c.height !== 0)) throw new Error('partial content not cleared');
    } else {
      await viewer.locator('[data-pdf-page]').getByText('第 1 / 1 页').waitFor({timeout: 30000});
      await viewer.waitForTimeout(1000);
      if (dialogs.length) throw new Error('PDF triggered a script dialog');
    }
    const download = await viewer.getByRole('link', {name: '下载原文件'}).getAttribute('href');
    await viewer.screenshot({path: `docs/worklog/l184/pdf-text-security-${browser.browserType().name()}-${item.name}.png`});
    results.push({case: item.name, outcome: item.expected, status, center, download: Boolean(download), dialogs: dialogs.length});
    await viewer.close();
    await p.getByRole('button', {name: '返回编辑'}).click();
    await row.getByRole('button', {name: '移除'}).click();
    await row.waitFor({state: 'detached'});
  }
  await context.close();
  return results;
}

