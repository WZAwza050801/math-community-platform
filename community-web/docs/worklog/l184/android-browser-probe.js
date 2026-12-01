async page => {
  await page.goto('http://10.0.2.2:18955/login?next=%2Fdiscussions%2F102%2Freply');
  await page.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
  await page.locator('form[action="/login"] [name=password]').fill('fixture-password');
  await page.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
  await page.waitForURL('**/discussions/102/reply');
  return {url: page.url(), viewport: await page.evaluate(() => [innerWidth, innerHeight]), touch: await page.evaluate(() => navigator.maxTouchPoints)};
}
