async page => {
  const context = await page.context().browser().newContext(), p = await context.newPage();
  await p.goto('http://127.0.0.1:18960/login?next=%2Fdiscussions%2F102%2Freply');
  await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
  await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
  await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
  await p.waitForURL('**/discussions/102/reply');
  const input = p.locator('textarea[name=sourceMarkdown]');
  await input.fill('测试附件 ');
  await p.locator('[data-file-input]').setInputFiles('D:/数学研究平台开发/community-web/site_app/static/emoji/compass-cat-wave.png');
  const row = p.locator('[data-file-list] li').filter({hasText: 'compass-cat-wave.png'});
  await row.getByRole('button', {name: '插入正文'}).waitFor();
  await row.getByRole('button', {name: '插入正文'}).click();
  const body = await input.inputValue();
  await p.getByRole('button', {name: '整篇预览'}).click();
  await p.locator('[data-preview-output] img').waitFor();
  await row.getByRole('button', {name: '插入正文'}).click();
  const insertMessage = await p.locator('[data-file-status]').innerText();
  await row.getByRole('button', {name: '移除'}).click();
  await row.waitFor({state: 'detached'});
  const result = {insertMessage, bodyKept: (await input.inputValue()) === body,
    previewStillVisible: await p.locator('[data-preview-output]').isVisible(),
    staleImageStillVisible: await p.locator('[data-preview-output] img').isVisible()};
  await context.close();
  return result;
}
