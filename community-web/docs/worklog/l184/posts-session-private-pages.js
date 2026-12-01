async page => {
  const base = 'http://127.0.0.1:18929', browser = page.context().browser(), results = [];
  const assert = (v, m) => { if (!v) throw new Error(m); };
  async function login(p, email, next) {
    await p.goto(base + '/login?next=' + encodeURIComponent(next));
    await p.locator('[name=email]').fill(email);
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + next), p.locator('form[action="/login"] button').click()]);
  }
  for (const width of [1100, 390]) for (const path of ['/account/bookmarks', '/account/following', '/account/notifications', '/account/corrections', '/account/blocks']) {
    const c = await browser.newContext({viewport: {width, height: 844}});
    const a = await c.newPage(), b = await c.newPage();
    await login(a, 'qiao.bei@outside.example', path);
    const content = a.locator('[data-private-owner]');
    await content.waitFor();
    assert(await a.locator('[data-private-draft-recover]').count() === 0, `draft control appeared on ${path}`);
    await login(b, 'lin.an@campus.example', '/account');
    await a.bringToFront();
    await a.locator('[data-private-session-message]').filter({hasText: '当前账号已变化'}).waitFor();
    assert(await content.isHidden(), `prior account visible on ${path}`);
    assert(await a.locator('header .account').isHidden(), 'old header identity visible');
    results.push({width, path, hidden: true});
    await c.close();
  }
  return results;
}

