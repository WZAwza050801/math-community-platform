async page => {
  const base = 'http://127.0.0.1:18958', browser = page.context().browser(), results = [];
  const topics = browser.browserType().name() === 'firefox' ? [5003, 5004] : [5001, 5002];
  for (let index = 0; index < 2; index++) {
    const width = [1100, 390][index], topic = topics[index], secret = 'MIXED-PRIVATE-' + topic;
    async function contextFor(email, next) {
      const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
      if (email) {
        await p.goto(base + '/login?next=' + encodeURIComponent(next));
        await p.locator('form[action="/login"] [name=email]').fill(email);
        await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
        await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
      }
      return {context, p};
    }
    const author = await contextFor('qiao.bei@outside.example', `/discussions/${topic}`);
    const authorData = await (await author.context.request.get(base + `/api/v1/discussions/${topic}?postNumber=2`)).json();
    const original = authorData.posts.find(item => item.postNumber === 2);
    if (!original || original.attachments.length !== 2 || !original.sourceMarkdown.includes(secret)) throw new Error('author source');
    const identifiers = original.attachments.map(item => item.id), names = original.attachments.map(item => item.name);
    // The PNG fixture is also a public emoji asset; its static asset filename is not private metadata.
    const privateHtmlNames = names.filter(name => name !== 'compass-cat-wave.png');
    async function locked(user, capture) {
      const response = await user.context.request.get(base + `/api/v1/discussions/${topic}?postNumber=2`);
      const post = (await response.json()).posts.find(item => item.postNumber === 2);
      const encoded = JSON.stringify(post);
      if (!post || !post.sourceMarkdown.includes('中文推导') || !post.sourceMarkdown.includes('【回复后可见的附件】') ||
          encoded.includes(secret) || identifiers.some(id => encoded.includes(id)) || names.some(name => encoded.includes(name)) || post.attachments.length) throw new Error('locked API metadata');
      await user.p.goto(base + `/discussions/${topic}?postNumber=2`);
      const floor = user.p.locator('#post-2');
      const text = await floor.innerText(), html = await floor.innerHTML();
      if (!text.includes('中文推导') || !text.includes('【回复后可见的附件】') || html.includes(secret) ||
          identifiers.some(id => html.includes(id)) || privateHtmlNames.some(name => html.includes(name))) throw new Error('locked HTML metadata');
      for (const id of identifiers) if ((await user.context.request.get(base + `/api/v1/attachments/${id}/content`)).status() !== 404) throw new Error('locked file bytes');
      await user.p.goto(base + `/discussions/${topic}/reply?postNumber=2`);
      const excerpt = await user.p.locator('textarea[name=excerpt]').inputValue();
      if (excerpt.includes(secret) || identifiers.some(id => excerpt.includes(id)) || names.some(name => excerpt.includes(name))) throw new Error('locked quote metadata');
      const preview = await user.context.request.post(base + '/api/v1/content/preview',
        {data: {sourceMarkdown: `:floor[${topic}:2:${original.version}]:`}});
      const body = await preview.text();
      if (body.includes(secret) || identifiers.some(id => body.includes(id)) || names.some(name => body.includes(name))) throw new Error('inline quote metadata');
      if (capture) {
        await user.p.goto(base + `/discussions/${topic}?postNumber=2`);
        await user.p.screenshot({path: `docs/worklog/l184/restricted-attachment-link-${browser.browserType().name()}-${width}.png`, fullPage: true});
      }
    }
    const guest = await contextFor(null), unreplied = await contextFor('lin.an@campus.example', `/discussions/${topic}`);
    await locked(guest, true);
    await locked(unreplied, false);
    const pending = await contextFor('e@campus.example', `/discussions/${topic}/reply`);
    await pending.p.goto(base + `/discussions/${topic}/reply`);
    await pending.p.locator('textarea[name=sourceMarkdown]').fill('合成待审回复，不应解锁附件。');
    const intent = await pending.p.locator('input[name=intentId]').inputValue();
    await pending.p.getByRole('button', {name: '发表回复'}).click();
    await pending.p.waitForURL('**/account/posts**');
    const receipt = await (await pending.context.request.get(base + '/api/v1/me/submissions/reply/' + encodeURIComponent(intent))).json();
    if (receipt.state !== 'pending') throw new Error('not pending');
    await locked(pending, false);
    const unlocked = await contextFor('wei.wei@campus.example', `/discussions/${topic}`);
    const read = (await (await unlocked.context.request.get(base + `/api/v1/discussions/${topic}?postNumber=2`)).json()).posts.find(item => item.postNumber === 2);
    if (!read || read.sourceMarkdown !== original.sourceMarkdown || read.attachments.length !== 2 ||
        !read.sourceMarkdown.includes(secret)) throw new Error('unlocked original differs');
    for (const id of identifiers) if (!(await unlocked.context.request.get(base + `/api/v1/attachments/${id}/content`)).ok()) throw new Error('unlocked file');
    const staff = await contextFor('s1@campus.example', `/discussions/${topic}`);
    const staffPost = (await (await staff.context.request.get(base + `/api/v1/discussions/${topic}?postNumber=2`)).json()).posts.find(item => item.postNumber === 2);
    if (!staffPost || staffPost.sourceMarkdown !== original.sourceMarkdown || staffPost.attachments.length !== 2) throw new Error('staff source');
    results.push({width, topic, guest: 'locked', unreplied: 'locked', pending: 'locked',
      publicReader: 'original and files', authorAndStaff: 'original', systemQuoteAndInline: 'locked'});
    for (const user of [author, guest, unreplied, pending, unlocked, staff]) await user.context.close();
  }
  return results;
}
