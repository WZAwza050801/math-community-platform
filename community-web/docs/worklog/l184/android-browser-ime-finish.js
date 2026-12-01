async page => {
  const input = page.locator('textarea[name=sourceMarkdown]');
  const value = await input.inputValue(), events = await page.evaluate(() => window.__imeEvents);
  if (!value.startsWith('中文数学') || !events.some(item => item.type === 'input' && item.data === '数学')) throw new Error('Gboard candidate was not committed');
  if (!value.includes(':emoji[compass-cat-wave]:')) {
    await input.evaluate(el => el.blur());
    await page.locator('[data-emoji-menu] summary').click();
    await page.locator('[data-emoji-grid] button').first().click();
  }
  const draft = await input.inputValue();
  if (!draft.includes(':emoji[compass-cat-wave]:')) throw new Error('emoji missing');
  await page.getByRole('status').filter({hasText: '草稿已保存'}).waitFor();
  await page.reload();
  await page.waitForFunction(expected => document.querySelector('textarea[name=sourceMarkdown]').value === expected, draft);
  await page.getByRole('button', {name: '整篇预览'}).click();
  await page.locator('[data-preview-output] img.community-emoji').waitFor();
  if (!(await page.locator('[data-preview-output]').innerText()).includes('中文数学')) throw new Error('IME text missing from preview');
  await page.getByRole('button', {name: '返回编辑'}).click();
  await input.evaluate(el => el.blur());
  await page.getByRole('button', {name: '发表回复'}).click();
  await page.waitForURL(/\/discussions\/102\?postNumber=\d+/);
  const number = new URL(page.url()).searchParams.get('postNumber'), floor = page.locator('#post-' + number);
  if (!(await floor.innerText()).includes('中文数学')) throw new Error('IME text missing from published reply');
  await floor.locator('img.community-emoji').waitFor();
  await page.screenshot({path: 'docs/worklog/l184/android-browser-ime-published.png'});
  return {gboardCommitted: value, events, draftRestored: true, emoji: true, published: number};
}
