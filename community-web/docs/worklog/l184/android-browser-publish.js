async page => {
  await page.getByRole('button', {name: '返回编辑'}).click();
  const input = page.locator('textarea[name=sourceMarkdown]');
  await input.evaluate(el => el.blur());
  const source = await input.inputValue();
  if (!source.includes('中文移动回帖') || !source.includes(':floor[102:2:1]:') || !source.includes(':emoji[compass-cat-wave]:')) throw new Error('draft missing');
  await page.getByRole('button', {name: '发表回复'}).click();
  await page.waitForURL(/\/discussions\/102\?postNumber=\d+/);
  const number = new URL(page.url()).searchParams.get('postNumber'), floor = page.locator('#post-' + number);
  await floor.locator('.katex').first().waitFor();
  await floor.locator('img.community-emoji').waitFor();
  await floor.locator('a[href="/discussions/102?postNumber=2#post-2"]').waitFor();
  const bodyPdf = floor.locator('[data-pdf-post-body] a[href^="/pdf-preview/public/"]');
  const pdfPath = await bodyPdf.getAttribute('href');
  if (!pdfPath) throw new Error('published PDF viewer missing');
  await page.screenshot({path: 'docs/worklog/l184/android-browser-published.png'});
  await bodyPdf.click();
  await page.locator('[data-pdf-page]').getByText('第 1 / 1 页').waitFor({timeout: 30000});
  await page.screenshot({path: 'docs/worklog/l184/pdf-preview-android-published.png'});
  return {published: number, source, originalFloor: true, formula: true, emoji: true, pdfPath, pdfPage: await page.locator('[data-pdf-page]').innerText()};
}
