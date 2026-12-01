async page => {
  const base = 'https://127.0.0.1:18965';
  await page.goto(base + '/account/notifications');
  const notice = page.locator('section').filter({hasText: '你的回复已通过审核。'}).filter({has: page.locator('form[data-notification-read]')}).first();
  await notice.getByRole('button', {name: '标为已读并打开'}).click();
  await page.waitForURL('**/account/posts#my-replies');
  const own = page.locator('section').filter({hasText: '浏览器演示引用 390'});
  await own.getByText('已公开', {exact: false}).waitFor();
  await own.getByRole('link', {name: '查看楼层'}).click();
  await page.locator('#post-4').getByText('浏览器演示引用 390', {exact: false}).waitFor();
  return {reviewNoticeToOwnPosts: true, openedFloor: 4};
}
