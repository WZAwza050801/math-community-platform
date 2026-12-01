async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18947';
  const sample = 'C:/Users/31168/AppData/Local/Temp/community-l184-avatar-sample.png';
  const invalid = 'C:/Users/31168/AppData/Local/Temp/community-l184-avatar-invalid.png';
  const oriented = 'C:/Users/31168/AppData/Local/Temp/community-l184-avatar-orientation.png';
  const assert = (v, m) => { if (!v) throw new Error(m); }, results = [];
  async function login(p, email, next) {
    await p.goto(base + '/login?next=' + encodeURIComponent(next));
    await p.locator('[name=email]').fill(email);
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + next), p.locator('form[action="/login"] button').click()]);
  }
  for (const width of [1100, 390]) {
    const c = await browser.newContext({viewport: {width, height: 844}});
    const guestContext = await browser.newContext({viewport: {width, height: 844}});
    const p = await c.newPage(), guest = await guestContext.newPage();
    await login(p, 'qiao.bei@outside.example', '/account/profile');
    await Promise.all([p.waitForURL(base + '/account/avatar'), p.getByRole('link', {name: '设置头像'}).click()]);
    await p.locator('[data-private-owner]').waitFor();
    const initialVersion = Number(await p.locator('form[data-avatar-form] [name=expectedVersion]').inputValue());
    await p.locator('input[type=file]').setInputFiles(sample);
    const canvas = p.locator('[data-avatar-preview]');
    await canvas.waitFor();
    const slider = p.locator('[name=cropX]');
    await slider.focus();
    await p.keyboard.press('End');
    const color = await canvas.evaluate(el => Array.from(el.getContext('2d').getImageData(128, 128, 1, 1).data));
    assert(color[2] > color[0], 'right crop did not preview blue half');
    await p.screenshot({path: `docs/worklog/l184/avatar-editor-${browser.browserType().name()}-${width}.png`, fullPage: true});
    let uploads = 0;
    await p.route('**/account/avatar', async route => {
      if (route.request().method() === 'POST') { uploads++; await new Promise(resolve => setTimeout(resolve, 600)); }
      await route.continue();
    }, {times: 1});
    const save = p.getByRole('button', {name: '保存头像'});
    let submitted;
    await p.exposeFunction('recordAvatarSubmission', value => { submitted = value; });
    await p.evaluate(() => document.querySelector('[data-avatar-form]').addEventListener('submit', () => {
      window.recordAvatarSubmission({disabled: document.querySelector('[data-avatar-form] button[type="submit"]').disabled,
        text: document.querySelector('[data-avatar-status]').textContent});
    }));
    await save.click();
    await p.waitForURL(base + '/account/avatar?saved=1');
    assert(submitted && submitted.disabled && submitted.text === '正在处理头像…', 'upload had no pending feedback');
    assert(uploads === 1, 'unexpected duplicate upload');
    await p.getByText('头像已更新。').waitFor();
    assert(Number(await p.locator('form[data-avatar-form] [name=expectedVersion]').inputValue()) === initialVersion + 1, 'version not advanced');
    const image = await guest.request.get(base + '/users/qiao-bei/avatar.png');
    assert(image.status() === 200 && image.headers()['content-type'] === 'image/png', 'public image unavailable');
    await guest.goto(base + '/users/qiao-bei');
    const display = guest.locator('.public-profile__avatar');
    assert(await display.locator('object').count() === 1, 'public profile did not show image');
    await display.screenshot({path: `docs/worklog/l184/avatar-public-${browser.browserType().name()}-${width}.png`});
    const missing = guest.waitForResponse(response => response.url().includes('/users/nonexistent/avatar.png'));
    await display.locator('object').evaluate(element => { element.data = '/users/nonexistent/avatar.png'; });
    assert((await missing).status() === 404, 'fallback sample was not a real 404');
    await guest.locator('.public-profile__avatar').screenshot({path: `docs/worklog/l184/avatar-fallback-${browser.browserType().name()}-${width}.png`});
    assert((await guest.locator('.public-profile__avatar').innerText()).trim().length > 0, 'fallback text absent');
    const other = await c.newPage();
    await login(other, 'lin.an@campus.example', '/account');
    await p.bringToFront();
    await p.getByText('当前账号已变化，请重新打开头像设置。').waitFor();
    assert(await p.locator('[data-private-owner]').isHidden(), 'old avatar controls remained visible after switching');
    await login(other, 'qiao.bei@outside.example', '/account');
    await p.bringToFront();
    await Promise.all([p.waitForURL(base + '/account/avatar'), p.getByRole('link', {name: '重新打开头像设置'}).click()]);
    await p.locator('[data-private-owner]').waitFor();
    await Promise.all([p.waitForURL(base + '/account/avatar?saved=1'), p.getByRole('button', {name: '恢复默认头像'}).click()]);
    assert((await guest.request.get(base + '/users/qiao-bei/avatar.png')).status() === 404, 'removed avatar readable');
    await guest.goto(base + '/users/qiao-bei');
    assert(await guest.locator('.public-profile__avatar object').count() === 0, 'default avatar missing');
    await p.locator('input[type=file]').setInputFiles(invalid);
    for (const [name, value] of [['cropX', '800'], ['cropY', '200'], ['zoom', '225']]) {
      await p.locator(`[name=${name}]`).evaluate((element, next) => {
        element.value = next;
        element.dispatchEvent(new Event('input', {bubbles: true}));
      }, value);
    }
    const invalidResponse = p.waitForResponse(response => response.request().method() === 'POST' && response.url() === base + '/account/avatar');
    await p.getByRole('button', {name: '保存头像'}).click();
    assert((await invalidResponse).status() === 422, 'invalid file not rejected');
    assert(await p.locator('[name=cropX]').inputValue() === '800' && await p.locator('[name=cropY]').inputValue() === '200' &&
      await p.locator('[name=zoom]').inputValue() === '225', 'crop settings lost after failure');
    await p.locator('input[type=file]').setInputFiles(sample);
    await Promise.all([p.waitForURL(base + '/account/avatar?saved=1'), p.getByRole('button', {name: '保存头像'}).click()]);
    await Promise.all([p.waitForURL(base + '/account/avatar?saved=1'), p.getByRole('button', {name: '恢复默认头像'}).click()]);
    await p.locator('input[type=file]').setInputFiles(oriented);
    await p.locator('[data-avatar-preview]').waitFor();
    for (const [name, value] of [['cropX', '0'], ['cropY', '1000'], ['zoom', '100']]) {
      await p.locator(`[name=${name}]`).evaluate((element, next) => {
        element.value = next;
        element.dispatchEvent(new Event('input', {bubbles: true}));
      }, value);
    }
    const previewPixel = await p.locator('[data-avatar-preview]').evaluate(el => Array.from(el.getContext('2d').getImageData(128, 128, 1, 1).data));
    assert(previewPixel[2] > previewPixel[0], 'oriented preview crop incorrect');
    await Promise.all([p.waitForURL(base + '/account/avatar?saved=1'), p.getByRole('button', {name: '保存头像'}).click()]);
    const finalPixel = await guest.evaluate(async () => {
      const img = new Image();
      img.src = '/users/qiao-bei/avatar.png';
      await img.decode();
      const canvas = document.createElement('canvas');
      canvas.width = canvas.height = 1;
      canvas.getContext('2d').drawImage(img, 128, 128, 1, 1, 0, 0, 1, 1);
      return Array.from(canvas.getContext('2d').getImageData(0, 0, 1, 1).data);
    });
    assert(finalPixel[2] > finalPixel[0], 'oriented saved crop differs from preview');
    await Promise.all([p.waitForURL(base + '/account/avatar?saved=1'), p.getByRole('button', {name: '恢复默认头像'}).click()]);
    results.push({width, keyboardCrop: true, publicRead: true, fallback: true, accountSwitch: true, removal: true, failureRecovery: true, orientation: true});
    await guestContext.close();
    await c.close();
  }
  const noJs = await browser.newContext({viewport: {width: 390, height: 844}, javaScriptEnabled: false});
  const p = await noJs.newPage();
  await login(p, 'qiao.bei@outside.example', '/account/avatar');
  await p.locator('input[type=file]').setInputFiles(sample);
  await Promise.all([p.waitForURL(base + '/account/avatar?saved=1'), p.getByRole('button', {name: '保存头像'}).click()]);
  assert((await p.request.get(base + '/users/qiao-bei/avatar.png')).status() === 200, 'no-JS upload failed');
  await Promise.all([p.waitForURL(base + '/account/avatar?saved=1'), p.getByRole('button', {name: '恢复默认头像'}).click()]);
  await noJs.close();
  return results;
}
