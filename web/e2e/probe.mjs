// Print computed styles for a selector. A debugging aid for layout problems.
//   node e2e/probe.mjs "<hash route>" "<css selector>"
import { chromium } from 'playwright';

// Pass the route without a leading slash (Git Bash rewrites a leading "/" into a Windows path).
const route = '/' + (process.argv[2] ?? 'runs').replace(/^\/+/, '');
const selector = process.argv[3] ?? 'input[type=search]';
const browser = await chromium.launch({ channel: 'chrome' });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
await page.goto(`http://localhost:5173/#${route}`);
await page.waitForSelector(selector, { timeout: 8000 }).catch(() => undefined);
const out = await page.evaluate((sel) => {
  const el = document.querySelector(sel);
  if (!el) return 'not found';
  const s = getComputedStyle(el);
  const r = el.getBoundingClientRect();
  const p = el.parentElement ? getComputedStyle(el.parentElement) : null;
  const l = el.closest('label');
  return JSON.stringify({
    width: r.width,
    paddingLeft: s.paddingLeft,
    display: s.display,
    labelWidth: l?.getBoundingClientRect().width,
    labelMinWidth: l ? getComputedStyle(l).minWidth : null,
    parentDisplay: p?.display,
    className: el.className,
  });
}, selector);
console.log(out);
await browser.close();
