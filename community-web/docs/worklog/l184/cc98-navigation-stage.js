async page => {
  const events = [];
  page.on('response', response => {
    if (response.request().isNavigationRequest()) events.push({url: response.url(), status: response.status()});
  });
  try {
    const response = await page.goto('https://www.cc98.org/', {waitUntil: 'commit', timeout: 12000});
    await page.waitForTimeout(3000);
    return {status: response?.status(), events, page: await page.evaluate(() => ({
      url: location.href, readyState: document.readyState, title: document.title,
      textLength: document.body?.innerText.length || 0,
      textareas: document.querySelectorAll('textarea').length
    }))};
  } catch (error) { return {error: String(error.message).split('\n')[0], events}; }
}
