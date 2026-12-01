async page => {
  const context = await page.context().browser().newContext({viewport: {width: 390, height: 844}});
  const p = await context.newPage();
  await p.goto('http://127.0.0.1:18996/login?next=%2Fdiscussions%2F102%2Freply');
  const login = p.locator('form[action="/login"]');
  await login.locator('[name=email]').fill('qiao.bei@outside.example');
  await login.locator('[name=password]').fill('fixture-password');
  await login.getByRole('button', {name: '登录'}).click();
  const input = p.locator('textarea[name=sourceMarkdown]');
  await input.fill('\\(\\href{javascript:alert(1)}{click}\\)');
  await p.locator('[data-formula-live] .formula-scroll').waitFor({state: 'visible'});
  if (await p.locator('[data-formula-live] a[href^="javascript:"]').count()) throw new Error('untrusted formula link');
  await input.fill('\\(\\def\\a{\\a}\\a\\)');
  await p.locator('[data-formula-live] .formula-error').waitFor({state: 'visible'});
  if (await input.inputValue() !== '\\(\\def\\a{\\a}\\a\\)') throw new Error('formula source lost');
  if (!await input.isEditable()) throw new Error('editor frozen by macro');
  await context.close();
  return {unsafeLinkNotCreated: true, recursiveMacroBounded: true, sourceRetained: true};
}
