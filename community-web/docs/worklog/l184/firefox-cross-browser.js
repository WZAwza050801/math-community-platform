async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) for (const js of [true, false]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: js, viewport: { width, height: 844 } });
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18996/discussions/102#post-700');
    assert(await p.locator('section.floor').count() === 998 && await p.locator('#post-700').count() === 1, 'old floor');
    await p.locator('#post-700').getByRole('link', { name: '这一楼的链接' }).click();
    assert(p.url().endsWith('?postNumber=700#post-700') && await p.locator('section.floor').count() === 20, 'new floor');
    await p.goto('http://127.0.0.1:18993/login?next=%2Faccount%2Ffollowing');
    await p.locator('form[action="/login"] [name=email]').fill('lin.an@campus.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] button').click();
    assert(p.url().endsWith('/account/following'), 'login return');
    await p.goto('http://127.0.0.1:18993/communities/number-theory');
    await p.getByRole('button', { name: '关注专题', exact: true }).click();
    await p.goto('http://127.0.0.1:18993/discussions/800?window=1');
    await p.getByRole('button', { name: '收藏讨论', exact: true }).click();
    await p.goto('http://127.0.0.1:18993/account/following?scope=saved');
    assert((await p.locator('main').textContent()).includes('关注用户验收主题'), 'saved feed');
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'no horizontal overflow');
    await p.screenshot({ path: `docs/worklog/l184/firefox-${width}-${js ? 'js' : 'nojs'}.png` });
    await p.goto('http://127.0.0.1:18993/discussions/800?window=1');
    await p.getByRole('button', { name: '取消收藏', exact: true }).click();
    await p.goto('http://127.0.0.1:18993/communities/number-theory');
    await p.getByRole('button', { name: '取消关注专题', exact: true }).click();
    results.push({ browser: 'Firefox', width, javascript: js, legacyFloor: true, window: true, follow: true, save: true });
    await context.close();
  }
  return results;
}
