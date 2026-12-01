async page => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('http://127.0.0.1:18997/login?next=%2Faccount%2Fnotifications');
  await page.locator('form[action="/login"] [name=email]').fill('lin.an@campus.example');
  await page.locator('form[action="/login"] [name=password]').fill('fixture-password');
  await page.locator('form[action="/login"] button').click();
  if (await page.locator('form[action="/account/notifications/legacy-pending-fixture/read"]').count()) {
    throw new Error('legacy pending notice is visible');
  }
  return { pendingLegacyVisible: false };
}
