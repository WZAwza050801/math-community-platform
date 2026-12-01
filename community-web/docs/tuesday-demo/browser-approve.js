async page => {
  const base = 'https://127.0.0.1:18965', uid = 'op-2026-001622';
  await page.goto(base + '/staff/topics');
  const item = page.locator('section').filter({hasText: '演示 · K3 曲面的一个子问题（复验）'});
  await item.waitFor();
  const action = await item.locator('form').getAttribute('action');
  const topic = Number(action.match(/\/staff\/topics\/(\d+)\/decision/)[1]);
  await item.locator('textarea[name=reason]').fill('私有演示：站务审核流程');
  await item.getByRole('button', {name: '通过', exact: true}).click();
  await page.locator('section').filter({hasText: '演示 · K3 曲面的一个子问题（复验）'}).waitFor({state: 'detached'});
  await page.goto(`${base}/discussions/${topic}`);
  await page.getByText('演示子问题：请核对这里使用的条件。', {exact: false}).waitFor();
  const math = await page.locator('#post-1 .katex').count();
  await page.screenshot({path: 'docs/tuesday-demo/discussion-approved-desktop.png'});
  await page.goto(`${base}/problems/${uid}`);
  const linkBack = await page.locator(`a[href^="/discussions/${topic}"]`).count();
  if (!math || !linkBack) throw new Error('发表后公式或问题回链缺失');
  return {topic, approved: true, mathRendered: math, problemLinks: linkBack};
}
