async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) {
    const browser = page.context().browser();
    const ca = await browser.newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const cb = await browser.newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const a = await ca.newPage(), b = await cb.newPage();
    const login = async (p, email) => {
      await p.goto('http://127.0.0.1:18993/login');
      const form = p.locator('form[action="/login"]');
      await form.locator('[name=email]').fill(email);
      await form.locator('[name=password]').fill('fixture-password');
      await form.getByRole('button', { name: '登录' }).click();
    };
    await a.goto('http://127.0.0.1:18993/communities/number-theory');
    assert(await a.getByRole('link', { name: '登录后关注专题' }).count() === 1, 'guest login');
    await login(a, 'lin.an@campus.example');
    await login(b, 'qiao.bei@outside.example');
    await a.goto('http://127.0.0.1:18993/communities/number-theory');
    await a.getByRole('button', { name: '关注专题', exact: true }).click();
    assert(await a.getByRole('button', { name: '取消关注专题' }).count() === 1, 'follow community');
    await a.screenshot({ path: `docs/worklog/l184/follows-${width}.png` });
    await b.goto('http://127.0.0.1:18993/communities/number-theory');
    assert(await b.getByRole('button', { name: '关注专题', exact: true }).count() === 1, 'account isolated');
    await b.getByRole('button', { name: '关注专题', exact: true }).click();
    await a.getByRole('button', { name: '取消关注专题' }).click();
    await b.reload();
    assert(await b.getByRole('button', { name: '取消关注专题' }).count() === 1, 'other account retained');
    await b.getByRole('button', { name: '取消关注专题' }).click();
    await a.goto('http://127.0.0.1:18993/users/qiao-bei');
    await a.getByRole('button', { name: '关注用户', exact: true }).click();
    assert(await a.getByRole('button', { name: '取消关注用户' }).count() === 1, 'follow user');
    await b.goto('http://127.0.0.1:18993/users/qiao-bei');
    assert(await b.getByRole('button', { name: '关注用户', exact: true }).count() === 0, 'no self follow');
    await a.getByRole('button', { name: '取消关注用户' }).click();
    assert(await a.getByRole('button', { name: '关注用户', exact: true }).count() === 1, 'unfollow');
    assert(await a.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'no horizontal overflow');
    results.push({ width, javascript: false, guest: true, community: true, user: true, twoAccounts: true });
    await ca.close(); await cb.close();
  }
  return results;
}
