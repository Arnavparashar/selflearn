/** A shimmering placeholder block. Size it with className. */
export function Skeleton({ className = '' }: { className?: string }) {
  return (
    <div
      aria-hidden
      className={`animate-pulse bg-surface-2 ${className}`}
      style={{
        backgroundImage:
          'linear-gradient(90deg, transparent, rgb(255 255 255 / 0.045), transparent)',
        backgroundSize: '200% 100%',
        animation: 'shimmer 1.6s linear infinite',
      }}
    />
  );
}
