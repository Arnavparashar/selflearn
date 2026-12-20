// Capture screenshots of every screen for the design review.
//   node e2e/shots.mjs <outDir> [baseUrl]
// Uses the system Chrome, so no browser download is needed.
import { readFileSync, mkdirSync } from 'node:fs';
import { chromium } from 'playwright';

const outDir = process.argv[2] ?? 'test-results/shots';
const base = process.argv[3] ?? 'http://localhost:5173/';
mkdirSync(outDir, { recursive: true });

const index = JSON.parse(readFileSync('public/data/index.json', 'utf8'));
const batches = [...index.batches].sort((a, b) => a.started_at.localeCompare(b.started_at));
const latest = batches[batches.length - 1].name;
const runs = index.runs.filter((r) => r.is_latest && r.batch === latest);
const passed = runs.filter((r) => r.passed).sort((a, b) => b.steps - a.steps)[0];
const failed = runs
  .filter((r) => r.outcome === 'wrong_result')
  .sort((a, b) => b.steps - a.steps)[0];

const screens = [
  ['overview', '/'],
  ['runs', '/runs'],
  ['trace-passed', `/runs/${passed.run_id}`],
  ['trace-failed', `/runs/${failed.run_id}`],
  ['evals', '/evals'],
  ['datasets', '/datasets'],
];
const sizes = [
  ['1440', { width: 1440, height: 900 }],
  ['390', { width: 390, height: 844 }],
];

const browser = await chromium.launch({ channel: 'chrome' });
let problems = 0;
for (const [sizeName, viewport] of sizes) {
  const context = await browser.newContext({ viewport, deviceScaleFactor: 1 });
  const page = await context.newPage();
  page.on('console', (msg) => {
    if (msg.type() === 'error' || msg.type() === 'warning') {
      problems++;
      console.log(`[console ${msg.type()}] ${msg.text()}`);
    }
  });
  page.on('pageerror', (err) => {
    problems++;
    console.log(`[pageerror] ${err.message}`);
  });
  for (const [name, route] of screens) {
    await page.goto(`${base}#${route}`);
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1600);
    // The wide overview has glows and particles that compress badly as PNG, so it is saved as a
    // high-quality JPEG to stay under the repository's 500 KB file limit.
    const jpeg = name === 'overview' && sizeName === '1440';
    const file = `${outDir}/${name}-${sizeName}.${jpeg ? 'jpg' : 'png'}`;
    const height = await page.evaluate(() => document.documentElement.scrollHeight);
    // Long pages are cut to the top 1600px: enough to judge layout and detail.
    await page.screenshot({
      path: file,
      fullPage: true,
      clip: { x: 0, y: 0, width: viewport.width, height: Math.min(height, 1600) },
      ...(jpeg ? { type: 'jpeg', quality: 92 } : {}),
    });
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    console.log(`${file}${overflow > 0 ? `  PAGE OVERFLOW ${overflow}px` : ''}`);
    if (overflow > 0) problems++;
  }
  await context.close();
}
await browser.close();
console.log(problems === 0 ? 'no console problems or overflow' : `${problems} problem(s)`);
