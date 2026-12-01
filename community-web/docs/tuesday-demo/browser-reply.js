async page => {
  const base = 'https://127.0.0.1:18965', results = [];
  for (const width of [1100, 390]) {
    const marker = `浏览器演示引用 ${width}`;
    await page.setViewportSize({width, height: 844});
    await page.goto(`${base}/discussions/2`);
    await page.locator('#post-1').getByRole('link', {name: '引用此楼'}).click();
    await page.getByRole('heading', {name: '引用第 1 楼'}).waitFor();
    await page.locator('textarea[name=sourceMarkdown]').fill(`${marker}：进一步核对原问题中的条件。`);
    await page.getByRole('button', {name: '发表引用'}).click();
    await page.waitForURL('**/account/posts**');
    const section = page.locator('section').filter({hasText: marker});
    await section.getByText('待审', {exact: false}).waitFor();
    await page.screenshot({path: `docs/tuesday-demo/reply-pending-${width}.png`});
    results.push({width, pending: true});
  }
  return results;
}
