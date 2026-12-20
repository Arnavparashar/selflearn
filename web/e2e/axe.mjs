// Run axe-core (WCAG 2 A and AA rules) on every screen at both viewport sizes.
//   node e2e/axe.mjs [baseUrl]
import { readFileSync } from 'node:fs';
import { chromium } from 'playwright';

const base = process.argv[2] ?? 'http://localhost:5173/';
const axeSource = readFileSync('node_modules/axe-core/axe.min.js', 'utf8');

const index = JSON.parse(readFileSync('public/data/index.json', 'utf8'));
const batches = [...index.batches].sort((a, b) => a.started_at.localeCompare(b.started_at));
const latest = batches[batches.length - 1].name;
const runs = index.runs.filter((r) => r.is_latest && r.batch === latest);
const failed = runs
  .filter((r) => r.outcome === 'wrong_result')
  .sort((a, b) => b.steps - a.steps)[0];

const screens = [
  ['overview', '/'],
  ['runs', '/runs'],
  ['trace', `/runs/${failed.run_id}`],
  ['evals', '/evals'],
  ['datasets', '/datasets'],
];
const sizes = [
  ['1440', { width: 1440, height: 900 }],
  ['390', { width: 390, height: 844 }],
];

const browser = await chromium.launch({ channel: 'chrome' });
let total = 0;
for (const [sizeName, viewport] of sizes) {
  const page = await (await browser.newContext({ viewport })).newPage();
  for (const [name, route] of screens) {
    await page.goto(`${base}#${route}`);
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1200);
    await page.evaluate(axeSource);
    const result = await page.evaluate(() =>
      // eslint-disable-next-line no-undef
      axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa'] } }),
    );
    total += result.violations.length;
    console.log(`${name}-${sizeName}: ${result.violations.length} violation(s)`);
    for (const v of result.violations) {
      console.log(`  [${v.impact}] ${v.id}: ${v.help} (${v.nodes.length} node(s))`);
      for (const n of v.nodes.slice(0, 3))
        console.log(`    ${n.target.join(' ')}  ${n.failureSummary?.split('\n')[1] ?? ''}`);
    }
  }
}
await browser.close();
console.log(total === 0 ? 'axe: no violations' : `axe: ${total} violation(s)`);
