async page => {
  const base = 'http://127.0.0.1:18961', browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    const input = p.locator('textarea[name=sourceMarkdown]'), fileInput = p.locator('[data-file-input]');
    await fileInput.setInputFiles({name: 'selection.txt', mimeType: 'text/plain', buffer: Buffer.from('sample')});
    const textRow = p.locator('[data-file-list] li').filter({hasText: 'selection.txt'});
    await textRow.getByRole('button', {name: '插入正文'}).waitFor();
    await fileInput.setInputFiles('D:/数学研究平台开发/community-web/site_app/static/emoji/compass-cat-wave.png');
    const imageRow = p.locator('[data-file-list] li').filter({hasText: 'compass-cat-wave.png'});
    await imageRow.getByRole('button', {name: '插入正文'}).waitFor();
    const value = '前文被选文字后文';
    async function select(direction) {
      await input.fill(value);
      await input.evaluate((el, dir) => {el.focus(); el.setSelectionRange(2, 6, dir);}, direction);
    }
    async function verify(expected) {
      const inserted = await input.inputValue();
      if (inserted !== expected) throw new Error('wrong insertion: ' + JSON.stringify({inserted, expected}));
      await p.getByRole('button', {name: '撤销'}).click();
      if (await input.inputValue() !== value) throw new Error('undo lost selected text');
      await p.getByRole('button', {name: '重做'}).click();
      if (await input.inputValue() !== inserted) throw new Error('redo differs');
    }
    const files = JSON.parse(await p.locator('[data-file-ids]').inputValue());
    const txt = files.find(item => item.name === 'selection.txt'), img = files.find(item => item.name === 'compass-cat-wave.png');
    if (!txt || !img) throw new Error('uploads missing');
    for (const direction of ['forward', 'backward']) {
      for (const item of [{row: textRow, tag: `[selection.txt](/api/v1/attachments/${txt.id}/content)`},
                          {row: imageRow, tag: `![compass-cat-wave.png](/api/v1/attachments/${img.id}/content)`}]) {
        await select(direction);
        await item.row.getByRole('button', {name: '插入正文'}).click();
        await verify(direction === 'forward' ? '前文被选文字' + item.tag + '后文' : '前文' + item.tag + '被选文字后文');
      }
      await select(direction);
      await p.locator('[data-emoji-menu] summary').click();
      const emoji = p.locator('[data-emoji-grid] button').first();
      await emoji.focus();
      await p.keyboard.press('Enter');
      const tag = ':emoji[compass-cat-wave]:';
      await verify(direction === 'forward' ? '前文被选文字' + tag + '后文' : '前文' + tag + '被选文字后文');
    }
    await input.fill('中文推导 \\(x>0\\) ');
    await input.evaluate(el => {el.focus(); el.setSelectionRange(el.value.length, el.value.length);});
    await textRow.getByRole('button', {name: '插入正文'}).click();
    await imageRow.getByRole('button', {name: '插入正文'}).click();
    await p.locator('[data-emoji-menu] summary').click();
    await p.locator('[data-emoji-grid] button').first().click();
    const saved = await input.inputValue();
    await p.getByRole('status').filter({hasText: '草稿已保存在当前浏览器中'}).waitFor();
    await p.reload();
    await p.waitForFunction(value => document.querySelector('textarea[name=sourceMarkdown]').value === value, saved);
    await p.getByRole('button', {name: '整篇预览'}).click();
    const preview = p.locator('[data-preview-output]');
    await preview.locator('.katex').first().waitFor();
    await preview.locator(`a[href="/api/v1/me/file-drafts/${txt.id}/content"]`).waitFor();
    const stagedImage = preview.locator(`img[src="/api/v1/me/file-drafts/${img.id}/content"]`);
    await stagedImage.waitFor();
    await p.waitForFunction(el => el.complete && el.naturalWidth > 0, await stagedImage.elementHandle());
    await preview.locator('img[src="/static/emoji/compass-cat-wave.png"]').waitFor();
    await p.screenshot({path: `docs/worklog/l184/insert-selection-${browser.browserType().name()}-${width}.png`, fullPage: true});
    await p.getByRole('button', {name: '返回编辑'}).click();
    await p.getByRole('button', {name: '发表回复'}).click();
    await p.waitForURL(/\/discussions\/102\?postNumber=\d+/);
    const number = new URL(p.url()).searchParams.get('postNumber'), floor = p.locator('#post-' + number);
    await floor.locator(`img[src="/api/v1/attachments/${img.id}/content"]`).waitFor();
    await floor.locator('img[src="/static/emoji/compass-cat-wave.png"]').waitFor();
    const file = await context.request.get(base + `/api/v1/attachments/${txt.id}/content`);
    if (!file.ok() || await file.text() !== 'sample') throw new Error('published attachment mismatch');
    results.push({width, forwardBackward: true, textAndImage: true, emojiKeyboard: true, undoRedo: true,
      restored: true, preview: true, published: number});
    await context.close();
  }
  return results;
}
