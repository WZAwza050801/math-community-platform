async page => {
  const base = 'http://127.0.0.1:18998', results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}, javaScriptEnabled: false});
    const p = await context.newPage();
    await p.goto(base + '/users/qiao-bei');
    await p.getByRole('link', {name: '登录后关注用户'}).waitFor();
    if (await p.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) throw new Error('horizontal overflow');
    if ((await p.locator('body').innerText()).includes('隔离样本受限正文')) throw new Error('restricted source appeared');
    await p.screenshot({path: `docs/worklog/l184/public-profile-${width}.png`, fullPage: true});
    const seen = new Set();
    let pages = 0;
    for (;;) {
      const links = await p.locator('.public-profile__item a').evaluateAll(nodes => nodes.map(node => node.getAttribute('href')));
      if (links.length > 20) throw new Error('page limit exceeded');
      for (const href of links) {
        if (seen.has(href) || href.includes('postNumber=2110') || href.includes('postNumber=2111')) throw new Error('duplicate or private floor');
        seen.add(href);
      }
      pages++;
      const next = p.getByRole('link', {name: '下一页'});
      if (!await next.count()) break;
      await next.click();
    }
    if (pages < 3 || !seen.has('/discussions/102?postNumber=2144#post-2144')) throw new Error('missing paginated floor');
    await p.getByRole('link', {name: '返回第一页'}).click();
    await p.locator('.public-profile__item a[href="/discussions/102?postNumber=2144#post-2144"]').click();
    await p.locator('#post-2144').waitFor();
    results.push({width, javascript: false, pages, distinctFloors: seen.size, floor: 2144});
    await context.close();

    const signed = await page.context().browser().newContext({viewport: {width, height: 844}});
    const member = await signed.newPage();
    async function login(email) {
      await member.goto(base + '/login?next=/users/qiao-bei');
      await member.locator('[name=email]').fill(email);
      await member.locator('[name=password]').fill('fixture-password');
      await member.locator('form[action="/login"] button[type="submit"]').click();
    }
    await login('qiao.bei@outside.example');
    await member.getByRole('link', {name: '编辑我的资料'}).waitFor();
    if (await member.getByRole('button', {name: '关注用户', exact: true}).count()) throw new Error('own follow action');
    await member.goto(base + '/account');
    await member.getByRole('button', {name: '退出这一台设备'}).click();
    await login('s1@campus.example');
    await member.getByRole('button', {name: '关注用户', exact: true}).click();
    await member.getByRole('button', {name: '取消关注用户'}).click();
    await member.getByRole('button', {name: '关注用户', exact: true}).waitFor();
    results.push({width, javascript: true, ownProfile: 'ok', staffFollowAndUnfollow: 'ok'});
    await signed.close();
  }
  return results;
}
