async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18922', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL('**/discussions/102/reply'), p.locator('form[action="/login"] button').click()]);
    const key = `LIST${browser.browserType().name()}${width}`;
    const source = `列表验收 ${key}\n\n- 中文 **重点**\n- 公式 \\(x+1\\) 与 \`代码\`\n- [仓库](https://github.com/example/repo)\n\n3. 第一项\n4. [replyview]LIST-SECRET-${key}[/replyview]`;
    await p.locator('textarea[name=sourceMarkdown]').fill(source);
    await p.getByRole('button', {name: '整篇预览'}).click();
    const preview = p.locator('[data-preview-output]');
    await preview.locator('ul > li').first().waitFor();
    if (await preview.locator('ul > li').count() !== 3 || await preview.locator('ol[start="3"] > li').count() !== 2) throw new Error('preview list structure');
    await preview.locator('.katex').first().waitFor();
    if (!(await preview.innerText()).includes(`LIST-SECRET-${key}`)) throw new Error('author preview omitted restricted content');
    await p.screenshot({path: `docs/worklog/l184/list-markdown-preview-${browser.browserType().name()}-${width}.png`});
    await p.getByRole('button', {name: '返回编辑'}).click();
    await Promise.all([p.waitForURL(/\/discussions\/102\?postNumber=\d+/), p.getByRole('button', {name: '发表回复'}).click()]);
    const number = Number(new URL(p.url()).searchParams.get('postNumber'));
    const own = p.locator(`#post-${number} [data-pdf-post-body]`);
    if (await own.locator('ul > li').count() !== 3 || await own.locator('ol[start="3"] > li').count() !== 2) throw new Error('published list structure');
    if (!(await own.innerText()).includes(`LIST-SECRET-${key}`)) throw new Error('author lost restricted content');
    await own.scrollIntoViewIfNeeded();
    await p.screenshot({path: `docs/worklog/l184/list-markdown-post-${browser.browserType().name()}-${width}.png`});
    const guest = await browser.newContext({viewport: {width, height: 844}}), g = await guest.newPage();
    await g.goto(base + `/discussions/102?postNumber=${number}`);
    const publicBody = g.locator(`#post-${number} [data-pdf-post-body]`);
    if ((await publicBody.innerText()).includes(`LIST-SECRET-${key}`)) throw new Error('guest saw restricted list text');
    if (!(await publicBody.innerText()).includes('回复后可见')) throw new Error('guest did not see placeholder');
    const api = await guest.request.get(base + `/api/v1/discussions/102?postNumber=${number}`);
    if ((await api.text()).includes(`LIST-SECRET-${key}`)) throw new Error('guest API leaked restricted list text');
    results.push({width, number, preview: true, published: true, authorCanRead: true, guestLocked: true});
    await guest.close(); await context.close();
  }
  return results;
}
