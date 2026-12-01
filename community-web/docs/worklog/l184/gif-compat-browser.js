async page => {
  const browser = page.context().browser(), browserName = browser.browserType().name(), results = [];
  const check = (condition, message) => { if (!condition) throw new Error(message); };
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    const p = await context.newPage(), gifRequests = [];
    p.on('request', request => { if (request.url().endsWith('/static/emoji/fixture-gif.gif')) gifRequests.push(request.url()); });
    await p.route('**/static/emoji/manifest.json', async route => {
      const upstream = await route.fetch(), manifest = await upstream.json();
      manifest.groups.push({id: 'fixture-animation', name: '动态测试', items: [
        {id: 'fixture-gif', name: '测试动态表情', alt: '圆规猫动态测试', file: 'fixture-gif.gif'}
      ]});
      await route.fulfill({response: upstream, json: manifest});
    });
    await p.route('**/static/emoji/fixture-gif.gif', async route => {
      const response = await p.request.get('http://127.0.0.1:18982/gif-test-fixture');
      await route.fulfill({response});
    });
    await p.goto('http://127.0.0.1:18982/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill('前后');
    await input.evaluate(el => { el.focus(); el.setSelectionRange(1, 1); });
    await p.locator('[data-emoji-menu] summary').click();
    await p.getByRole('tab', {name: '圆规猫'}).waitFor();
    check(gifRequests.length === 0, 'GIF requested before its group opened');
    await p.getByRole('tab', {name: '动态测试'}).click();
    const image = p.locator('[data-emoji-grid] img');
    await image.waitFor({state: 'visible'});
    await p.waitForFunction(() => { const img = document.querySelector('[data-emoji-grid] img'); return img && img.complete && img.naturalWidth > 0; });
    check(gifRequests.length === 1, 'GIF not loaded on demand');
    const before = await image.screenshot({animations: 'allow'});
    let framesDiffer = false;
    for (let attempt = 0; attempt < 6 && !framesDiffer; attempt++) {
      await p.waitForTimeout(75);
      const after = await image.screenshot({animations: 'allow'});
      framesDiffer = before.length !== after.length || before.some((value, index) => value !== after[index]);
    }
    check(framesDiffer, 'animated GIF did not advance frames');
    await p.screenshot({path: `docs/worklog/l184/gif-panel-${browserName}-${width}.png`, fullPage: true});
    await p.getByRole('button', {name: '动态测试：测试动态表情'}).click();
    check(await input.inputValue() === '前:emoji[fixture-gif]:后', 'cursor insertion');
    await p.getByRole('button', {name: '撤销'}).click();
    check(await input.inputValue() === '前后', 'undo');
    await p.getByRole('button', {name: '重做'}).click();
    await p.getByRole('button', {name: '整篇预览'}).click();
    const preview = p.locator('[data-preview-output] img.community-emoji');
    await preview.waitFor({state: 'visible'});
    check(await preview.getAttribute('src') === '/static/emoji/fixture-gif.gif', 'preview source');
    await p.getByRole('button', {name: '返回编辑'}).click();
    await p.getByRole('button', {name: '发表回复'}).click();
    const number = new URL(p.url()).searchParams.get('postNumber');
    const published = p.locator('#post-' + number + ' img.community-emoji');
    await published.waitFor({state: 'visible'});
    check(await published.getAttribute('src') === '/static/emoji/fixture-gif.gif', 'published source');
    const api = await (await p.request.get('http://127.0.0.1:18982/api/v1/discussions/102?postNumber=' + number)).json();
    const post = api.posts.find(item => String(item.postNumber) === number);
    check(post.sourceMarkdown.includes(':emoji[fixture-gif]:') && JSON.stringify(post.blocks).includes('圆规猫动态测试'), 'fallback');
    results.push({width, lazy: true, cursor: true, undo: true, preview: true, published: true, fallback: true});
    await context.close();
  }
  return results;
}
