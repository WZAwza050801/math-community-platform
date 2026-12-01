async page => {
  const base = 'https://127.0.0.1:18965', uid = 'op-2026-001622';
  await page.goto(base + '/internal/problem-index');
  await page.locator('form.research-filters input[name=q]').fill(uid);
  await Promise.all([page.waitForURL('**/internal/problem-index?*'), page.getByRole('button', {name: '查找问题'}).click()]);
  const link = page.locator(`a[href="/problems/${uid}"]`);
  await link.waitFor();
  await link.click();
  const problemText = await page.locator('main').innerText();
  const editorial = page.locator(`a[href="/internal/editorial/${uid}"]`);
  const discuss = page.locator(`a[href="/internal/problems/${uid}/discuss"]`);
  if (!(await editorial.count()) || !(await discuss.count())) throw new Error('研究页缺少审校或讨论入口');
  await page.screenshot({path: 'docs/tuesday-demo/research-desktop.png'});
  await editorial.first().click();
  await page.locator('#review-body').fill('自动演示记录：此意见只验证版本绑定流程，不代表数学审核。');
  await page.locator('form[data-review-draft] button[type=submit]').click();
  await page.getByText('自动演示记录：此意见只验证版本绑定流程，不代表数学审核。').waitFor();
  await page.screenshot({path: 'docs/tuesday-demo/review-desktop.png'});
  return {uid, title: await page.locator('h1').innerText(), reviewSubmitted: true,
          hasSourceInformation: /来源|论文/.test(problemText)};
}
