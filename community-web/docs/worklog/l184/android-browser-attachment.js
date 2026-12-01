async page => {
  const input = page.locator('textarea[name=sourceMarkdown]');
  const row = page.locator('[data-file-list] li').filter({hasText: 'l184-browser-sample.pdf'});
  await row.getByRole('button', {name: '插入正文'}).waitFor();
  await input.evaluate(el => {el.focus(); el.setSelectionRange(el.value.length, el.value.length); el.blur();});
  await row.getByRole('button', {name: '插入正文'}).click();
  if (!(await input.inputValue()).includes('[l184-browser-sample.pdf](/api/v1/attachments/')) throw new Error('PDF not inserted');
  await input.evaluate(el => {el.focus(); el.setSelectionRange(el.value.length, el.value.length); el.blur();});
  await page.locator('[data-inline-quote-menu] summary').click();
  await page.locator('[data-inline-quote-url]').fill('/discussions/102?postNumber=2#post-2');
  await page.locator('[data-inline-quote-insert]').click();
  await page.waitForFunction(() => document.querySelector('textarea[name=sourceMarkdown]').value.includes(':floor[102:2:1]:'));
  const value = await input.inputValue();
  await page.getByRole('button', {name: '整篇预览'}).click();
  const preview = page.locator('[data-preview-output]');
  await preview.locator('.katex').first().waitFor();
  await preview.locator('img.community-emoji').waitFor();
  await preview.locator('a[href="/discussions/102?postNumber=2#post-2"]').waitFor();
  const pdf = preview.locator('a').filter({hasText: 'l184-browser-sample.pdf'});
  const path = await pdf.getAttribute('href');
  if (!path.startsWith('/api/v1/me/file-drafts/')) throw new Error('not a private draft PDF link');
  const response = await page.evaluate(async url => {
    const r = await fetch(url); return {status: r.status, type: r.headers.get('content-type'), disposition: r.headers.get('content-disposition'), bytes: (await r.arrayBuffer()).byteLength};
  }, path);
  if (response.status !== 200 || !response.type.includes('application/pdf') || !response.disposition.startsWith('inline')) throw new Error('draft PDF response');
  await page.screenshot({path: 'docs/worklog/l184/android-browser-attachment-preview.png', fullPage: true});
  return {actualPicker: true, formula: true, emoji: true, originalFloor: true, draftPdf: response, source: value};
}
