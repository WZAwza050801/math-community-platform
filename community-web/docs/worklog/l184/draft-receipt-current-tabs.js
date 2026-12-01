async page => {
  const context = await page.context().browser().newContext({viewport: {width: 390, height: 844}});
  const p = await context.newPage();
  async function login(email, next) {
    await p.goto('http://127.0.0.1:18974/login?next=' + encodeURIComponent(next));
    const form = p.locator('form[action="/login"]');
    await form.locator('[name=email]').fill(email);
    await form.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL('**' + next), form.getByRole('button', {name: '登录'}).click()]);
    await p.waitForLoadState('load');
  }
  await login('qiao.bei@outside.example', '/discussions/102/reply');
  const input = p.locator('textarea[name=sourceMarkdown]');
  await input.fill('回执公开回复样例');
  await Promise.all([p.waitForNavigation(), p.getByRole('button', {name: '发表回复'}).click()]);
  await p.route('**/api/v1/me/submissions/**', route => route.abort());
  await p.goto('http://127.0.0.1:18974/discussions/102/reply');
  await p.getByRole('button', {name: '恢复待确认的草稿'}).waitFor({state: 'visible'});
  if (!(await p.locator('[data-draft-status]').textContent()).includes('待确认')) throw new Error('offline draft');
  await p.unroute('**/api/v1/me/submissions/**');
  await p.reload();
  await p.getByText('找到同一提交标识的记录（已公开）', {exact: false}).waitFor({state: 'visible'});
  await p.getByRole('button', {name: '恢复待确认的草稿'}).click();
  if (await input.inputValue() !== '回执公开回复样例') throw new Error('receipt lost draft');
  await p.goto('http://127.0.0.1:18974/discussions/105/reply');
  await input.fill('回执待审回复样例');
  await Promise.all([p.waitForNavigation(), p.getByRole('button', {name: '发表回复'}).click()]);
  await p.goto('http://127.0.0.1:18974/discussions/105/reply');
  await p.getByText('找到同一提交标识的记录（待审核）', {exact: false}).waitFor({state: 'visible'});
  await context.clearCookies();
  await login('lin.an@campus.example', '/discussions/105/reply');
  if (await input.inputValue() || await p.getByRole('button', {name: '恢复待确认的草稿'}).isVisible()) throw new Error('draft crossed accounts');
  await context.clearCookies();
  await login('qiao.bei@outside.example', '/discussions/105/reply');
  await p.getByText('找到同一提交标识的记录（待审核）', {exact: false}).waitFor({state: 'visible'});
  await p.getByRole('button', {name: '恢复待确认的草稿'}).click();
  if (await input.inputValue() !== '回执待审回复样例') throw new Error('account draft not retained');
  await context.close();
  return {offlinePreserved: true, publishedReceipt: true, pendingReceipt: true, accountIsolation: true};
}

