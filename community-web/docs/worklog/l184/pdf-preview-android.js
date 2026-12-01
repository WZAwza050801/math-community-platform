async page => {
  const errors = [];
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text().slice(0, 180)); });
  await page.reload();
  const source = page.locator('textarea[name=sourceMarkdown]');
  await page.waitForFunction(() => document.querySelector('textarea[name=sourceMarkdown]')?.value.includes('l184-browser-sample.pdf'));
  await page.getByRole('button', {name: '整篇预览'}).click();
  const link = page.locator('[data-preview-output] a').filter({hasText: 'l184-browser-sample.pdf'});
  await link.waitFor();
  const href = await link.getAttribute('href');
  if (!href.startsWith('/pdf-preview/draft/')) throw new Error('draft viewer link missing');
  const popupPromise = page.waitForEvent('popup', {timeout: 15000});
  await link.click({noWaitAfter: true});
  const viewer = await popupPromise;
  await viewer.waitForLoadState('domcontentloaded');
  await viewer.waitForFunction(() => {
    const value = document.querySelector('[data-pdf-status]')?.textContent || '';
    return value === '' || value.includes('无法预览') || value.includes('不可访问');
  }, null, {timeout: 30000});
  const observation = await viewer.evaluate(() => ({status: document.querySelector('[data-pdf-status]').textContent,
    page: document.querySelector('[data-pdf-page]').textContent,
    canvas: [document.querySelector('canvas').width, document.querySelector('canvas').height],
    viewport: [innerWidth, innerHeight]}));
  await viewer.screenshot({path: 'docs/worklog/l184/pdf-preview-android.png'});
  return {href, observation, errors, draftPreserved: (await source.inputValue()).includes('中文移动回帖')};
}
