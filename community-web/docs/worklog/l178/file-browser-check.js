async page => {
  const assert = (value, message) => { if (!value) throw new Error(message); };
  await page.goto('http://127.0.0.1:18978/login');
  await page.getByLabel('邮箱').fill('lin.an@campus.example');
  await page.getByLabel('密码').fill('fixture-password');
  await page.getByRole('button', { name: '登录' }).click();
  await page.goto('http://127.0.0.1:18978/discussions/102/reply');
  await page.setViewportSize({ width: 1100, height: 800 });
  const source = page.locator('textarea[name="sourceMarkdown"]');
  const input = page.locator('[data-file-input]');
  await source.fill('中文附件和推导：\\(x+1\\) ');
  let aborted = false;
  await page.route('**/api/v1/me/file-drafts/**', route => {
    if (!aborted && route.request().method() === 'POST') { aborted = true; return route.abort(); }
    return route.continue();
  });
  await input.setInputFiles([
    { name: '图.png', mimeType: 'image/png', buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAgAAAAICAIAAABLbSncAAAAFElEQVR4nGNkYPjPgA0wYRUdtBIAy0MBD1YkjLoAAAAASUVORK5CYII=', 'base64') },
    { name: '证明.tex', mimeType: 'text/plain', buffer: Buffer.from('证明：x^2', 'utf8') }
  ]);
  await page.getByRole('button', { name: '重试', exact: true }).waitFor();
  await page.getByRole('button', { name: '发表回复' }).click();
  assert(page.url().endsWith('/reply'), 'failed upload did not block submission');
  const savedBeforeRetry = await page.evaluate(() => Object.entries(localStorage)
    .filter(([key]) => key.startsWith('community-editor-v1:')).map(([, value]) => JSON.parse(value)));
  assert(savedBeforeRetry.some(item => item.submitted === false), 'failed upload incorrectly marked draft submitted');
  await page.getByRole('button', { name: '重试', exact: true }).click();
  await page.waitForFunction(() => JSON.parse(document.querySelector('[data-file-ids]').value).length === 2);
  await input.setInputFiles('site_app/demo_attachments/synthetic-note.pdf');
  await page.waitForFunction(() => JSON.parse(document.querySelector('[data-file-ids]').value).length === 3);
  await page.locator('[data-file-list] li').filter({ hasText: '图.png' }).getByRole('button', { name: '插入正文' }).click();
  await page.locator('[data-file-list] li').filter({ hasText: '证明.tex' }).getByRole('button', { name: '插入正文' }).click();
  const written = await source.inputValue();
  assert(written.includes('![图.png](') && written.includes('[证明.tex]('), 'file insertion');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  assert(await source.inputValue() === written, 'refresh lost source');
  assert(await page.locator('[data-file-list] li').count() === 3, 'refresh lost files');
  await page.locator('[data-preview-toggle]').click();
  await page.waitForFunction(() => {
    const image = document.querySelector('[data-preview-output] img');
    return image && image.naturalWidth === 8 && image.getAttribute('src').includes('/me/file-drafts/');
  });
  await page.screenshot({ path: 'docs/worklog/l178/files-preview-mobile.png', fullPage: true });
  await page.locator('[data-preview-toggle]').click();
  await page.getByRole('button', { name: '发表回复' }).click();
  await page.waitForURL('**/discussions/102#post-*');
  const post = page.locator('.floor').filter({ hasText: '中文附件和推导' }).last();
  assert(await post.locator('img.editor-image').count() === 1, 'published image missing');
  await post.locator('img.editor-image').waitFor();
  assert(await post.locator('img.editor-image').evaluate(img => img.naturalWidth) === 8, 'published image failed');
  const pdfPath = await post.locator('a').filter({ hasText: 'synthetic-note.pdf' }).getAttribute('href');
  const pdf = await page.request.get(new URL(pdfPath, page.url()).href);
  assert(pdf.ok() && pdf.headers()['content-type'].includes('application/pdf') &&
    pdf.headers()['content-disposition'].startsWith('inline'), 'PDF inline response');
  return { abortedOnce: aborted, restoredFiles: 3, inlineImage: true, pdfInlineResponse: true };
}
