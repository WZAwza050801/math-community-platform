async page => {
  const base = 'http://127.0.0.1:18998';
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}, javaScriptEnabled: false});
    const p = await context.newPage();
    await p.goto(base + '/account');
    if (!p.url().includes('/login?next=/account')) throw new Error('guest was not sent to login');
    const form = p.locator('form[action="/login"]');
    await form.locator('[name=email]').fill('qiao.bei@outside.example');
    await form.locator('[name=password]').fill('fixture-password');
    await form.getByRole('button', {name: '登录'}).click();
    await p.getByRole('navigation', {name: '个人中心'}).waitFor();
    if (await p.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) throw new Error('horizontal overflow');
    const links = await p.locator('.account-home a').evaluateAll(nodes => nodes.map(node => node.getAttribute('href')));
    for (const href of links) {
      const response = await p.goto(base + href);
      if (!response || response.status() !== 200) throw new Error(`${href} returned ${response && response.status()}`);
    }
    await p.goto(base + '/account');
    await p.screenshot({path: `docs/worklog/l184/account-navigation-${width}.png`, fullPage: true});
    await p.getByRole('link', {name: '选择专题发表主题'}).click();
    await p.locator('[data-community="number-theory"] a').click();
    await p.getByRole('link', {name: '在这个专题发表主题'}).click();
    await p.locator('textarea[name="sourceMarkdown"]').waitFor();
    await p.goto(base + '/account');
    await p.getByRole('button', {name: '退出这一台设备'}).click();
    const loggedOut = await p.request.get(base + '/account', {maxRedirects: 0});
    if (loggedOut.status() !== 303) throw new Error('logout did not revoke session');
    results.push({width, javascript: false, links: links.length, compose: 'ok', logout: 'ok'});
    await context.close();

    const editorContext = await page.context().browser().newContext({viewport: {width, height: 844}});
    const editor = await editorContext.newPage();
    await editor.goto(base + '/login?next=/account');
    await editor.locator('[name=email]').fill('r@campus.example');
    await editor.locator('[name=password]').fill('fixture-password');
    await editor.locator('form[action="/login"] button[type="submit"]').click();
    await editor.getByRole('heading', {name: '编辑工作'}).waitFor();
    const editorLink = editor.getByRole('link', {name: '档案编辑', exact: true}).last();
    await editorLink.focus();
    await Promise.all([editor.waitForURL('**/staff/problems'), editor.keyboard.press('Enter')]);
    results.push({width, javascript: true, editorLink: 'keyboard ok'});
    await editorContext.close();
  }
  return results;
}
