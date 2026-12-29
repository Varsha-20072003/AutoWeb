import { Browser, collect, writeData } from '../autoweb/index.mjs';
const [, , url, browser = 'edge'] = process.argv;
if (!url) throw Error('Provide the report URL');
const session = await Browser.launch({ browser, origins:[new URL(url).origin], profile:'reports' });
try {
  const page = await session.newPage();
  await page.goto(url);
  await page.waitFor('table', { timeout:60000 });
  const rows = await collect(page.table('table'), { next:page.text('Next'), limit:10 });
  await writeData('report.json', rows);
  console.log('Saved', rows.length, 'rows');
} finally {
  await session.close();
}
