async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18922';
  const context = await browser.newContext({viewport: {width: 390, height: 844}, javaScriptEnabled: false});
  const p = await context.newPage();
  await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
  await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
  await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
  await Promise.all([p.waitForURL('**/discussions/102/reply'), p.locator('form[action="/login"] button').click()]);
  await p.locator('textarea[name=sourceMarkdown]').fill('无脚本列表\n\n- 第一项\n- 第二项');
  await Promise.all([p.waitForURL(/\/discussions\/102\?postNumber=\d+/), p.getByRole('button', {name: '发表回复'}).click()]);
  const number = Number(new URL(p.url()).searchParams.get('postNumber'));
  const items = p.locator(`#post-${number} [data-pdf-post-body] ul > li`);
  if (await items.count() !== 2 || !(await items.first().innerText()).includes('第一项')) throw new Error('no-JS list publication failed');
  await context.close();
  return {width: 390, postNumber: number, noJsPublication: true};
}
