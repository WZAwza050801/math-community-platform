async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18934';
  const context = await browser.newContext({viewport: {width: 320, height: 568}});
  const p = await context.newPage();
  await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
  await p.locator('form[action="/login"] [name=email]').fill('lin.an@campus.example');
  await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
  await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
  await p.waitForURL('**/discussions/102/reply');
  let release, started;
  const hold = new Promise(resolve => { release = resolve; });
  const received = new Promise(resolve => { started = resolve; });
  await p.route('**/api/v1/content/preview', async route => { started(); await hold; await route.continue(); });
  const input = p.locator('textarea[name=sourceMarkdown]');
  await input.fill('慢请求时用户继续浏览 \\(x+1\\)');
  await p.locator('[data-preview-toggle]').press('Enter');
  await received;
  await p.getByText('正在生成预览…').waitFor();
  await p.evaluate(() => {
    // Extra page length prevents the browser from clamping scroll after the source box is hidden.
    document.documentElement.style.overflowAnchor = 'none';
    const spacer = document.createElement('div');
    spacer.style.height = '1200px';
    document.body.append(spacer);
    const toggle = document.querySelector('[data-preview-toggle]');
    window.scrollTo(0, window.scrollY + toggle.getBoundingClientRect().top + 250);
  });
  const before = await p.evaluate(() => window.scrollY);
  const buttonOffscreen = await p.locator('[data-preview-toggle]').evaluate(el => el.getBoundingClientRect().bottom <= 0);
  if (!buttonOffscreen) throw new Error('test did not scroll away from toggle');
  release();
  await p.locator('[data-preview-output]').waitFor({state: 'visible'});
  const after = await p.evaluate(() => window.scrollY);
  if (Math.abs(before - after) > 2) throw new Error(`late preview moved reader: ${before} -> ${after}`);
  await p.locator('[data-preview-toggle]').press('Enter');
  if (await input.inputValue() !== '慢请求时用户继续浏览 \\(x+1\\)') throw new Error('source lost');
  await context.close();
  return {slowResponseDidNotPullReaderBack: true, before, after, sourceRestored: true};
}
