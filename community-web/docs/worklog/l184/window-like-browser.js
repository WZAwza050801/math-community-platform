async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const browser = page.context().browser();
  const aContext = await browser.newContext({ viewport: { width: 1100, height: 844 } });
  const bContext = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false });
  const guestContext = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false });
  const a = await aContext.newPage(), b = await bContext.newPage(), guest = await guestContext.newPage();
  async function login(current, email) {
    await current.goto('http://127.0.0.1:18984/login');
    await current.getByLabel('邮箱').fill(email);
    await current.getByLabel('密码').fill('fixture-password');
    await current.getByRole('button', { name: '登录' }).click();
    await current.goto('http://127.0.0.1:18984/discussions/102?postNumber=70#post-70');
  }
  const floor = current => current.locator('#post-70');
  const action = (current, name) => floor(current).getByRole('button', { name, exact: true }).click();
  await login(a, 'lin.an@campus.example');
  await login(b, 'qiao.bei@outside.example');
  await action(a, '取消赞同');
  await action(b, '取消赞同');
  await guest.goto('http://127.0.0.1:18984/discussions/102?postNumber=70#post-70');
  assert((await floor(guest).innerText()).includes('登录后可以赞同'), 'guest state');
  assert(await floor(guest).getByRole('button', { name: '赞同这一楼' }).count() === 0, 'guest action');
  await action(a, '赞同这一楼');
  await action(a, '赞同这一楼');
  assert(await a.locator('.floor').count() === 20 && a.url().includes('postNumber=70'), 'like did not return to target window');
  assert((await floor(a).innerText()).includes('赞同 1') && (await floor(a).innerText()).includes('你已赞同这一楼'), 'first actor idempotency');
  await b.reload();
  assert((await floor(b).innerText()).includes('赞同 1') && (await floor(b).innerText()).includes('你尚未赞同这一楼'), 'independent author status');
  await action(b, '赞同这一楼');
  assert((await floor(b).innerText()).includes('赞同 2') && (await floor(b).innerText()).includes('你已赞同这一楼'), 'second actor status');
  await b.screenshot({ path: 'docs/worklog/l184/window-like-390.png' });
  await a.reload();
  assert((await floor(a).innerText()).includes('赞同 2') && (await floor(a).innerText()).includes('你已赞同这一楼'), 'refreshed count');
  await aContext.close();
  await bContext.close();
  await guestContext.close();
  return { desktop: 1100, mobile: 390, mobileJavaScript: false, guest: 'read-only', finalCount: 2, repeatCount: 1 };
}
