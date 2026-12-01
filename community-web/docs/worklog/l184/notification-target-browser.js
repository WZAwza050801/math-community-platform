async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18928', results = [];
  const assert = (value, message) => { if (!value) throw new Error(message); };
  async function login(p, email, next) {
    await p.goto(base + '/login?next=' + encodeURIComponent(next));
    await p.locator('[name=email]').fill(email);
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + next), p.locator('form[action="/login"] button').click()]);
  }
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    const p = await context.newPage();
    await login(p, 'lin.an@campus.example', '/account/notifications');
    await p.locator('[data-private-owner]').waitFor({state: 'visible'});
    const correction = p.locator('section').filter({hasText: '楼层更正审核有了结果。'}).filter({
      has: p.locator('form[action^="/account/notifications/ntf-"]'),
    }).first();
    await correction.waitFor();
    const link = correction.getByRole('link', {name: '查看我的楼层更正'});
    assert(await link.getAttribute('href') === '/account/corrections', 'correction link');
    const legacy = p.locator('section').filter({has: p.locator('form[action="/account/notifications/legacy-correction/read"]')});
    assert(await legacy.getByRole('link', {name: '查看我的楼层更正'}).getAttribute('href') === '/account/corrections', 'legacy target');
    const topic = p.locator('section').filter({has: p.locator('form[action="/account/notifications/topic-review/read"]')});
    assert(await topic.getByRole('link', {name: '查看我的投稿'}).getAttribute('href') === '/account/posts', 'topic target');
    await p.screenshot({path: `docs/worklog/l184/notification-target-${browser.browserType().name()}-${width}.png`});
    await link.focus();
    await Promise.all([p.waitForURL(base + '/account/corrections'), p.keyboard.press('Enter')]);
    await p.getByText('合成审核说明', {exact: false}).first().waitFor();
    await p.goBack();
    await p.locator('[data-private-owner]').waitFor({state: 'visible'});
    const unread = p.locator('section').filter({hasText: '楼层更正审核有了结果。'}).filter({
      has: p.locator('form[action^="/account/notifications/ntf-"]'),
    }).first();
    const read = unread.getByRole('button', {name: '标为已读并打开'});
    await read.focus();
    await Promise.all([p.waitForURL(base + '/account/corrections'), p.keyboard.press('Enter')]);
    await p.getByText('合成审核说明', {exact: false}).first().waitFor();
    await context.close();
    results.push({width, direct: 'corrections', markedRead: 'corrections', legacy: 'corrections', topic: 'posts'});
  }
  const context = await browser.newContext({viewport: {width: 390, height: 844}, javaScriptEnabled: false});
  const p = await context.newPage();
  await login(p, 'lin.an@campus.example', '/account/notifications');
  const legacy = p.locator('section').filter({has: p.locator('form[action="/account/notifications/legacy-correction/read"]')});
  await Promise.all([p.waitForURL(base + '/account/corrections'), legacy.getByRole('link', {name: '查看我的楼层更正'}).click()]);
  assert(await p.getByText('合成审核说明', {exact: false}).first().isVisible(), 'no-JS destination');
  await context.close();
  results.push({javascriptDisabled: 'legacy link works'});
  return results;
}
