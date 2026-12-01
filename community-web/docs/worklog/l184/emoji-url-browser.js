async page => {
  const base = 'http://127.0.0.1:18959', browser = page.context().browser(), results = [];
  const marker = ':emoji[compass-cat-wave]:', literalUrl = 'https://example.org/path/' + marker;
  const repository = 'https://github.com/discourse/discourse';
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill(repository);
    await input.evaluate(el => {el.focus(); el.setSelectionRange(el.value.length, el.value.length);});
    await p.locator('[data-inline-quote-menu] summary').click();
    await p.locator('[data-inline-quote-url]').fill('/discussions/102?postNumber=2#post-2');
    await p.locator('[data-inline-quote-insert]').click();
    await p.waitForFunction(value => document.querySelector('textarea[name=sourceMarkdown]').value === value,
      repository + ' :floor[102:2:1]:');
    await p.getByRole('button', {name: '撤销'}).click();
    if (await input.inputValue() !== repository) throw new Error('quote URL undo');
    await p.getByRole('button', {name: '重做'}).click();
    if (await input.inputValue() !== repository + ' :floor[102:2:1]:') throw new Error('quote URL redo');
    const initial = `中文 ${literalUrl}，括号 (https://example.net)${marker} 引用 (https://example.com):floor[102:2:1]: 公式 \\(x>0\\) [replyview]EMOJI-URL-SECRET[/replyview] 仓库 ${repository}`;
    await input.fill(initial);
    await input.evaluate(el => {el.focus(); el.setSelectionRange(el.value.length, el.value.length);});
    await p.locator('[data-emoji-menu] summary').click();
    await p.locator('[data-emoji-grid] button').first().click();
    const source = await input.inputValue();
    if (source !== initial + ' ' + marker) throw new Error('emoji was not separated at end of URL');
    await p.getByRole('button', {name: '撤销'}).click();
    if (await input.inputValue() !== initial) throw new Error('undo');
    await p.getByRole('button', {name: '重做'}).click();
    if (await input.inputValue() !== source) throw new Error('redo');
    await p.reload();
    await p.waitForFunction(value => document.querySelector('textarea[name=sourceMarkdown]').value === value, source);
    await p.getByRole('button', {name: '整篇预览'}).click();
    const preview = p.locator('[data-preview-output]');
    const literal = preview.getByRole('link', {name: literalUrl, exact: true});
    await literal.waitFor();
    if (!(await literal.getAttribute('href')).includes('%5Bcompass-cat-wave%5D')) throw new Error('URL truncated');
    await preview.getByRole('link', {name: repository, exact: true}).waitFor();
    await preview.getByRole('link', {name: /第 2 楼/}).waitFor();
    await preview.locator('.katex').waitFor();
    if (await preview.locator('img.community-emoji').count() !== 2) throw new Error('wrong number of emoji');
    await p.screenshot({path: `docs/worklog/l184/emoji-url-${browser.browserType().name()}-${width}.png`, fullPage: true});
    await p.getByRole('button', {name: '返回编辑'}).click();
    await p.getByRole('button', {name: '发表回复'}).click();
    await p.waitForURL(/\/discussions\/102\?postNumber=\d+/);
    const number = new URL(p.url()).searchParams.get('postNumber'), floor = p.locator('#post-' + number);
    await floor.getByRole('link', {name: literalUrl, exact: true}).waitFor();
    if (await floor.locator('img.community-emoji').count() !== 2) throw new Error('published emoji');
    const guest = await browser.newContext({viewport: {width, height: 844}});
    const response = await guest.request.get(base + '/api/v1/discussions/102?postNumber=' + number);
    const data = await response.json(), post = data.posts.find(item => item.postNumber === Number(number));
    if (!post || JSON.stringify(post).includes('EMOJI-URL-SECRET')) throw new Error('guest secret exposed');
    const items = post.blocks.flatMap(block => block.inlines || []);
    if (!items.some(item => item.type === 'link' && item.text === literalUrl) ||
        items.filter(item => item.emojiId === 'compass-cat-wave').length !== 2 ||
        !items.some(item => item.floorQuote && item.text.includes('第 2 楼'))) throw new Error('guest projection');
    await guest.close();
    results.push({width, literalUrl: true, insertedEmoji: true, quoteAfterUrl: true, undoRedo: true, draft: true,
      previewPublished: true, guestRestricted: true, floor: number});
    await context.close();
  }
  return results;
}
