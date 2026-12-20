// Hover and click a stage of the harness graph, then screenshot the result.
//   node e2e/interact.mjs <outFile> [baseUrl]
import { chromium } from 'playwright';

const out = process.argv[2] ?? 'test-results/interact.png';
const base = process.argv[3] ?? 'http://localhost:5173/';
const browser = await chromium.launch({ channel: 'chrome' });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const errors = [];
page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
page.on('pageerror', (e) => errors.push(e.message));
await page.goto(`${base}#/`);
await page.waitForSelector('section[aria-label="Self-evolving harness"] button');
await page.waitForTimeout(1200);

const hero = page.locator('section[aria-label="Self-evolving harness"]');
const gate2 = hero.getByRole('button', { name: /^Gate 2/ });
await gate2.click();
await gate2.hover();
await page.waitForTimeout(500);
const inspectorTitle = await page
  .locator('aside[aria-label$="inspector"] h2')
  .first()
  .textContent();
console.log('inspector shows:', inspectorTitle);

// Drag the ring to rotate it.
const box = await hero.boundingBox();
if (box) {
  await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.8);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.62, box.y + box.height * 0.78, { steps: 8 });
  await page.waitForTimeout(150);
  await page.screenshot({
    path: out,
    clip: { x: box.x, y: box.y, width: box.width, height: box.height },
  });
  await page.mouse.up();
}
console.log(errors.length === 0 ? 'no console errors' : `console errors: ${errors.join(' | ')}`);
await browser.close();
