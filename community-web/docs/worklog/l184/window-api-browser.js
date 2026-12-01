async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const result = [];
  for (const width of [1100, 390]) {
    await page.setViewportSize({ width, height: 844 });
    const response = await page.goto('http://127.0.0.1:18984/api/v1/discussions/102/post-window?postNumber=70', { waitUntil: 'load' });
    const text = await page.locator('body').innerText();
    const data = JSON.parse(text);
    assert(response.status() === 200 && data.posts.length === 20 && data.posts.some(post => post.postNumber === 70), 'target window');
    assert(!text.includes('合成的受限正文') && !text.includes('撤回的合成正文不可公开'), 'private body');
    result.push({ width, floors: data.posts.length, bytes: Buffer.byteLength(text),
      first: data.posts[0].postNumber, last: data.posts[data.posts.length - 1].postNumber });
    if (width === 390) await page.screenshot({ path: 'docs/worklog/l184/window-api-mobile.png' });
    await page.goto('about:blank');
  }
  return result;
}
