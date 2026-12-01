async page => {
  const base = 'http://127.0.0.1:18998', results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}, javaScriptEnabled: false});
    const first = await context.newPage(), second = await context.newPage();
    async function login(p, email) {
      await p.goto(base + '/login?next=/account/profile');
      await p.locator('[name=email]').fill(email);
      await p.locator('[name=password]').fill('fixture-password');
      await p.locator('form[action="/login"] button[type="submit"]').click();
    }
    await login(first, 'lin.an@campus.example');
    await first.locator('[name=nickname]').fill(' ');
    await first.locator('[name=bio]').fill(`保留的资料草稿 ${width}`);
    await first.getByRole('button', {name: '保存'}).click();
    await first.getByRole('alert').waitFor();
    if (await first.locator('[name=bio]').inputValue() !== `保留的资料草稿 ${width}`) throw new Error('validation lost input');
    await first.locator('[name=nickname]').fill(`隔离资料 ${width}`);
    await second.goto(base + '/account');
    await second.getByRole('button', {name: '退出这一台设备'}).click();
    await login(second, 'qiao.bei@outside.example');
    await first.getByRole('button', {name: '保存'}).click();
    await first.getByRole('alert').getByText('会话已变化，请核对当前账号后再次提交。').waitFor();
    if (await first.locator('[name=bio]').inputValue() !== `保留的资料草稿 ${width}`) throw new Error('session change lost input');
    if (await first.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) throw new Error('horizontal overflow');
    await first.screenshot({path: `docs/worklog/l184/profile-settings-${width}.png`, fullPage: true});
    await first.getByRole('button', {name: '保存'}).click();
    if (!first.url().endsWith('/users/qiao-bei')) throw new Error('did not save current profile');
    await first.getByRole('heading', {name: `隔离资料 ${width}`}).waitFor();
    const other = await first.request.get(base + '/api/v1/users/lin-an');
    if ((await other.json()).nickname === `隔离资料 ${width}`) throw new Error('other user changed');
    results.push({width, javascript: false, validation: 'preserved', switchAccount: 'blocked and preserved', explicitRetry: 'saved'});
    await context.close();
  }
  return results;
}
