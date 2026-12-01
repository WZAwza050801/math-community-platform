async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18963', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    const normal = 'https://github.com/discourse/discourse', longUrl = 'https://example.org/' + 'a'.repeat(300);
    const secret = `https://example.org/private-${browser.browserType().name()}-${width}-${Date.now()}`;
    const equation = Array(40).fill('\\frac{x}{1+x}').join('+');
    const source = `链接 ${normal}，后文。\n\n长链接 ${longUrl}\n\n代码 \`https://example.org/code\` 公式 \\(\\text{https://example.org/math}\\)\n\n$$\n${equation}\n$$\n\n[replyview]${secret}[/replyview]`;
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill(source);
    await p.getByRole('button', {name: '整篇预览'}).click();
    const preview = p.locator('[data-preview-output]'); await preview.waitFor({state: 'visible'});
    if (await preview.locator(`a[href="${normal}"]`).count() !== 1 ||
        await preview.locator(`a[href="${normal}%EF%BC%8C%E5%90%8E%E6%96%87"]`).count() ||
        await preview.locator('code a').count()) throw new Error('preview links, punctuation, or code incorrect');
    if (!await preview.locator(`a[href="${secret}"]`).count()) throw new Error('author preview missing restricted link');
    await p.getByRole('button', {name: '返回编辑'}).click();
    if (await input.inputValue() !== source) throw new Error('preview changed source');
    await p.getByRole('button', {name: '发表回复'}).click();
    const floorNumber = new URL(p.url()).searchParams.get('postNumber');
    if (!floorNumber) throw new Error('missing new floor');
    const floor = p.locator('#post-' + floorNumber), anchor = floor.locator(`a[href="${longUrl}"]`);
    await anchor.waitFor({state: 'visible'});
    const formula = floor.locator('.formula-scroll:not(.formula-inline)');
    await formula.locator('.katex-display').waitFor({state: 'visible'});
    const formulaSize = await formula.evaluate(el => ({width: el.clientWidth, scroll: el.scrollWidth}));
    if (width === 390 && formulaSize.scroll <= formulaSize.width) throw new Error('long formula lost its own scrolling region');
    const geometry = await anchor.evaluate(el => {
      const container = el.closest('.floor-body').getBoundingClientRect();
      const rects = [...el.getClientRects()].map(r => ({left: r.left, right: r.right}));
      return {left: container.left, right: container.right, rects};
    });
    if (geometry.rects.some(rect => rect.left < geometry.left - 1 || rect.right > geometry.right + 1))
      throw new Error('published long link clipped: ' + JSON.stringify({width, geometry}));
    const guest = await browser.newContext({viewport: {width, height: 844}}), g = await guest.newPage();
    await g.goto(base + `/discussions/102?postNumber=${floorNumber}`);
    if ((await g.content()).includes(secret) || !await g.locator(`#post-${floorNumber} a[href="${normal}"]`).count()) throw new Error('guest visibility or public link');
    const api = await (await g.request.get(base + '/api/v1/discussions/102')).json();
    const post = api.posts.find(item => String(item.postNumber) === floorNumber);
    if (!post || JSON.stringify(post).includes(secret) || !JSON.stringify(post.blocks).includes(normal)) throw new Error('guest API visibility');
    await floor.screenshot({path: `docs/worklog/l184/autolink-${browser.browserType().name()}-${width}.png`});
    results.push({width, preview: true, published: true, originalSource: true, codePreserved: true, guestPrivate: true, noLinkClipping: true, longFormulaScroll: true});
    await guest.close(); await context.close();
  }
  return {browser: browser.browserType().name(), results};
}
