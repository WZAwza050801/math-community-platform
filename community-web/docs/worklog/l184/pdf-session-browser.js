async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18942', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    async function login(target, email) {
      await target.goto(base + '/login?next=%2Faccount');
      await target.locator('form[action="/login"] [name=email]').fill(email);
      await target.locator('form[action="/login"] [name=password]').fill('fixture-password');
      await target.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
      await target.waitForURL('**/account');
    }
    await login(p, 'qiao.bei@outside.example');
    await p.goto(base + '/discussions/102/reply');
    await p.locator('textarea[name=sourceMarkdown]').fill('保留正文及待发表 PDF。');
    const filename = 'community-l184-pdf-preview-multipage-v2.pdf';
    await p.locator('[data-file-input]').setInputFiles('C:/Users/31168/AppData/Local/Temp/' + filename);
    await p.locator('[data-file-list] li').filter({hasText: filename}).getByRole('button', {name: '插入正文'}).waitFor();
    const id = JSON.parse(await p.locator('[data-file-ids]').inputValue()).find(file => file.name === filename).id;
    const viewer = await context.newPage();
    await viewer.goto(base + '/pdf-preview/draft/' + id);
    await viewer.locator('[data-pdf-page]').getByText('第 1 / 3 页').waitFor({timeout: 30000});
    const originalWidth = await viewer.locator('canvas').evaluate(c => c.getBoundingClientRect().width);
    await viewer.evaluate(() => {
      window.testVisibility = 'hidden';
      Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => window.testVisibility});
      document.dispatchEvent(new Event('visibilitychange'));
    });
    if (await viewer.locator('canvas').evaluate(c => c.width !== 0 || c.height !== 0)) throw new Error('hidden canvas retained');
    if (await viewer.locator('.filename').isVisible() || await viewer.locator('.controls').isVisible()) throw new Error('hidden metadata retained');
    const second = await context.newPage();
    await login(second, 'wei.wei@campus.example');
    let release, seen;
    const arrived = new Promise(resolve => {seen = resolve;});
    const gate = new Promise(resolve => {release = resolve;});
    await viewer.route('**/pdf-preview/draft/' + id, async route => {seen(); await gate; await route.continue();}, {times: 1});
    await viewer.evaluate(() => { window.testVisibility = 'visible'; document.dispatchEvent(new Event('visibilitychange')); });
    await arrived;
    if (await viewer.locator('.filename').isVisible() || await viewer.locator('.controls').isVisible()) throw new Error('metadata shown before recheck');
    if (await viewer.locator('canvas').evaluate(c => c.width !== 0)) throw new Error('canvas shown before recheck');
    release();
    await viewer.getByRole('status').getByText('附件已不可访问，请返回原讨论核对。').waitFor();
    if (await viewer.locator('.filename').isVisible() || await viewer.locator('.controls').isVisible()) throw new Error('metadata shown to other account');
    await viewer.screenshot({path: `docs/worklog/l184/pdf-session-${browser.browserType().name()}-${width}.png`});
    await login(second, 'qiao.bei@outside.example');
    await viewer.getByRole('button', {name: '重试'}).click();
    await viewer.locator('[data-pdf-page]').getByText('第 1 / 3 页').waitFor({timeout: 30000});
    if (!await viewer.locator('.filename').isVisible()) throw new Error('owner did not recover');
    const recoveredWidth = await viewer.locator('canvas').evaluate(c => c.getBoundingClientRect().width);
    if (Math.abs(recoveredWidth - originalWidth) > 1) throw new Error(`page width changed after recheck: ${originalWidth} -> ${recoveredWidth}`);
    let requests = 0, releaseOld, sawOld;
    const oldArrived = new Promise(resolve => {sawOld = resolve;});
    const oldGate = new Promise(resolve => {releaseOld = resolve;});
    await viewer.route('**/pdf-preview/draft/' + id, async route => {
      const response = await route.fetch();
      requests++;
      if (requests === 1) {
        if (response.status() !== 200) throw new Error('old request was not authorized');
        sawOld();
        await oldGate;
      }
      try { await route.fulfill({response}); } catch (_) { /* The invalidated request may already be aborted. */ }
    }, {times: 2});
    await viewer.evaluate(() => { window.testVisibility = 'hidden'; document.dispatchEvent(new Event('visibilitychange')); window.testVisibility = 'visible'; document.dispatchEvent(new Event('visibilitychange')); });
    await oldArrived;
    await viewer.evaluate(() => { window.testVisibility = 'hidden'; document.dispatchEvent(new Event('visibilitychange')); });
    await login(second, 'wei.wei@campus.example');
    await viewer.evaluate(() => { window.testVisibility = 'visible'; document.dispatchEvent(new Event('visibilitychange')); });
    releaseOld();
    await viewer.getByRole('status').getByText('附件已不可访问，请返回原讨论核对。').waitFor();
    if (requests !== 2 || await viewer.locator('.filename').isVisible() || await viewer.locator('canvas').evaluate(c => c.width !== 0)) throw new Error('stale authorization was applied');
    await login(second, 'qiao.bei@outside.example');
    await viewer.getByRole('button', {name: '重试'}).click();
    await viewer.locator('.filename').waitFor({state: 'visible'});
    await viewer.route('**/pdf-preview/draft/' + id, route => route.abort(), {times: 1});
    await viewer.evaluate(() => { window.testVisibility = 'hidden'; document.dispatchEvent(new Event('visibilitychange')); window.testVisibility = 'visible'; document.dispatchEvent(new Event('visibilitychange')); });
    await viewer.getByRole('status').getByText('暂时无法核对附件权限，请重试。').waitFor();
    if (await viewer.locator('.filename').isVisible() || await viewer.locator('.controls').isVisible()) throw new Error('network failure exposed metadata');
    await viewer.getByRole('button', {name: '重试'}).click();
    await viewer.locator('.filename').waitFor({state: 'visible'});
    await viewer.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true})));
    if (await viewer.locator('.filename').isVisible() || await viewer.locator('canvas').evaluate(c => c.width !== 0)) throw new Error('pagehide did not clear content');
    await viewer.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true})));
    await viewer.locator('.filename').waitFor({state: 'visible'});
    let releaseFocus, sawFocus;
    const focusArrived = new Promise(resolve => {sawFocus = resolve;});
    const focusGate = new Promise(resolve => {releaseFocus = resolve;});
    await viewer.route('**/pdf-preview/draft/' + id, async route => {sawFocus(); await focusGate; await route.continue();}, {times: 1});
    await viewer.evaluate(() => window.dispatchEvent(new Event('focus')));
    await focusArrived;
    if (await viewer.locator('.filename').isVisible() || await viewer.locator('canvas').evaluate(c => c.width !== 0)) throw new Error('focus check exposed content');
    releaseFocus();
    await viewer.locator('.filename').waitFor({state: 'visible'});
    let timeoutMs = null;
    if (width === 390) {
      let releaseHang, sawHang;
      const hangArrived = new Promise(resolve => {sawHang = resolve;});
      const hangGate = new Promise(resolve => {releaseHang = resolve;});
      await viewer.route('**/pdf-preview/draft/' + id, async route => {
        sawHang();
        await hangGate;
        try { await route.continue(); } catch (_) { /* Timed out requests may already be aborted. */ }
      }, {times: 1});
      const start = Date.now();
      await viewer.evaluate(() => window.dispatchEvent(new Event('focus')));
      await hangArrived;
      await viewer.getByRole('status').getByText('暂时无法核对附件权限，请重试。').waitFor({timeout: 18000});
      timeoutMs = Date.now() - start;
      if (timeoutMs < 9000 || await viewer.locator('.filename').isVisible()) throw new Error('hung request timeout failed');
      releaseHang();
      await viewer.getByRole('button', {name: '重试'}).click();
      await viewer.locator('.filename').waitFor({state: 'visible'});
    }
    results.push({width, hidden: true, slowCheck: true, switchedDenied: true, ownerRecovery: true, staleResponse: true, networkRetry: true, pageCache: true, focus: true, timeoutMs});
    const auth = await context.request.post(base + '/api/v1/auth/login', {data: {email: 'qiao.bei@outside.example', password: 'fixture-password'}});
    const token = (await auth.json()).token;
    const removed = await context.request.delete(base + '/api/v1/me/file-drafts/' + id, {headers: {Authorization: 'Bearer ' + token}});
    if (removed.status() !== 200) throw new Error('isolated draft cleanup failed: ' + removed.status());
    await context.close();
  }
  return results;
}
