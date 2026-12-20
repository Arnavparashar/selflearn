import { Component, Suspense, type ErrorInfo, type ReactNode } from 'react';
import { Skeleton } from '../components/Skeleton';

interface State {
  error: Error | null;
}

class Boundary extends Component<{ children: ReactNode }, State> {
  override state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  override componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('Route error:', error, info.componentStack);
  }

  override render(): ReactNode {
    if (this.state.error) {
      return (
        <div role="alert" className="card mx-auto mt-10 max-w-xl p-6">
          <h1 className="text-lg font-semibold">This screen hit a problem</h1>
          <p className="mt-2 text-muted">
            The rest of the app still works. Pick another screen, or reload to try this one again.
          </p>
          <pre className="mono mt-4 overflow-auto rounded-lg border border-line bg-raised p-3 text-xs whitespace-pre-wrap text-muted">
            {this.state.error.message}
          </pre>
          <button
            type="button"
            onClick={() => {
              this.setState({ error: null });
            }}
            className="mt-4 rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white hover:brightness-110"
          >
            Try again
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

/** An error boundary and a loading skeleton for one route. */
export function RouteBoundary({ children }: { children: ReactNode }) {
  return (
    <Boundary>
      <Suspense fallback={<RouteSkeleton />}>{children}</Suspense>
    </Boundary>
  );
}

function RouteSkeleton() {
  return (
    <div className="flex flex-col gap-5" role="status" aria-label="Loading the screen">
      <Skeleton className="h-8 w-64 rounded-lg" />
      <Skeleton className="h-64 rounded-2xl" />
      <Skeleton className="h-48 rounded-2xl" />
    </div>
  );
}
