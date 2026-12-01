async page => {
  await page.goto('http://10.0.2.2:18955/discussions/102?postNumber=18#post-18');
  const floor = page.locator('#post-18');
  const link = floor.locator('[data-pdf-post-body] a[href^="/pdf-preview/public/"]');
  await link.click();
  await page.locator('[data-pdf-page]').getByText('第 1 / 3 页').waitFor({timeout: 30000});
  await page.getByRole('button', {name: '下一页'}).click();
  await page.locator('[data-pdf-page]').getByText('第 2 / 3 页').waitFor();
  await page.getByRole('button', {name: '放大页面'}).click();
  await page.locator('[data-pdf-zoom]').getByText('125%').waitFor();
  const dimensions = await page.locator('canvas').evaluate(c => [c.width, c.height]);
  await page.screenshot({path: 'docs/worklog/l184/pdf-preview-android-multipage.png'});
  return {page: await page.locator('[data-pdf-page]').innerText(), zoom: await page.locator('[data-pdf-zoom]').innerText(), dimensions, download: await page.getByRole('link', {name: '下载原文件'}).getAttribute('href')};
}
