async page => {
  const results = [];
  const browser = page.context().browser().browserType().name();
  for (const width of [1100, 390]) {
    await page.setViewportSize({width, height: 844});
    await page.goto('https://127.0.0.1:18965/account');
    await page.getByRole('link', {name: '导出本人数据'}).click();
    await page.getByText('附件文件、浏览器草稿', {exact: false}).waitFor();
    const dimensions = await page.evaluate(() => ({viewport: document.documentElement.clientWidth,
      document: document.documentElement.scrollWidth}));
    if (dimensions.document > dimensions.viewport) throw new Error('导出页横向溢出');
    await page.screenshot({path: `docs/worklog/l184/account-export-${browser}-${width}.png`});
    const [download] = await Promise.all([page.waitForEvent('download'),
      page.getByRole('button', {name: '下载当前账号的数据'}).click()]);
    if (download.suggestedFilename() !== 'community-data.json' || await download.failure())
      throw new Error('下载失败');
    results.push({width, filename: download.suggestedFilename(), documentWidth: dimensions.document});
    await download.delete();
  }
  return results;
}
