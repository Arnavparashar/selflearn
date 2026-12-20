/** The HuntLoop mark: a ring with a bright core. */
export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" role="img" aria-label="HuntLoop">
      <defs>
        <radialGradient id="logo-core" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="var(--text)" />
          <stop offset="55%" stopColor="var(--cyan)" />
          <stop offset="100%" stopColor="var(--cyan)" stopOpacity="0" />
        </radialGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill="var(--surface-2)" stroke="var(--border-strong)" />
      <circle cx="16" cy="16" r="8.5" fill="none" stroke="var(--accent)" strokeWidth="2.4" />
      <circle cx="16" cy="16" r="5.5" fill="url(#logo-core)" />
    </svg>
  );
}
