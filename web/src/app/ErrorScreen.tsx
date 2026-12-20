import { TriangleAlert } from 'lucide-react';

interface Props {
  title: string;
  message: string;
  detail?: string;
  action?: { label: string; onClick: () => void };
}

/** A full-screen error. Used for snapshot problems and as the route error fallback. */
export function ErrorScreen({ title, message, detail, action }: Props) {
  return (
    <div className="canvas-glow flex min-h-screen items-center justify-center p-6">
      <div role="alert" className="card w-full max-w-lg p-7">
        <div className="mb-4 flex size-10 items-center justify-center rounded-xl bg-submit-sql-error/15 text-submit-sql-error">
          <TriangleAlert size={20} aria-hidden />
        </div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        <p className="mt-2 text-muted">{message}</p>
        {detail ? (
          <pre
            tabIndex={0}
            role="group"
            aria-label="Details"
            className="mono mt-4 max-h-48 overflow-auto rounded-lg border border-line bg-raised p-3 text-xs whitespace-pre-wrap text-muted"
          >
            {detail}
          </pre>
        ) : null}
        {action ? (
          <button
            type="button"
            onClick={action.onClick}
            className="mt-5 rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white transition-colors duration-150 hover:brightness-110"
          >
            {action.label}
          </button>
        ) : null}
      </div>
    </div>
  );
}
