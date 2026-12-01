async page => {
  const results = [];
  for (const width of [1100, 390]) {
    const browser = page.context().browser();
    const staff = await browser.newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const p = await staff.newPage();
    await p.goto('http://127.0.0.1:18996/login?next=%2Fstaff%2Ftopics');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('s1@campus.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', { name: '登录' }).click();
    await p.getByRole('link', { name: '管理全站公告' }).click();
    const title = `隔离公告${width}-${Date.now()}`;
    const form = p.locator('form[action="/staff/notices"]');
    await form.locator('[name=title]').fill(title);
    await form.locator('[name=body]').fill('这里是隔离验收公告。');
    await form.getByRole('button', { name: '保存草稿' }).click();
    const item = p.getByRole('heading', { name: title, level: 3 }).locator('..');
    if (!(await item.textContent()).includes('草稿')) throw new Error('draft missing');
    await item.getByText('预览已保存内容').click();
    if (!await item.locator('details p').isVisible()) throw new Error('draft preview missing');
    const guest = await browser.newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const g = await guest.newPage();
    await g.goto('http://127.0.0.1:18996/');
    if (await g.getByText(title).count()) throw new Error('draft leaked');
    await item.getByRole('button', { name: '发布公告' }).click();
    await g.reload();
    if (!await g.getByText(title).count()) throw new Error('published notice missing');
    if (!await g.evaluate(() => document.documentElement.scrollWidth <= innerWidth)) throw new Error('overflow');
    await g.screenshot({ path: `docs/worklog/l184/site-notices-${width}.png`, fullPage: true });
    const published = p.getByRole('heading', { name: title, level: 3 }).locator('..');
    await published.getByRole('button', { name: '撤下公告' }).click();
    await g.reload();
    if (await g.getByText(title).count()) throw new Error('withdrawn notice visible');
    results.push({ width, javascript: false, draftPrivate: true, publishedVisible: true, withdrawnHidden: true });
    await guest.close(); await staff.close();
  }
  return results;
}
