async page => {
  const base = 'https://127.0.0.1:18965', uid = 'op-2026-001622';
  await page.goto(`${base}/problems/${uid}`);
  await page.locator(`a[href="/internal/problems/${uid}/discuss"]`).click();
  const linked = await page.locator('input[name=problemUid]').inputValue();
  if (linked !== uid) throw new Error('讨论没有关联原问题');
  await page.locator('input[name=title]').fill('演示 · K3 曲面的一个子问题（复验）');
  await page.locator('select[name=topicKind]').selectOption('new_question');
  await page.locator('textarea[name=sourceMarkdown]').fill('演示子问题：请核对这里使用的条件。\\(x^2+1>0\\)');
  await page.getByRole('button', {name: '提交主题'}).click();
  await page.waitForURL('**/account/posts**');
  const entry = page.locator('li').filter({hasText: '演示 · K3 曲面的一个子问题（复验）'});
  await entry.getByText('待审', {exact: false}).waitFor();
  await page.screenshot({path: 'docs/tuesday-demo/discussion-pending-desktop.png'});
  return {problemUid: linked, pending: true, heading: await page.locator('h1').first().innerText()};
}
