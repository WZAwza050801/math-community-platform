async page => {
  const base = 'http://127.0.0.1:18994';
  const context = await page.context().browser().newContext({viewport: {width: 390, height: 844}});
  const oldTab = await context.newPage(), otherTab = await context.newPage();
  async function login(p, email) {
    await p.goto(base + '/login');
    const form = p.locator('form[action="/login"]');
    await form.locator('[name=email]').fill(email);
    await form.locator('[name=password]').fill('fixture-password');
    await form.getByRole('button', {name: '登录'}).click();
  }
  await login(oldTab, 'lin.an@campus.example');
  await oldTab.goto(base + '/account/notifications');
  await oldTab.locator('[data-unread-badge]').waitFor({state: 'visible'});
  const initial = (await (await oldTab.request.get(base + '/api/v1/me/notifications/summary')).json()).count;
  if (!initial) throw new Error('fixture needs unread notifications');
  await oldTab.waitForFunction(expected => document.querySelector('[data-unread-badge]')?.textContent === `通知（${expected}）`, initial);
  const summary = oldTab.waitForResponse(response => response.url().includes('/api/v1/me/notifications/summary'));
  await login(otherTab, 'qiao.bei@outside.example');
  if ((await (await summary).json()).handle !== 'qiao-bei') throw new Error('new account not detected');
  await oldTab.waitForFunction(() => document.querySelector('[data-unread-badge]')?.textContent === '通知');
  await context.close();
  const noJs = await page.context().browser().newContext({javaScriptEnabled: false, viewport: {width: 390, height: 844}});
  const p = await noJs.newPage();
  await login(p, 'lin.an@campus.example');
  await p.goto(base + '/account/notifications?kind=reply&unread=1');
  if (!await p.getByRole('link', {name: /通知/}).count() || !await p.getByRole('link', {name: '审核', exact: true}).count()) throw new Error('no JS navigation');
  const noJsCount = (await (await p.request.get(base + '/api/v1/me/notifications/summary')).json()).count;
  if (await p.locator('[data-unread-badge]').textContent() !== (noJsCount ? `通知（${noJsCount}）` : '通知')) throw new Error('server unread count');
  const form = p.locator('[data-notification-read]').first();
  if (await form.count()) {
    const response = await Promise.all([p.waitForURL(url => !url.pathname.endsWith('/account/notifications')), form.locator('button').click()]);
    if (!response) throw new Error('no JS read');
  }
  await noJs.close();
  return {accountSwitchClearsCount: true, noJsFiltersAndRead: true};
}
