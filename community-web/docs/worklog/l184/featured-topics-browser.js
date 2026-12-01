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
    for (const id of [102, 103]) {
      await p.goto(`http://127.0.0.1:18996/staff/discussions/${id}`);
      const form = p.locator('form').filter({ has: p.getByRole('button', { name: '保存并启用精选' }) });
      await form.locator('[name=reason]').fill(`精选理由${id}`);
      await form.locator('[name=source]').fill(`编辑来源${id}`);
      await form.locator('[name=rank]').fill(String(id));
      await form.getByRole('button', { name: '保存并启用精选' }).click();
    }
    const guest = await browser.newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const g = await guest.newPage();
    await g.goto('http://127.0.0.1:18996/');
    if (!await g.getByText('精选理由102').count() || !await g.getByText('编辑来源102').count()) throw new Error('first feature missing');
    const next = g.getByRole('link', { name: '推荐 2' });
    await next.focus();
    await Promise.all([g.waitForURL('**/?featured=1#featured-reading'), g.keyboard.press('Enter')]);
    if (!await g.getByText('精选理由103').count() || !await g.getByText('编辑来源103').count()) throw new Error('keyboard selection failed');
    if (!await g.evaluate(() => document.documentElement.scrollWidth <= innerWidth)) throw new Error('overflow');
    await g.screenshot({ path: `docs/worklog/l184/featured-topics-${width}.png`, fullPage: true });
    await g.goto('http://127.0.0.1:18996/discussions/102?window=1');
    const ids = () => g.locator('[data-recommended-topic]').evaluateAll(xs => xs.map(x => x.dataset.recommendedTopic));
    const before = await ids();
    if (before.length !== 3 || new Set(before).size !== 3 || before.includes('102')) throw new Error('recommendation list invalid');
    await g.getByRole('link', { name: '换一换' }).click();
    const after = await ids();
    if (JSON.stringify(before) === JSON.stringify(after)) throw new Error('recommendations unchanged');
    results.push({ width, javascript: false, staffEdit: true, keyboardSwitch: true, uniqueRecommendations: true, refresh: true });
    await guest.close(); await staff.close();
  }
  return results;
}
