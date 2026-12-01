async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto('http://127.0.0.1:18977/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    await p.waitForLoadState('load');
    const source = '中文推导\\n\\n```c++\\n\\n$$literal$$\\n\\\\(keep\\\\)\\n```\\n\\n~~~tex\\n$$also_literal$$\\n~~~\\n\\n真实公式 \\\\(x+1\\\\)'.replaceAll('\\n', '\n').replaceAll('\\\\', '\\');
    await p.locator('textarea[name=sourceMarkdown]').fill(source);
    await p.getByRole('button', {name: '整篇预览'}).click();
    const preview = p.locator('[data-preview-output]');
    await preview.locator('.katex').first().waitFor();
    if (await preview.locator('pre code').count() !== 2 || await preview.locator('.formula-scroll').count() !== 1 ||
        !(await preview.locator('pre code').first().textContent()).startsWith('\n$$literal$$')) throw new Error('preview code/math mismatch');
    await p.getByRole('button', {name: '返回编辑'}).click();
    await p.getByRole('button', {name: '发表回复'}).click();
    const number = new URL(p.url()).searchParams.get('postNumber');
    if (!number) throw new Error('missing published floor');
    const floor = p.locator('#post-' + number);
    if (await floor.locator('pre code').count() !== 2 || await floor.locator('.formula-scroll').count() !== 1 ||
        !(await floor.locator('pre code').first().textContent()).startsWith('\n$$literal$$')) throw new Error('published code/math mismatch');
    const api = await context.request.get('http://127.0.0.1:18977/api/v1/discussions/102?postNumber=' + number);
    const data = await api.json(), post = data.posts.find(item => item.postNumber === Number(number));
    if (!post || post.sourceMarkdown.replaceAll('\r\n', '\n') !== source || post.blocks.filter(item => item.type === 'code').length !== 2) throw new Error('API projection mismatch');
    await p.screenshot({path: `docs/worklog/l184/fence-${browser.browserType().name()}-${width}.png`, fullPage: true});
    results.push({width, preview: true, published: true, rawSource: true, compatibleCodeBlocks: true});
    await context.close();
  }
  return results;
}
