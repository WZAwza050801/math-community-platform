async page => {
  const results = [];
  for (const width of [1100, 390]) {
    const browser = page.context().browser();
    const staff = await browser.newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const p = await staff.newPage();
    await p.goto('http://127.0.0.1:18996/login?next=%2Fdiscussions%2F102');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('s1@campus.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', { name: '登录' }).click();
    await p.getByRole('link', { name: '主题管理' }).click();
    await p.locator('textarea[name=reason]').fill('置顶验收理由');
    await p.getByRole('button', { name: '专题置顶', exact: true }).click();
    if (!await p.getByText('已在专题置顶', { exact: false }).count()) throw new Error('pin missing');
    await p.getByRole('button', { name: '禁止进入热门' }).click();
    if (!await p.getByText('不进入热门', { exact: false }).count()) throw new Error('exclude missing');
    if (!await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)) throw new Error('overflow');
    await p.screenshot({ path: `docs/worklog/l184/topic-placement-${width}.png`, fullPage: true });
    const guest = await browser.newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const g = await guest.newPage();
    const board = await guest.request.get('http://127.0.0.1:18996/api/v1/communities/number-theory');
    const data = await board.json();
    if (data.pinned.filter(x => x.id === 102).length !== 1 || data.items.some(x => x.id === 102)) throw new Error('board duplicate');
    await g.goto('http://127.0.0.1:18996/communities/number-theory');
    if (!await g.getByRole('link', { name: '紧性假设是否还能省去' }).count()) throw new Error('board link missing');
    const home = await guest.request.get('http://127.0.0.1:18996/api/v1/home');
    if ((await home.json()).topTopics.some(x => x.id === 102)) throw new Error('excluded topic in hot');
    await g.goto('http://127.0.0.1:18996/');
    if (await g.locator('aside a[href="/discussions/102"]').count()) throw new Error('excluded topic in home HTML');
    await g.goto('http://127.0.0.1:18996/discussions/102');
    if ((await g.locator('body').textContent()).includes('置顶验收理由')) throw new Error('private reason exposed');
    await p.getByRole('button', { name: '允许进入热门' }).click();
    await p.getByRole('button', { name: '取消专题置顶' }).click();
    const restored = await guest.request.get('http://127.0.0.1:18996/api/v1/home');
    if (!(await restored.json()).topTopics.some(x => x.id === 102)) throw new Error('hot inclusion missing');
    await g.goto('http://127.0.0.1:18996/');
    if (!await g.locator('aside a[href="/discussions/102"]').count()) throw new Error('included topic missing from home HTML');
    results.push({ width, javascript: false, pin: true, uniqueBoardEntry: true, excludedFromHot: true, reasonPrivate: true, restored: true });
    await guest.close(); await staff.close();
  }
  return results;
}
