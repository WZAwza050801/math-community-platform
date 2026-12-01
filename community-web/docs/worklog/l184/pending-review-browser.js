async page => {
  const base = 'http://127.0.0.1:18994', results = [];
  for (const [width, email] of [[1100, 'r@campus.example'], [390, 'e@campus.example']]) {
    const contexts = await Promise.all(Array.from({length: 4}, () => page.context().browser().newContext({viewport: {width, height: 844}})));
    const [guest, author, staff, topicAuthor] = await Promise.all(contexts.map(context => context.newPage()));
    async function login(p, mail, next) {
      await p.goto(base + '/login?next=' + encodeURIComponent(next));
      const form = p.locator('form[action="/login"]');
      await form.locator('[name=email]').fill(mail);
      await form.locator('[name=password]').fill('fixture-password');
      await form.getByRole('button', {name: '登录'}).click();
    }
    await login(author, email, '/discussions/105/reply');
    if ((await (await author.request.get(base + '/api/v1/discussions/105')).text()).includes('review-browser-secret')) throw new Error('not locked initially');
    const body = `网页待审回复样例 ${width}-${Date.now()}`;
    await author.locator('textarea[name=sourceMarkdown]').fill(body);
    await author.locator('[data-file-input]').setInputFiles('docs/worklog/l184/samples/proof-sample.tex');
    await author.locator('[data-file-list] li').filter({hasText: 'proof-sample.tex'}).getByRole('button', {name: '插入正文'}).waitFor({state: 'visible'});
    await author.getByRole('button', {name: '发表回复'}).click();
    if (!new URL(author.url()).pathname.endsWith('/account/posts') || !await author.getByText(body, {exact: true}).count()) throw new Error('own pending reply missing');
    const ownSection = author.locator('section').filter({hasText: body});
    const ownAttachment = await ownSection.getByRole('link', {name: '查看待审附件：proof-sample.tex'}).getAttribute('href');
    if ((await author.request.get(base + ownAttachment)).status() !== 200 || (await guest.request.get(base + ownAttachment)).status() !== 401) throw new Error('own pending attachment');
    if ((await (await guest.request.get(base + '/api/v1/discussions/105')).text()).includes(body)) throw new Error('pending reply public');
    await login(staff, 's1@campus.example', '/staff/replies');
    const item = staff.locator('section').filter({hasText: body});
    await item.waitFor({state: 'visible'});
    const attachment = await item.getByRole('link', {name: '查看待审附件：proof-sample.tex'}).getAttribute('href');
    if ((await staff.request.get(base + attachment)).status() !== 200 || (await guest.request.get(base + attachment)).status() !== 401) throw new Error('private pending attachment');
    await item.locator('textarea[name=reason]').fill('核对正文及附件，可以公开');
    await staff.screenshot({path: `docs/worklog/l184/pending-review-${width}.png`, fullPage: true});
    await item.getByRole('button', {name: '通过并公开'}).click();
    if (await staff.getByText(body, {exact: true}).count()) throw new Error('approved reply remains in queue');
    const publicText = await (await guest.request.get(base + '/api/v1/discussions/105')).text();
    if (!publicText.includes(body) || publicText.includes('review-browser-secret')) throw new Error('guest publication or restriction');
    if (!(await (await author.request.get(base + '/api/v1/discussions/105')).text()).includes('review-browser-secret')) throw new Error('public reply did not unlock');
    await author.goto(base + '/account/posts');
    if (!await author.getByText(body, {exact: true}).count() || !await author.getByText('已公开', {exact: false}).count()) throw new Error('own published reply');
    await login(topicAuthor, 'lin.an@campus.example', '/account/notifications');
    if (!await topicAuthor.getByText('有人回复了你的主题。').count()) throw new Error('topic author notification');
    results.push({width, pendingPrivate: true, authorCanReview: true, staffAttachment: true, approve: true, published: true, unlock: true, notification: true});
    for (const context of contexts) await context.close();
  }
  return results;
}
