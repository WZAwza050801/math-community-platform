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
      await p.locator('form[action="/login"] [name=email]').fill(email);
      await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
      await p.locator('form[action="/login"] button').click();
    };
    await login(a, 'lin.an@campus.example');
    await login(b, 'qiao.bei@outside.example');
    await a.goto('http://127.0.0.1:18993/discussions/102?postNumber=70');
    await a.getByRole('button', { name: '收藏讨论' }).click();
    assert(a.url().includes('postNumber=70') && await a.getByRole('button', { name: '取消收藏' }).count() === 1, 'save and return');
    await a.goto('http://127.0.0.1:18993/account');
    await a.getByRole('link', { name: '我的收藏' }).click();
    const create = a.locator('form[action="/account/bookmarks/groups"]').first();
    await create.locator('[name=name]').fill('数论笔记');
    await create.getByRole('button', { name: '创建分组' }).click();
    const section = a.locator('section').filter({ has: a.getByRole('heading', { name: '数论笔记' }) });
    await section.locator('[name=name]').fill('证明笔记');
    await section.getByRole('button', { name: '改名' }).click();
    const item = a.locator('form[action="/account/bookmarks/topics/102"]');
    await item.locator('select').selectOption({ label: '证明笔记' });
    await item.getByRole('button', { name: '移动' }).click();
    assert(await item.locator('select').locator('option:checked').textContent() === '证明笔记', 'move');
    assert(await a.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'no horizontal overflow');
    await a.screenshot({ path: `docs/worklog/l184/bookmarks-${width}.png` });
    await b.goto('http://127.0.0.1:18993/account/bookmarks');
    assert(!(await b.locator('main').textContent()).includes('证明笔记'), 'other account private');
    const renamed = a.locator('section').filter({ has: a.getByRole('heading', { name: '证明笔记' }) });
    await renamed.getByRole('button', { name: '删除分组' }).click();
    assert(await item.locator('select option:checked').textContent() === '默认', 'delete moves to default');
    await item.getByRole('button', { name: '取消收藏' }).click();
    assert(await a.getByText('暂无可见的收藏讨论').count() === 1, 'remove bookmark');
    results.push({ width, javascript: false, save: true, createRenameMoveDelete: true, private: true });
    await ca.close(); await cb.close();
  }
  return results;
}
