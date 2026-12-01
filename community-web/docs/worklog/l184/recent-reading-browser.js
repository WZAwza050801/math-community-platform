async page => {
  const base = 'http://127.0.0.1:18998', results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}});
    const reader = await context.newPage(), otherTab = await context.newPage();
    async function login(p, email, next) {
      await p.goto(base + '/login?next=' + encodeURIComponent(next));
      await p.locator('[name=email]').fill(email);
      await p.locator('[name=password]').fill('fixture-password');
      await p.locator('form[action="/login"] button[type="submit"]').click();
    }
    await login(reader, 'qiao.bei@outside.example', '/discussions/102?postNumber=3');
    await reader.waitForFunction(() => !!sessionStorage.getItem('community:recent:v1:qiao-bei'));
    const stored = await reader.evaluate(() => JSON.parse(sessionStorage.getItem('community:recent:v1:qiao-bei')));
    if (stored.length !== 1 || Object.keys(stored[0]).sort().join(',') !== 'postNumber,topicId,viewedAt' ||
        stored[0].topicId !== 102 || stored[0].postNumber !== 3) throw new Error('storage contents');
    await reader.goto(base + '/account');
    await reader.locator('[data-recent-list] a[href="/discussions/102?postNumber=3#post-3"]').waitFor();
    await reader.reload();
    await reader.locator('[data-recent-list] a').waitFor();
    await reader.screenshot({path: `docs/worklog/l184/recent-reading-${width}.png`, fullPage: true});
    await otherTab.goto(base + '/account');
    await otherTab.getByRole('status').filter({hasText: '当前会话还没有阅读记录'}).waitFor();

    const staffContext = await page.context().browser().newContext({viewport: {width, height: 844}});
    const staff = await staffContext.newPage();
    await login(staff, 's1@campus.example', '/discussions/102?postNumber=3');
    const post = staff.locator('#post-3');
    await post.getByText('站务处理此楼').click();
    await post.locator('textarea[name=reason]').fill('隔离阅读记录撤下测试');
    await post.getByRole('button', {name: '撤下此楼'}).click();
    await reader.reload();
    await reader.getByRole('status').filter({hasText: '没有可见的公开楼层'}).waitFor();
    if (await reader.locator('[data-recent-list] a').count()) throw new Error('withdrawn floor leaked');
    const restore = staff.getByRole('heading', {name: '第 3 楼', exact: true}).locator('..');
    await restore.locator('textarea[name=reason]').fill('隔离阅读记录恢复测试');
    await restore.getByRole('button', {name: '恢复此楼'}).click();
    await reader.reload();
    await reader.locator('[data-recent-list] a').waitFor();

    await otherTab.getByRole('button', {name: '退出这一台设备'}).click();
    await login(otherTab, 'lin.an@campus.example', '/account');
    await reader.waitForFunction(() => {
      const status = document.querySelector('[data-recent-status]');
      return status && /账号已变化|登录已失效/.test(status.textContent);
    });
    if (await reader.locator('[data-recent-list] a').count()) throw new Error('old account history leaked after switch');
    await otherTab.getByRole('button', {name: '退出这一台设备'}).click();
    await login(reader, 'qiao.bei@outside.example', '/account');
    await reader.route('**/api/v1/me/recent-reading/resolve', route => route.abort());
    await reader.reload();
    await reader.getByRole('status').filter({hasText: '暂时无法核对记录'}).waitFor();
    await reader.getByRole('button', {name: '清空最近阅读'}).click();
    await reader.getByRole('status').filter({hasText: '当前会话还没有阅读记录'}).waitFor();
    const cap = await context.newPage();
    await cap.goto(base + '/');
    await cap.evaluate(() => sessionStorage.setItem('community:recent:v1:qiao-bei', JSON.stringify(
      Array.from({length: 60}, (_, i) => ({topicId: i + 1, postNumber: 1, viewedAt: Date.now(), source: 'discard'})))));
    await cap.goto(base + '/discussions/102?postNumber=3');
    const capped = await cap.evaluate(() => JSON.parse(sessionStorage.getItem('community:recent:v1:qiao-bei')));
    if (capped.length !== 50 || capped.some(item => 'source' in item)) throw new Error('storage cap or fields');
    await cap.locator('#post-4').scrollIntoViewIfNeeded();
    await cap.mouse.wheel(0, 30);
    await cap.waitForFunction(() => {
      const first = JSON.parse(sessionStorage.getItem('community:recent:v1:qiao-bei'))[0];
      return first && first.topicId === 102 && first.postNumber === 4;
    });
    const blockedContext = await page.context().browser().newContext({viewport: {width, height: 844}});
    await blockedContext.addInitScript(() => Object.defineProperty(window, 'sessionStorage', {get() { throw new Error('blocked'); }}));
    const blocked = await blockedContext.newPage();
    await login(blocked, 'qiao.bei@outside.example', '/account');
    await blocked.getByRole('status').filter({hasText: '浏览器会话存储不可用'}).waitFor();
    await blockedContext.close();
    results.push({width, storage: 'ids and time only, capped 50', scrollFloor: 4, separateTab: 'empty', withdrawal: 'hidden and restored', accountSwitch: 'cleared', offlineClear: 'ok', storageBlocked: 'explained'});
    await context.close();
    await staffContext.close();
  }
  return results;
}
