async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18924', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    async function login(target, email, next) {
      await target.goto(base + '/login?next=' + encodeURIComponent(next));
      await target.locator('[name=email]').fill(email);
      await target.locator('[name=password]').fill('fixture-password');
      await Promise.all([target.waitForURL(base + next), target.locator('form[action="/login"] button').click()]);
    }
    await login(p, 'qiao.bei@outside.example', '/discussions/102/reply');
    const filename = 'community-l184-pdf-preview-multipage-v2.pdf';
    await p.locator('[data-file-input]').setInputFiles('C:/Users/31168/AppData/Local/Temp/' + filename);
    const row = p.locator('[data-file-list] li').filter({hasText: filename});
    await row.getByRole('button', {name: '插入正文'}).waitFor();
    const id = JSON.parse(await p.locator('[data-file-ids]').inputValue()).find(file => file.name === filename).id;
    const viewer = await context.newPage();
    await viewer.goto(base + '/pdf-preview/draft/' + id);
    await viewer.locator('[data-pdf-text-layer]').getByText('数学社区 PDF 示例 第 1 页', {exact: false}).waitFor({timeout: 30000});
    const switcher = await context.newPage();
    await login(switcher, 'wei.wei@campus.example', '/account');
    await viewer.bringToFront();
    await viewer.evaluate(() => window.dispatchEvent(new Event('focus')));
    await viewer.getByRole('status').getByText('附件已不可访问，请返回原讨论核对。').waitFor({timeout: 15000});
    if (await viewer.locator('[data-pdf-text-layer] span').count()) throw new Error('different account retained private text');
    if (await viewer.locator('[data-pdf-canvas]').evaluate(c => c.width !== 0)) throw new Error('different account retained canvas');
    await login(switcher, 'qiao.bei@outside.example', '/account');
    await viewer.bringToFront();
    await viewer.evaluate(() => window.dispatchEvent(new Event('focus')));
    await viewer.locator('[data-pdf-text-layer]').getByText('数学社区 PDF 示例 第 1 页', {exact: false}).waitFor({timeout: 15000});
    const discarded = await switcher.evaluate(async path => {
      const login = await fetch('/api/v1/auth/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({email: 'qiao.bei@outside.example', password: 'fixture-password'})});
      const token = (await login.json()).token;
      const response = await fetch(path, {method: 'DELETE', headers: {Authorization: `Bearer ${token}`}});
      return {ok: response.ok, status: response.status, body: await response.text()};
    }, `/api/v1/me/file-drafts/${id}`);
    if (!discarded.ok) throw new Error(`could not remove the isolated staged sample: ${JSON.stringify(discarded)}`);
    results.push({width, switchedAccount: 'text and canvas hidden', returnedAccount: 'text restored'});
    await context.close();
  }
  return results;
}
