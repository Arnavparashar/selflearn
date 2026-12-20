import { Skeleton } from '../components/Skeleton';

/** Shown while `index.json` loads. Its blocks match the shell and overview layout. */
export function LoadingScreen() {
  return (
    <div className="canvas-glow min-h-screen" role="status" aria-label="Loading the snapshot">
      <div className="flex h-14 items-center gap-4 border-b border-line px-5">
        <Skeleton className="h-6 w-6 rounded-lg" />
        <Skeleton className="h-4 w-40" />
      </div>
      <div className="grid grid-cols-12 gap-5 p-5">
        <Skeleton className="col-span-12 h-[440px] rounded-2xl lg:col-span-8" />
        <Skeleton className="col-span-12 h-[440px] rounded-2xl lg:col-span-4" />
        {[0, 1, 2, 3, 4].map((i) => (
          <Skeleton key={i} className="col-span-6 h-32 rounded-2xl lg:col-span-12/5" />
        ))}
      </div>
    </div>
  );
}
