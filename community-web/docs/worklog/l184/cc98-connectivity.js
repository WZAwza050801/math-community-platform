async page => {
  const result = [];
  for (const url of ['https://example.com/', 'https://www.cc98.org/']) {
    const failures = [];
    const listener = request => { if (request.isNavigationRequest()) failures.push(request.failure()?.errorText || 'failed'); };
    page.on('requestfailed', listener);
    try {
      const response = await page.goto(url, {waitUntil: 'domcontentloaded', timeout: 12000});
      result.push({url, status: response?.status(), title: await page.title(), failures});
    } catch (error) {
      result.push({url, error: String(error.message).split('\n')[0], failures});
    } finally { page.off('requestfailed', listener); }
  }
  return result;
}
