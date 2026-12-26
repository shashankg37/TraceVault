import { cp, mkdir, readFile, writeFile } from 'node:fs/promises';
await mkdir('dist/assets', { recursive: true });
for (const file of ['index.html', 'styles.css', 'app.js']) {
  const content = await readFile(file, 'utf8');
  await writeFile(`dist/${file}`, content);
}
await cp('assets', 'dist/assets', { recursive: true });
console.log('Built TraceVault static Space in dist/');
