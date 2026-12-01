async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) {
    const browser = page.context().browser();
    const ca = await browser.newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const cb = await browser.newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const a = await ca.newPage();
    await a.goto('http://127.0.0.1:18997/login?next=%2Faccount%2Fnotifications');
    const form = a.locator('form[action="/login"]');
    await form.locator('[name=email]').fill('lin.an@campus.example');
    await form.locator('[name=password]').fill('fixture-password');
    await form.getByRole('button', { name: '登录' }).click();
    assert(a.url().endsWith('/account/notifications'), 'recipient login');
    assert(!(await a.locator('main').textContent()).includes('有人引用了你的楼层并提出质疑。') ||
           await a.locator('form[action="/account/notifications/legacy-pending-fixture/read"]').count() === 0,
           'legacy pending notification hidden');
    const before = await a.locator('main article section').count();
    const login = await cb.request.post('http://127.0.0.1:18997/api/v1/auth/login', {
      data: { email: 'qiao.bei@outside.example', password: 'fixture-password' }
    });
    const actor = await login.json();
    const post = async (topic, quote, intent) => cb.request.post(`http://127.0.0.1:18997/api/v1/discussions/${topic}/replies`, {
      headers: { Authorization: 'Bearer ' + actor.token },
      data: { sourceMarkdown: '隔离通知验收样例', intentId: intent, quoteRef: { topicId: topic, postNumber: quote } }
    });
    const suffix = `${width}-${Date.now()}`;
    const pendingResponse = await post(102, 3, 'pending-browser-' + suffix);
    const pending = await pendingResponse.json();
    assert(pendingResponse.status() === 200 && pending.state === 'pending', 'pending created');
    await a.reload();
    assert(await a.locator('main article section').count() === before, 'pending not notified');
    assert(await ca.request.post('http://127.0.0.1:18997/api/v1/me/notifications/legacy-pending-fixture/read').then(r => r.status()) === 404, 'legacy pending inaccessible');
    const publicResponse = await post(800, 1, 'public-browser-' + suffix);
    const published = await publicResponse.json();
    assert(publicResponse.status() === 200 && published.state === 'published', 'published created');
    await a.reload();
    assert(await a.locator('main article section').count() === before + 1, 'public notification appears');
    const link = a.getByRole('link', { name: `打开第 ${published.postNumber} 楼`, exact: true });
    assert(await link.count() === 1, 'notification target');
    assert(await a.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'no horizontal overflow');
    const browserName = browser.browserType().name();
    await a.screenshot({ path: `docs/worklog/l184/publication-notifications-${browserName}-${width}.png` });
    await link.click();
    assert(a.url().includes(`/discussions/800?postNumber=${published.postNumber}#post-${published.postNumber}`), 'open public floor');
    results.push({ width, javascript: false, pendingHidden: true, legacyHidden: true, publicShown: true, link: true });
    await ca.close(); await cb.close();
  }
  return results;
}
