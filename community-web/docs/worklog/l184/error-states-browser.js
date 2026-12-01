async page => {
  const browser = page.context().browser(), results = [];
  const assert = (value, message) => { if (!value) throw new Error(message); };
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}, javaScriptEnabled: false,
      reducedMotion: 'reduce', extraHTTPHeaders: {'x-demo-forum': 'down'}});
    const p = await context.newPage();
    const failed = await p.goto('http://127.0.0.1:18983/discussions/102?postNumber=70');
    assert(failed.status() === 503 && await p.title() === '服务暂时不可用 · 数学社区', '503 title');
    assert(await p.getByRole('heading', {level: 1, name: '服务暂时不可用'}).count() === 1, '503 heading');
    assert(await p.locator('[autofocus]').count() === 0, 'error page steals focus');
    await p.screenshot({path: `docs/worklog/l184/error-${browser.browserType().name()}-${width}.png`});
    await context.setExtraHTTPHeaders({});
    await p.getByRole('link', {name: '重试', exact: true}).focus();
    await Promise.all([p.waitForNavigation(), p.keyboard.press('Enter')]);
    assert(await p.locator('#post-70').count() === 1, 'retry did not retain target');
    const missing = await p.goto('http://127.0.0.1:18983/discussions/99999?window=1');
    assert(missing.status() === 404 && await p.getByRole('heading', {name: '这项内容现在不可用'}).count() === 1, '404');
    assert(await p.getByRole('link', {name: '重试', exact: true}).count() === 0, '404 retry');
    const invalid = await p.goto('http://127.0.0.1:18983/discussions/not-a-number');
    assert(invalid.status() === 422 && (await p.locator('main').innerText()).includes('链接参数无效'), 'invalid URL');
    await p.setContent('<form method="post" action="http://127.0.0.1:18983/discussions/102/posts/1/like"><button>submit</button></form>');
    await p.getByRole('button', {name: 'submit'}).click();
    assert(await p.getByRole('heading', {name: '需要登录'}).count() === 1, '401');
    assert(await p.getByRole('link', {name: '前往登录'}).count() === 1, 'login exit');
    assert(await p.getByRole('link', {name: '重试', exact: true}).count() === 0, 'POST retry');
    for (const path of ['/discussions?sort=new', '/communities/number-theory']) {
      await context.setExtraHTTPHeaders({'x-demo-forum': 'down'});
      await p.goto('http://127.0.0.1:18983' + path);
      assert((await p.locator('main .state.error').innerText()).includes('暂时不能核对'), 'list failure');
      await context.setExtraHTTPHeaders({});
      await Promise.all([p.waitForNavigation(), p.getByRole('link', {name: '重试', exact: true}).click()]);
      assert(await p.locator('main .state.error').count() === 0, 'list retry');
    }
    results.push({width, status: [503, 200, 404, 401], keyboard: true, javascript: false, reducedMotion: true});
    await context.close();
  }
  return results;
}
