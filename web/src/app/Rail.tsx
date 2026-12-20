import { PanelLeftClose, PanelLeftOpen } from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { Logo } from './Logo';
import { NAV } from './nav';

/** The narrow icon rail on the far left (hidden below 768px; the drawer replaces it). */
export function Rail({ navOpen, onToggleNav }: { navOpen: boolean; onToggleNav: () => void }) {
  return (
    <nav
      aria-label="Screens"
      className="sticky top-0 hidden h-screen w-14 shrink-0 flex-col items-center gap-1 border-r border-line bg-raised/80 py-3 backdrop-blur md:flex"
    >
      <NavLink to="/" aria-label="HuntLoop overview" className="mb-3">
        <Logo />
      </NavLink>
      {NAV.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          aria-label={item.label}
          title={item.label}
          className={({ isActive }) =>
            `relative flex size-10 items-center justify-center rounded-xl transition-colors duration-150 ${
              isActive
                ? 'bg-accent/18 text-accent-text'
                : 'text-muted hover:bg-surface-2 hover:text-ink'
            }`
          }
        >
          {({ isActive }) => (
            <>
              {isActive ? (
                <span
                  aria-hidden
                  className="absolute top-2 bottom-2 -left-[9px] w-[3px] rounded-full bg-accent"
                  style={{ boxShadow: '0 0 10px var(--accent)' }}
                />
              ) : null}
              <item.icon size={18} aria-hidden />
            </>
          )}
        </NavLink>
      ))}
      <button
        type="button"
        onClick={onToggleNav}
        aria-label={navOpen ? 'Collapse the section menu' : 'Expand the section menu'}
        aria-pressed={navOpen}
        className="mt-auto hidden size-10 items-center justify-center rounded-xl text-muted transition-colors duration-150 hover:bg-surface-2 hover:text-ink lg:flex"
      >
        {navOpen ? (
          <PanelLeftClose size={18} aria-hidden />
        ) : (
          <PanelLeftOpen size={18} aria-hidden />
        )}
      </button>
    </nav>
  );
}
