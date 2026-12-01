async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18966', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    const body = `只发表正文 ${browser.browserType().name()} ${width} ${Date.now()}`;
    await p.locator('textarea[name=sourceMarkdown]').fill(body);
    async function open() {
      await p.locator('summary').filter({hasText: '公式'}).click();
      await p.getByRole('button', {name: '数学键盘', exact: true}).click();
      await p.locator('math-field').waitFor({state: 'visible'});
      await p.waitForFunction(() => window.mathVirtualKeyboard?.visible);
      await p.waitForTimeout(250);
    }
    await open();
    await p.locator('[data-keycap-value="x"]').first().click();
    await p.waitForFunction(() => document.querySelector('math-field')?.value === 'x');
    p.once('dialog', dialog => dialog.accept());
    const requestPromise = p.waitForRequest(request => request.method() === 'POST' && request.url().endsWith('/discussions/102/reply'));
    await p.getByRole('button', {name: '发表回复'}).click();
    const request = await requestPromise;
    if ((request.postData() || '').includes('mathScratch')) throw new Error('scratch submitted to server');
    await p.waitForURL('**/discussions/102?postNumber=**');
    const postNumber = new URL(p.url()).searchParams.get('postNumber');
    const data = await (await p.request.get(base + '/api/v1/discussions/102')).json();
    const posted = data.posts.find(item => String(item.postNumber) === postNumber);
    if (!posted || posted.sourceMarkdown !== body) throw new Error('unexpected published source');
    await p.goto(base + '/discussions/102/reply');
    await p.getByRole('button', {name: '恢复待确认的草稿'}).click();
    if (await p.locator('textarea[name=sourceMarkdown]').inputValue() !== body) throw new Error('submitted draft missing');
    await open();
    if (await p.locator('math-field').evaluate(el => el.value) !== 'x') throw new Error('uninserted formula lost after publication');
    await p.getByRole('button', {name: '插入行内公式'}).click();
    const edited = await p.locator('textarea[name=sourceMarkdown]').inputValue();
    const retryResponse = p.waitForResponse(response => response.request().method() === 'POST' && response.url().endsWith('/discussions/102/reply'));
    await p.getByRole('button', {name: '发表回复'}).click();
    const rejected = await retryResponse; await p.waitForLoadState('load');
    if (rejected.status() !== 409 || await p.locator('textarea[name=sourceMarkdown]').inputValue() !== edited ||
        !(await p.locator('body').innerText()).includes('同一请求标识对应了不同内容')) throw new Error('changed retry did not retain source and reject conflict');
    const after = await (await p.request.get(base + '/api/v1/discussions/102')).json();
    if (after.posts.filter(item => item.sourceMarkdown === body).length !== 1) throw new Error('changed retry duplicated original post');
    results.push({width, confirmation: true, scratchNotSubmitted: true, postedBodyCorrect: true, scratchRecoverable: true, changedRetryRejected: true});
    await context.close();
  }
  return {browser: browser.browserType().name(), results};
}
