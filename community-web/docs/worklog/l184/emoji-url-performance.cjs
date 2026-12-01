const {performance} = require('node:perf_hooks');
function original(text) {
  return /https?:\/\/[^\s<>，。！？；：、（）【】《》「」『』“”‘’]*$/i.test(text);
}
function bounded(text) {
  let start = text.length;
  while (start > 0 && !/[\s<>，。！？；：、（）【】《》「」『』“”‘’]/.test(text[start - 1])) start--;
  return /https?:\/\//i.test(text.slice(start));
}
for (const sample of ['https://a'.repeat(1000) + ' ', 'https://a'.repeat(3000) + ' ',
                      'https://a'.repeat(5500) + ' ', 'https://a'.repeat(5500),
                      '中文，https://example.org/a', '中文，普通文本']) {
  let started = performance.now();
  const previous = original(sample), previousMs = performance.now() - started;
  started = performance.now();
  const current = bounded(sample), currentMs = performance.now() - started;
  if (previous !== current) throw new Error('URL boundary results differ');
  console.log(JSON.stringify({characters: sample.length, result: current, previousMs, currentMs}));
}
