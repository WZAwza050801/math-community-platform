async page => {
  await page.goto('http://10.0.2.2:18933/login?next=%2Fdiscussions%2F102%2Freply');
  await page.locator('form[action="/login"] [name=email]').fill('lin.an@campus.example');
  await page.locator('form[action="/login"] [name=password]').fill('fixture-password');
  await page.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
  await page.waitForURL('**/discussions/102/reply');
  await page.goto('http://10.0.2.2:18933/discussions/102/reply?postNumber=3');
  const input = page.locator('textarea[name=sourceMarkdown]');
  await input.fill('中文数学推导 \\(x^2+1\\)');
  await input.click();
  await page.waitForFunction(() => window.visualViewport && window.visualViewport.height < window.innerHeight - 60, null, {timeout: 30000});
  return await page.evaluate(() => ({ua: navigator.userAgent, innerWidth, innerHeight,
    visualWidth: visualViewport.width, visualHeight: visualViewport.height,
    visualOffsetTop: visualViewport.offsetTop, active: document.activeElement.name,
    source: document.querySelector('textarea[name=sourceMarkdown]').value}));
}
