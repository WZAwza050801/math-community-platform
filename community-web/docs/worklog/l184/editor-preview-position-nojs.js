async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18935';
  const context = await browser.newContext({viewport: {width: 390, height: 844}, javaScriptEnabled: false});
  const p = await context.newPage();
  await p.goto(base + '/login?next=%2Faccount');
  await p.locator('form[action="/login"] [name=email]').fill('lin.an@campus.example');
  await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
  await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
  await p.waitForURL('**/account');
  for (const route of ['/communities/number-theory/compose', '/discussions/102/reply?postNumber=3', '/discussions/102/reply']) {
    await p.goto(base + route);
    if (!await p.locator('textarea[name=sourceMarkdown]').isVisible()) throw new Error('source not available without JavaScript');
    const hint = p.locator('noscript p');
    if (!await hint.isVisible() || !(await hint.innerText()).includes('启用 JavaScript 后可在这里预览')) throw new Error('no-JS preview explanation missing');
  }
  await p.locator('textarea[name=sourceMarkdown]').fill('无脚本状态下的中文回复。');
  await p.getByRole('button', {name: '发表回复'}).click();
  await p.waitForURL(/\/discussions\/102\?postNumber=\d+/);
  if (!(await p.locator('body').innerText()).includes('无脚本状态下的中文回复。')) throw new Error('no-JS submission failed');
  await context.close();
  return {sourceAccessible: 3, noJavaScriptReply: true};
}
