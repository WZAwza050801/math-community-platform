async page => {
  const p = await page.context().browser().newPage({viewport: {width: 1100, height: 844}});
  await p.goto('http://127.0.0.1:18961/login?next=%2Fdiscussions%2F102%2Freply');
  await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
  await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
  await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
  await p.waitForURL('**/discussions/102/reply');
  const source = p.locator('textarea[name=sourceMarkdown]');
  await p.locator('[data-file-input]').setInputFiles({name: 'selection.txt', mimeType: 'text/plain', buffer: Buffer.from('sample')});
  const row = p.locator('[data-file-list] li').filter({hasText: 'selection.txt'});
  await row.getByRole('button', {name: '插入正文'}).waitFor();
  await source.fill('前文被选文字后文');
  await source.evaluate(el => {el.focus(); el.setSelectionRange(2, 6, 'forward');});
  await row.getByRole('button', {name: '插入正文'}).click();
  const attachment = await source.inputValue();
  await source.fill('前文被选文字后文');
  await source.evaluate(el => {el.focus(); el.setSelectionRange(2, 6, 'forward');});
  await p.locator('[data-emoji-menu] summary').click();
  await p.locator('[data-emoji-grid] button').first().click();
  const emoji = await source.inputValue();
  await p.close();
  return {attachment, attachmentSelectedTextKept: attachment.includes('被选文字'),
    emoji, emojiSelectedTextKept: emoji.includes('被选文字')};
}
