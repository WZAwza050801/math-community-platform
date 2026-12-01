async page => {
  await page.goto('http://10.0.2.2:18954/discussions/102?postNumber=12#post-12');
  await page.locator('#post-12 [data-pdf-post-body] a[href^="/pdf-preview/public/"]').click();
  await page.locator('[data-pdf-page]').getByText('第 1 / 1 页').waitFor({timeout: 30000});
  const center = await page.locator('canvas').evaluate(c => [...c.getContext('2d').getImageData(Math.floor(c.width/2), Math.floor(c.height/2), 1, 1).data]);
  if (center[2] < 80 || center[0] > 40 || center[1] > 40) throw new Error('large image missing');
  await page.screenshot({path: 'docs/worklog/l184/pdf-preview-android-large.png'});
  return {center, page: await page.locator('[data-pdf-page]').innerText()};
}
