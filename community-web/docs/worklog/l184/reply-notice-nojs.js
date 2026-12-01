async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18925';
  const context = await browser.newContext({viewport: {width: 390, height: 844}, javaScriptEnabled: false});
  const p = await context.newPage();
  await p.goto(base + '/login?next=/account/notifications');
  await p.locator('[name=email]').fill('qiao.bei@outside.example');
  await p.locator('[name=password]').fill('fixture-password');
  await Promise.all([p.waitForURL(base + '/account/notifications'), p.locator('form[action="/login"] button').click()]);
  const unread = p.locator('section').filter({hasText: '你的回复已通过审核。'}).filter({has: p.locator('form[data-notification-read]')}).first();
  await Promise.all([p.waitForURL(base + '/account/posts#my-replies'), unread.getByRole('button', {name: '标为已读并打开'}).click()]);
  const box = await p.locator('#my-replies').boundingBox();
  if (!box || box.y + box.height <= 0 || box.y >= 844) throw new Error('no-JS heading outside viewport');
  await context.close();
  return {markedRead: true, headingY: box.y};
}
