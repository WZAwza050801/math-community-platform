async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto('http://127.0.0.1:18963/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    await p.waitForLoadState('load');
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill('前文后文');
    await input.evaluate(el => { el.focus(); el.setSelectionRange(2, 2); });
    const menu = p.locator('.editor-tools-menu').filter({hasText: '格式'}).locator('summary');
    await menu.focus();
    await p.keyboard.press('Enter');
    await p.getByRole('button', {name: '表格', exact: true}).focus();
    await p.keyboard.press('Enter');
    const inserted = await input.inputValue();
    if (!inserted.startsWith('前文\n\n| 项目 | 内容 |') || !inserted.endsWith('\n\n后文')) throw new Error('table was not inserted at caret');
    if (await input.evaluate(el => el.value.slice(el.selectionStart, el.selectionEnd)) !== '项目') throw new Error('header not selected');
    await p.getByRole('button', {name: '撤销'}).click();
    if (await input.inputValue() !== '前文后文') throw new Error('table undo');
    await p.getByRole('button', {name: '重做'}).click();
    if (await input.inputValue() !== inserted) throw new Error('table redo');
    await input.fill('前文选区后文');
    await input.evaluate(el => { el.focus(); el.setSelectionRange(2, 4); });
    await menu.focus();
    await p.keyboard.press('Enter');
    await p.getByRole('button', {name: '表格', exact: true}).focus();
    await p.keyboard.press('Enter');
    if (!(await input.inputValue()).startsWith('前文选区\n\n| 项目 | 内容 |') ||
        !(await input.inputValue()).endsWith('\n\n后文')) throw new Error('table insertion removed selected text');

    const header = '| ' + Array.from({length: 8}, (_, i) => '列' + i + 'LongHeaderABCDEFG').join(' | ') + ' |';
    const divider = '| ' + Array(8).fill('---').join(' | ') + ' |';
    const row = '| 中文 | \\(x+1\\) | `a\\|b` | 甲 | 乙 | 丙 | 丁 | 戊 |';
    const source = '证明与表格\n\n' + [header, divider, row].join('\n') +
      '\n$$\ny^2\n$$\n\n[replyview]\n\n| 权限 | 内容 |\n|---|---|\n| 隐藏 | TABLE-BROWSER-SECRET |\n\n[/replyview]';
    await input.fill(source);
    await p.getByRole('button', {name: '整篇预览'}).click();
    const preview = p.locator('[data-preview-output]');
    await preview.locator('table').first().waitFor();
    if (await preview.locator('table').count() !== 2 || await preview.locator('td .katex').count() !== 1 ||
        await preview.locator('.formula-scroll:not(.formula-inline) .katex').count() !== 1 ||
        !(await preview.locator('table').first().innerText()).includes('a|b')) throw new Error('mixed preview');
    if (await preview.locator('.editor-table-scroll').nth(1).locator('.reply-visible-label').count() !== 1) throw new Error('restricted table label');
    const expected = await preview.locator('table').allTextContents();
    const scroll = await preview.locator('.editor-table-scroll').first().evaluate(el => ({width: el.clientWidth, scroll: el.scrollWidth}));
    if (width === 390 && scroll.scroll <= scroll.width) throw new Error('wide table did not scroll');
    if (width === 390) {
      const region = preview.locator('.editor-table-scroll').first();
      await region.focus();
      await p.keyboard.press('ArrowRight');
      await p.waitForFunction(el => el.scrollLeft > 0, await region.elementHandle(), {timeout: 2000});
    }
    if (await p.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) throw new Error('page overflow');
    await p.getByRole('button', {name: '返回编辑'}).click();
    await p.getByRole('button', {name: '发表回复'}).click();
    const number = new URL(p.url()).searchParams.get('postNumber');
    if (!number) throw new Error('missing new floor');
    const floor = p.locator('#post-' + number);
    await floor.locator('td .katex').first().waitFor();
    const published = await floor.locator('table').allTextContents();
    if (JSON.stringify(published) !== JSON.stringify(expected)) throw new Error('preview/published mismatch ' + JSON.stringify({expected, published}));
    const api = await context.request.get('http://127.0.0.1:18963/api/v1/discussions/102?postNumber=' + number);
    const data = await api.json(), post = data.posts.find(item => item.postNumber === Number(number));
    if (!post || post.sourceMarkdown.replaceAll('\r\n', '\n') !== source ||
        !post.blocks.some(block => block.table && block.inlines.some(item => item.tableSeparator))) throw new Error('compatible API projection');
    await floor.screenshot({path: `docs/worklog/l184/table-autolink-${browser.browserType().name()}-${width}.png`});
    const guestContext = await browser.newContext({viewport: {width, height: 844}}), guest = await guestContext.newPage();
    await guest.goto('http://127.0.0.1:18963/discussions/102?postNumber=' + number);
    if ((await guest.content()).includes('TABLE-BROWSER-SECRET') ||
        (await (await guestContext.request.get('http://127.0.0.1:18963/api/v1/discussions/102?postNumber=' + number)).text()).includes('TABLE-BROWSER-SECRET')) throw new Error('restricted table leaked');
    await guestContext.close();
    results.push({width, caret: true, undoRedo: true, previewPublished: true, mobileScroll: width !== 390 || scroll.scroll > scroll.width,
      guestLocked: true, compatibleParagraphs: true});
    await context.close();
  }
  return results;
}
