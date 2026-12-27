import {mkdir, readFile, readdir, writeFile} from 'node:fs/promises';
import {dirname, join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {build} from 'esbuild';

const here = dirname(fileURLToPath(import.meta.url));
const output = join(here, '../../site_app/static/vendor/codemirror');
await mkdir(output, {recursive: true});
const result = await build({
  absWorkingDir: here,
  entryPoints: ['index.js'],
  outfile: join(output, 'codemirror.js'),
  bundle: true,
  minify: true,
  metafile: true,
  format: 'iife',
  globalName: 'CommunityCodeMirror',
  target: 'es2020',
});

const worker = await build({
  absWorkingDir: here,
  entryPoints: ['worker.js'],
  outfile: join(output, 'analysis-worker.js'),
  bundle: true,
  minify: true,
  metafile: true,
  format: 'iife',
  target: 'es2020',
});

const names = new Set();
for (const path of Object.keys({...result.metafile.inputs, ...worker.metafile.inputs})) {
  const dependency = /^node_modules\/((?:@[^/]+\/)?[^/]+)\//.exec(path);
  if (dependency) names.add(dependency[1]);
}
const notices = [];
for (const name of [...names].sort()) {
  const directory = join(here, 'node_modules', name);
  const metadata = JSON.parse(await readFile(join(directory, 'package.json'), 'utf8'));
  const files = (await readdir(directory)).filter(file => /^(licen[cs]e|notice)(\.|$)/i.test(file)).sort();
  if (!files.length) throw new Error(`Missing license text for ${name}`);
  notices.push(`${name} ${metadata.version} — ${metadata.license}`);
  for (const file of files) notices.push((await readFile(join(directory, file), 'utf8')).replace(/\r\n/g, '\n').trimEnd());
}
await writeFile(join(output, 'LICENSES.txt'), notices.join('\n\n') + '\n');
