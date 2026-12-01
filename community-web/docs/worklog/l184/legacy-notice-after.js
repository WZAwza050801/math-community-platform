async page => {
  await page.reload();
  const legacy = page.locator('form[action="/account/notifications/legacy-pending-fixture/read"]');
  if (await legacy.count() !== 1) throw new Error('published legacy notice missing');
  const section = legacy.locator('..');
  if (await section.getByRole('link', { name: '打开第 101 楼' }).count() !== 1) throw new Error('floor link missing');
  await legacy.scrollIntoViewIfNeeded();
  await page.screenshot({ path: 'docs/worklog/l184/legacy-notice-published-390.png' });
  return { simulatedPublicationVisible: true, legacyIdPreserved: true };
}
