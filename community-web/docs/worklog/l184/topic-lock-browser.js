async page => {
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18996/login?next=%2Fdiscussions%2F102');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('s1@campus.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', { name: '登录' }).click();
    await p.getByRole('link', { name: '主题管理' }).click();
    await p.locator('textarea[name=reason]').fill('隔离浏览器锁帖验证');
    await p.getByRole('button', { name: '锁定主题' }).click();
    if (!await p.getByText('隔离浏览器锁帖验证').count()) throw new Error('history missing');
    if (!await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)) throw new Error('overflow');
    await p.screenshot({ path: `docs/worklog/l184/topic-lock-${width}.png`, fullPage: true });
    const guest = await context.browser().newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const g = await guest.newPage();
    await g.goto('http://127.0.0.1:18996/discussions/102');
    if (!await g.getByText('该主题已锁定，暂不能回复。').count()) throw new Error('public lock state missing');
    if ((await g.locator('body').textContent()).includes('隔离浏览器锁帖验证')) throw new Error('private reason exposed');
    if ((await g.goto('http://127.0.0.1:18996/staff/discussions/102')).status() !== 401) throw new Error('guest access');
    await p.getByRole('button', { name: '解锁主题' }).click();
    if (!await p.getByText('可回复', { exact: false }).count()) throw new Error('unlock failed');
    results.push({ width, javascript: false, locked: true, auditVisibleToStaff: true, reasonPrivate: true, unlocked: true });
    await guest.close(); await context.close();
  }
  return results;
}
