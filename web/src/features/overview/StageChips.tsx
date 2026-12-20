import type { SceneNode } from './graphScene';
import { stageIcon } from './stageIcons';

interface Props {
  nodes: readonly SceneNode[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onHover: (id: string | null) => void;
  /** Called with each label button when it mounts, and with null when it unmounts. */
  register: (id: string, el: HTMLButtonElement | null) => void;
}

/**
 * The stage labels of the harness graph. They are real buttons, so the graph can be used from the
 * keyboard and read by a screen reader; the graph moves them into place each frame.
 */
export function StageChips({ nodes, selectedId, onSelect, onHover, register }: Props) {
  return (
    <ul className="m-0 list-none p-0">
      {nodes.map((node) => {
        const Icon = stageIcon(node.id);
        const selected = selectedId === node.id;
        const planned = !node.built;
        const stateText = planned ? `planned · ${node.milestone ?? ''}` : node.state;
        return (
          <li key={node.id}>
            <button
              type="button"
              ref={(el) => {
                register(node.id, el);
              }}
              aria-pressed={selected}
              aria-label={`${node.name}, ${planned ? `planned for ${node.milestone ?? 'later'}` : node.state}`}
              onClick={() => {
                onSelect(node.id);
              }}
              onPointerEnter={() => {
                onHover(node.id);
              }}
              onPointerLeave={() => {
                onHover(null);
              }}
              onFocus={() => {
                onHover(node.id);
              }}
              onBlur={() => {
                onHover(null);
              }}
              className={`absolute top-0 left-0 flex items-center gap-2 rounded-xl border px-2.5 py-1.5 text-left whitespace-nowrap backdrop-blur-sm transition-[border-color,background-color] duration-150 group-data-[compact=true]/graph:size-[30px] group-data-[compact=true]/graph:justify-center group-data-[compact=true]/graph:p-0 ${
                selected
                  ? 'border-orange/60 bg-surface-3/90'
                  : planned
                    ? 'border-dashed border-line-strong bg-bg/50 hover:border-muted'
                    : 'border-line-strong bg-surface-2/80 hover:border-accent/60'
              }`}
            >
              <Icon
                size={14}
                aria-hidden
                className={`shrink-0 ${planned ? 'text-subtle' : 'text-ink'}`}
              />
              <span className="flex flex-col leading-tight group-data-[compact=true]/graph:hidden">
                <span className="text-[12px] font-medium text-ink">{node.name}</span>
                <span className="mono text-[10px] text-muted">{stateText}</span>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
