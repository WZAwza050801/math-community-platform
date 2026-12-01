async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) {
    const browser = page.context().browser();
    const ca = await browser.newContext({ viewport: { width, height: 844 } });
    const cb = await browser.newContext({ viewport: { width, height: 844 } });
    const a = await ca.newPage(), b = await cb.newPage();
    await a.goto('http://127.0.0.1:18993/');
    if (width < 600) {
      await a.locator('[data-sections-menu] summary').focus();
      await a.keyboard.press('Enter');
      await a.locator('.sections-mobile').getByRole('link', { name: '关注', exact: true }).click();
    } else await a.locator('.sections').getByRole('link', { name: '关注', exact: true }).click();
    assert(a.url().includes('/login?'), 'guest login');
    const login = async (p, email) => {
      if (!p.url().includes('/login')) await p.goto('http://127.0.0.1:18993/login');
      await p.locator('form[action="/login"] [name=email]').fill(email);
      await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
      await p.locator('form[action="/login"] button').click();
    };
    await login(a, 'lin.an@campus.example');
    assert(a.url().endsWith('/account/following'), 'login returns');
    await a.goto('http://127.0.0.1:18993/communities/number-theory');
    await a.getByRole('button', { name: '关注专题', exact: true }).click();
    await a.goto('http://127.0.0.1:18993/users/qiao-bei');
    await a.getByRole('button', { name: '关注用户', exact: true }).click();
    await a.goto('http://127.0.0.1:18993/discussions/800?window=1');
    await a.getByRole('button', { name: '收藏讨论' }).click();
    await a.goto('http://127.0.0.1:18993/account/following?scope=community');
    assert((await a.locator('main').textContent()).includes('关注用户验收主题'), 'community feed');
    await a.getByRole('link', { name: '关注用户', exact: true }).click();
    assert((await a.locator('main').textContent()).includes('关注用户验收主题'), 'author feed');
    await a.getByRole('link', { name: '我的收藏', exact: true }).click();
    assert((await a.locator('main').textContent()).includes('关注用户验收主题'), 'saved feed');
    assert(await a.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'no overflow');
    await a.screenshot({ path: `docs/worklog/l184/social-journey-${width}.png` });
    await login(b, 'qiao.bei@outside.example');
    await b.goto('http://127.0.0.1:18993/account/following?scope=saved');
    assert(!(await b.locator('main').textContent()).includes('关注用户验收主题'), 'other account private');
    await a.goto('http://127.0.0.1:18993/discussions/800?window=1');
    await a.getByRole('button', { name: '取消收藏' }).click();
    await a.goto('http://127.0.0.1:18993/users/qiao-bei');
    await a.getByRole('button', { name: '取消关注用户' }).click();
    await a.goto('http://127.0.0.1:18993/communities/number-theory');
    await a.getByRole('button', { name: '取消关注专题' }).click();
    await a.goto('http://127.0.0.1:18993/account/following?scope=saved');
    assert((await a.locator('main').textContent()).includes('暂无可见动态'), 'cancel reflected');
    results.push({ width, guestLogin: true, community: true, author: true, saved: true, cancel: true, isolation: true });
    await ca.close(); await cb.close();
  }
  return results;
}
