const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

(async () => {
  const target = path.resolve(process.argv[2]);
  if (!target.startsWith(path.resolve(os.tmpdir()) + path.sep)) throw new Error('fixture must be under temp');
  const response = await fetch('http://127.0.0.1:18976/api/v1/discussions/102');
  if (!response.ok) throw new Error('isolated API unavailable');
  const data = await response.json();
  data.posts = data.posts.filter(post => post.sourceMarkdown.includes('列0LongHeaderABCDEFG')).slice(-1);
  if (data.posts.length !== 1 || !data.posts[0].blocks.some(block => block.table)) throw new Error('fixture missing');
  if (JSON.stringify(data.posts[0]).includes('TABLE-BROWSER-SECRET')) throw new Error('restricted data leaked');
  fs.writeFileSync(target, JSON.stringify(data), {flag: 'wx'});
  console.log(JSON.stringify({postNumber: data.posts[0].postNumber, guestLocked: true}));
})().catch(error => { console.error(error); process.exitCode = 1; });
