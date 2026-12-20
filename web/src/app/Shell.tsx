import { X } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { CommandPalette } from './CommandPalette';
import { Rail } from './Rail';
import { RouteBoundary } from './RouteBoundary';
import { SectionNav } from './SectionNav';
import { TopBar } from './TopBar';

const NAV_KEY = 'huntloop.navOpen';

function readNavOpen(): boolean {
  try {
    return window.localStorage.getItem(NAV_KEY) !== '0';
  } catch {
    return true;
  }
}

/** The page frame: icon rail, section menu, top bar, drawer on small screens, and the palette. */
export function Shell() {
  const [navOpen, setNavOpen] = useState(readNavOpen);
  const [drawer, setDrawer] = useState(false);
  const [palette, setPalette] = useState(false);
  const { pathname } = useLocation();

  const toggleNav = useCallback(() => {
    setNavOpen((open) => {
      try {
        window.localStorage.setItem(NAV_KEY, open ? '0' : '1');
      } catch {
        // Storage can be blocked; the menu state then lasts for this visit only.
      }
      return !open;
    });
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPalette((p) => !p);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
    };
  }, []);

  return (
    <div className="canvas-glow flex min-h-screen">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-lg focus:bg-accent focus:px-3 focus:py-2 focus:text-white"
      >
        Skip to content
      </a>
      <Rail navOpen={navOpen} onToggleNav={toggleNav} />
      {navOpen ? (
        <aside
          aria-label="Section menu"
          className="sticky top-0 hidden h-screen w-[220px] shrink-0 overflow-y-auto border-r border-line bg-raised/50 lg:block"
        >
          <SectionNav />
        </aside>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          onOpenPalette={() => {
            setPalette(true);
          }}
          onOpenMenu={() => {
            setDrawer(true);
          }}
        />
        <main id="main" className="mx-auto w-full max-w-[1760px] flex-1 p-4 md:p-5">
          <RouteBoundary key={pathname}>
            <Outlet />
          </RouteBoundary>
        </main>
      </div>

      {drawer ? (
        <div
          className="fixed inset-0 z-40 md:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Menu"
        >
          <button
            type="button"
            aria-label="Close the menu"
            className="absolute inset-0 bg-bg/70 backdrop-blur-sm"
            onClick={() => {
              setDrawer(false);
            }}
          />
          <div
            className="absolute inset-y-0 left-0 w-[270px] overflow-y-auto border-r border-line bg-surface"
            style={{ animation: 'slide-in 180ms ease-out reverse' }}
          >
            <button
              type="button"
              aria-label="Close the menu"
              onClick={() => {
                setDrawer(false);
              }}
              className="absolute top-3 right-3 flex size-8 items-center justify-center rounded-lg text-muted hover:bg-surface-2"
            >
              <X size={16} aria-hidden />
            </button>
            <SectionNav
              onNavigate={() => {
                setDrawer(false);
              }}
            />
          </div>
        </div>
      ) : null}

      <CommandPalette
        open={palette}
        onClose={() => {
          setPalette(false);
        }}
      />
    </div>
  );
}
