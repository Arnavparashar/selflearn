// Check that nothing from the harness graph paints above the command palette or the top bar.
//   node e2e/layers.mjs [baseUrl]
import { chromium } from 'playwright';

const base = process.argv[2] ?? 'http://localhost:5173/';
const browser = await chromium.launch({ channel: 'chrome' });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
await page.goto(`${base}#/`);
await page.waitForSelector('section[aria-label="Self-evolving harness"] button');
await page.waitForTimeout(1200);

const chipCenters = () =>
  page.evaluate(() =>
    [
      ...document.querySelectorAll(
        'section[aria-label="Self-evolving harness"] button[aria-pressed]',
      ),
    ].map((b) => {
      const r = b.getBoundingClientRect();
      return { name: b.getAttribute('aria-label'), x: r.x + r.width / 2, y: r.y + r.height / 2 };
    }),
  );

// 1. With the palette open, every label position must be covered by the palette layer.
await page.keyboard.press('Control+k');
await page.waitForSelector('[role="dialog"][aria-label="Command palette"]');
let covered = 0;
const chips = await chipCenters();
for (const c of chips) {
  const inGraph = await page.evaluate(
    ({ x, y }) =>
      !!document.elementFromPoint(x, y)?.closest('section[aria-label="Self-evolving harness"]'),
    c,
  );
  if (inGraph) console.log(`  STILL ON TOP: ${c.name}`);
  else covered++;
}
console.log(`palette open: ${covered}/${chips.length} label positions are covered by the palette`);
await page.keyboard.press('Escape');

// 2. Scrolled, the sticky top bar must stay above the labels.
await page.mouse.wheel(0, 430);
await page.waitForTimeout(400);
const bar = await page.evaluate(() => {
  const header = document.querySelector('header');
  const r = header?.getBoundingClientRect();
  const hits = [];
  for (const b of document.querySelectorAll(
    'section[aria-label="Self-evolving harness"] button[aria-pressed]',
  )) {
    const br = b.getBoundingClientRect();
    if (r && br.bottom > r.top && br.top < r.bottom) hits.push(b.getAttribute('aria-label'));
  }
  return { overlapping: hits };
});
console.log(`scrolled: labels overlapping the top bar area: ${bar.overlapping.length}`);
for (const name of bar.overlapping) {
  const verdict = await page.evaluate((n) => {
    const b = [...document.querySelectorAll('button[aria-pressed]')].find(
      (x) => x.getAttribute('aria-label') === n,
    );
    const r = b.getBoundingClientRect();
    const h = document.querySelector('header').getBoundingClientRect();
    // A point inside the part of the label that lies under the bar.
    const y =
      Math.max(r.top, h.top) + Math.min(r.bottom, h.bottom) > 0
        ? (Math.max(r.top, h.top) + Math.min(r.bottom, h.bottom)) / 2
        : 1;
    const el = document.elementFromPoint(r.x + r.width / 2, y);
    return el?.closest('header') ? 'top bar is above' : 'LABEL IS ABOVE THE TOP BAR';
  }, name);
  console.log(`  ${name}: ${verdict}`);
}
await browser.close();
