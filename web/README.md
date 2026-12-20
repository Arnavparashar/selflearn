# HuntLoop web dashboard

A static React app (TypeScript, Vite, Tailwind) that shows the runs of the HuntLoop agent. It reads a
JSON snapshot from `public/data`, written by `python -m huntloop export-dashboard`. There is no
backend.

```powershell
npm ci
npm run dev        # http://localhost:5173
npm run check      # typecheck, lint, format check, tests, production build
```

## Layout

| Path                   | What it holds                                                                        |
| ---------------------- | ------------------------------------------------------------------------------------ |
| `src/schema/`          | zod mirror of `src/huntloop/dashboard/models.py`. Change both together.              |
| `src/lib/`             | Pure helpers: data loading, statistics, formatting, SQL tokenizer, 3D projection.    |
| `src/components/`      | Shared pieces: KPI tile, inspector panel, tables, pills.                             |
| `src/features/<name>/` | One folder per screen: overview, runs, trace, evals, datasets.                       |
| `src/app/`             | Shell, routing, snapshot provider, command palette.                                  |
| `src/styles/`          | Design tokens (CSS variables) and Tailwind theme. Components never hardcode colours. |
| `public/data/`         | The committed snapshot.                                                              |
| `e2e/`                 | Playwright scripts for screenshots (`shots.mjs`) and accessibility (`axe.mjs`).      |

## Screenshots and accessibility checks

Both scripts drive your installed Chrome, so no browser download is needed. Start the dev server
first, then:

```powershell
node e2e/shots.mjs ../docs/screenshots   # every screen at 1440 and 390 px
node e2e/axe.mjs                         # axe-core, WCAG 2 A and AA, every screen at both sizes
```

## Notes

- Routing uses `HashRouter` and Vite `base: "./"`, so the site works under any GitHub Pages path.
- The harness graph is a hand-written Canvas 2D module (`src/features/overview/graph*.ts`) with a
  small 3D projection (`src/lib/projection.ts`). It pauses when the tab is hidden and stops its
  motion when the system asks for reduced motion.
- Pass 1 has no Memory or Gates screens: they appear once those features produce data.
