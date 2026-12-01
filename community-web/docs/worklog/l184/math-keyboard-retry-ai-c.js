async page => {
  const context = await page.context().browser().newContext({viewport: {width: 390, height: 844}});
  const p = await context.newPage();
  await p.goto('http://127.0.0.1:18966/login?next=%2Fdiscussions%2F102%2Freply');
  const login = p.locator('form[action="/login"]');
  await login.locator('[name=email]').fill('qiao.bei@outside.example');
  await login.locator('[name=password]').fill('fixture-password');
  await login.getByRole('button', {name: '登录'}).click();
  await p.locator('textarea[name=sourceMarkdown]').fill('键盘下载失败也要保留');
  await p.route('**/vendor/mathlive/mathlive-module.js?*', route => route.abort());
  await p.locator('summary').filter({hasText: '公式'}).click();
  await p.getByRole('button', {name: '数学键盘', exact: true}).click();
  await p.getByText('数学键盘加载失败；仍可直接在正文中输入 LaTeX。').waitFor({state: 'visible'});
  if (await p.locator('textarea[name=sourceMarkdown]').inputValue() !== '键盘下载失败也要保留') throw new Error('lost draft');
  await p.getByRole('button', {name: '关闭', exact: true}).click();
  await p.unroute('**/vendor/mathlive/mathlive-module.js?*');
  await p.locator('summary').filter({hasText: '公式'}).click();
  await p.getByRole('button', {name: '数学键盘', exact: true}).click();
  await p.locator('math-field').waitFor({state: 'visible'});
  await context.close();
  return {failurePreserved: true, retry: true};
}
