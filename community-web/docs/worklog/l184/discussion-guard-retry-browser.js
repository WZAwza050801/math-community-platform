async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18938', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    await context.addInitScript(() => Object.defineProperty(document, 'hidden', {get: () => false}));
    const p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102');
    await p.locator('form[action="/login"] [name=email]').fill('lin.an@campus.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102');
    await p.locator('#post-3 input[name=note]').fill('核对失败时保留');
    const handler = async route => {
      if (route.request().headers()['x-discussion-view-check'] === '1') await route.abort('failed');
      else await route.continue();
    };
    await p.route('**/discussions/102', handler);
    await p.evaluate(() => {window.dispatchEvent(new Event('blur')); window.dispatchEvent(new Event('focus'));});
    await p.getByText('暂时无法核对讨论', {exact: false}).waitFor();
    if (await p.locator('#post-3').isVisible() || await p.locator('header .account').isVisible()) throw new Error('failure did not hide old content or identity');
    await p.unroute('**/discussions/102', handler);
    await p.getByRole('button', {name: '重试核对'}).click();
    await p.locator('#post-3').waitFor({state: 'visible'});
    if (!(await p.locator('#post-3').innerText()).includes('GUARD-BROWSER-SECRET')) throw new Error('retry did not restore authorized projection');
    if (await p.locator('#post-3 input[name=note]').inputValue() !== '核对失败时保留') throw new Error('retry lost form');
    results.push({width, failedClosed: true, retry: true, formPreserved: true});
    await context.close();
  }
  const noJs = await browser.newContext({javaScriptEnabled: false, viewport: {width: 390, height: 844}});
  const plain = await noJs.newPage();
  await plain.goto(base + '/login?next=%2Fdiscussions%2F102');
  await plain.locator('form[action="/login"] [name=email]').fill('lin.an@campus.example');
  await plain.locator('form[action="/login"] [name=password]').fill('fixture-password');
  await plain.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
  await plain.waitForURL('**/discussions/102');
  if (!(await plain.locator('#post-3').innerText()).includes('GUARD-BROWSER-SECRET')) throw new Error('no-JS authorized read failed');
  if (await plain.locator('[data-discussion-guard-status]').isVisible()) throw new Error('no-JS status unexpectedly visible');
  await noJs.close();
  results.push({noJavaScript: 'authorized read works; lifecycle recheck unavailable'});
  return results;
}
