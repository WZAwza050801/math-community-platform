async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto('http://127.0.0.1:18975/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    await p.waitForLoadState('load');
    const source = '表格内容完整性\n\n| 项 | 值 |\n|---|---|\n| 甲 | [replyview]EXTRA-PRIVATE[/replyview] | EXTRA-PUBLIC |\n\n' +
      '| 正常 | 值 |\n|---|---|\n| a\\|b | \\(x+1\\) |';
    await p.locator('textarea[name=sourceMarkdown]').fill(source);
    await p.getByRole('button', {name: '整篇预览'}).click();
    const preview = p.locator('[data-preview-output]');
    await preview.locator('table').waitFor();
    const previewText = await preview.innerText();
    if (!previewText.includes('EXTRA-PUBLIC') || !previewText.includes('EXTRA-PRIVATE') ||
        await preview.locator('table').count() !== 1 || !(await preview.locator('table').innerText()).includes('a|b')) throw new Error('preview content mismatch');
    await p.getByRole('button', {name: '返回编辑'}).click();
    await p.getByRole('button', {name: '发表回复'}).click();
    const number = new URL(p.url()).searchParams.get('postNumber');
    if (!number) throw new Error('missing new floor');
    const floor = p.locator('#post-' + number);
    const published = await floor.innerText();
    if (!published.includes('EXTRA-PUBLIC') || !published.includes('EXTRA-PRIVATE') || await floor.locator('table').count() !== 1) throw new Error('published content mismatch');
    const api = await context.request.get('http://127.0.0.1:18975/api/v1/discussions/102?postNumber=' + number);
    const data = await api.json(), post = data.posts.find(item => item.postNumber === Number(number));
    if (!post || post.sourceMarkdown.replaceAll('\r\n', '\n') !== source || !JSON.stringify(post.blocks).includes('EXTRA-PUBLIC')) throw new Error('author API mismatch');
    await floor.screenshot({path: `docs/worklog/l184/table-extra-${browser.browserType().name()}-${width}.png`});
    const guestContext = await browser.newContext({viewport: {width, height: 844}}), guest = await guestContext.newPage();
    await guest.goto('http://127.0.0.1:18975/discussions/102?postNumber=' + number);
    const guestFloor = guest.locator('#post-' + number);
    const guestText = await guestFloor.innerText();
    if (!guestText.includes('EXTRA-PUBLIC') || guestText.includes('EXTRA-PRIVATE')) throw new Error('guest HTML visibility');
    const guestApi = await (await guestContext.request.get('http://127.0.0.1:18975/api/v1/discussions/102?postNumber=' + number)).text();
    if (!guestApi.includes('EXTRA-PUBLIC') || guestApi.includes('EXTRA-PRIVATE')) throw new Error('guest API visibility');
    if (await guest.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) throw new Error('page overflow');
    await guestContext.close();
    results.push({width, extraPreserved: true, escapedPipeTable: true, previewPublished: true, guestPrivacy: true});
    await context.close();
  }
  return results;
}
