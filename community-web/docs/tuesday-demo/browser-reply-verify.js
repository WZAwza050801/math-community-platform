async page => {
  const base = 'https://127.0.0.1:18965', results = [];
  for (const [width, floor] of [[1100, 3], [390, 4]]) {
    await page.setViewportSize({width, height: 844});
    await page.goto(`${base}/discussions/2?postNumber=${floor}#post-${floor}`);
    const post = page.locator(`#post-${floor}`);
    await post.getByText(`浏览器演示引用 ${width}`, {exact: false}).waitFor();
    const original = post.locator('a[href="/discussions/2?postNumber=1#post-1"]');
    await original.waitFor();
    await page.screenshot({path: `docs/tuesday-demo/reply-approved-${width}.png`});
    await original.click();
    await page.locator('#post-1').waitFor();
    await page.goto(base + '/account/notifications');
    await page.getByText('你的回复已通过审核。', {exact: false}).first().waitFor();
    await page.goto(base + '/account/bookmarks');
    await page.getByRole('link', {name: '演示 · K3 曲面的一个子问题（复验）'}).first().waitFor();
    await page.goto(base + '/account/following');
    await page.getByRole('link', {name: '演示 · K3 曲面的一个子问题（复验）'}).first().waitFor();
    results.push({width, floor, originalFloor: 1, reviewNotice: true, bookmark: true, following: true});
  }
  return results;
}
