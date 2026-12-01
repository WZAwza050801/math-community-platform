async page => {
  const base = 'http://127.0.0.1:18961', browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    for (const [entry, url] of [['quote', '/discussions/102/reply?postNumber=2'],
                                ['topic', '/communities/number-theory/compose']]) {
      await p.goto(base + url);
      const input = p.locator('textarea[name=sourceMarkdown]');
      await p.locator('[data-file-input]').setInputFiles({name: 'entry.txt', mimeType: 'text/plain', buffer: Buffer.from('entry')});
      const row = p.locator('[data-file-list] li').filter({hasText: 'entry.txt'});
      await row.getByRole('button', {name: '插入正文'}).waitFor();
      await input.fill('前文被选文字后文');
      await input.evaluate(el => {el.focus(); el.setSelectionRange(2, 6, 'backward');});
      await row.getByRole('button', {name: '插入正文'}).click();
      let inserted = await input.inputValue();
      if (!/^前文\[entry\.txt\]\([^)]*\)被选文字后文$/.test(inserted)) throw new Error(entry + ' attachment at backward caret: ' + inserted);
      await p.getByRole('button', {name: '撤销'}).click();
      if (await input.inputValue() !== '前文被选文字后文') throw new Error(entry + ' attachment undo');
      await input.evaluate(el => {el.focus(); el.setSelectionRange(2, 6, 'backward');});
      await p.locator('[data-emoji-menu] summary').click();
      await p.locator('[data-emoji-grid] button').first().click();
      inserted = await input.inputValue();
      if (inserted !== '前文:emoji[compass-cat-wave]:被选文字后文') throw new Error(entry + ' emoji at backward caret: ' + inserted);
      await p.getByRole('button', {name: '撤销'}).click();
      if (await input.inputValue() !== '前文被选文字后文') throw new Error(entry + ' emoji undo');
      results.push({width, entry, attachment: true, emoji: true, undo: true});
    }
    await context.close();
  }
  return results;
}
