async page => {
  const base = 'https://127.0.0.1:18965';
  await page.setViewportSize({width: 390, height: 844});
  const result = {};
  for (const [name, path] of [['problem', '/problems/op-2026-001622'], ['discussion', '/discussions/2'],
                              ['review', '/internal/editorial/op-2026-001622']]) {
    await page.goto(base + path);
    await page.locator('main').waitFor();
    const dimensions = await page.evaluate(() => ({viewport: document.documentElement.clientWidth,
      document: document.documentElement.scrollWidth}));
    result[name] = dimensions;
    if (dimensions.document > dimensions.viewport) throw new Error(`${name} 页面横向溢出`);
    await page.screenshot({path: `docs/tuesday-demo/${name}-mobile.png`});
  }
  return result;
}
