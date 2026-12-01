async page => {
  const p = await page.context().newPage();
  await p.goto('http://127.0.0.1:18954/login?next=%2Fdiscussions%2F102%2Freply');
  await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
  await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
  await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
  await p.waitForURL('**/discussions/102/reply');
  const input = p.locator('textarea[name=sourceMarkdown]');
  await input.fill('大图 PDF ');
  await p.locator('[data-file-input]').setInputFiles('C:/Users/31168/AppData/Local/Temp/community-l184-pdf-preview-large-image-v2.pdf');
  const row = p.locator('[data-file-list] li').filter({hasText:'community-l184-pdf-preview-large-image-v2.pdf'});
  await row.getByRole('button', {name:'插入正文'}).waitFor();
  await input.evaluate(el => {el.focus(); el.setSelectionRange(el.value.length, el.value.length);});
  await row.getByRole('button', {name:'插入正文'}).click();
  await p.getByRole('button', {name:'发表回复'}).click();
  await p.waitForURL(/\/discussions\/102\?postNumber=\d+/);
  const postNumber = new URL(p.url()).searchParams.get('postNumber');
  await p.close();
  return {postNumber};
}
