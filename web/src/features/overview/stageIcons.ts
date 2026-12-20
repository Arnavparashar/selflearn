import {
  Boxes,
  Crosshair,
  Database,
  Lightbulb,
  ScanSearch,
  Search,
  ShieldAlert,
  ShieldCheck,
  BadgeCheck,
  type LucideIcon,
} from 'lucide-react';

/** One icon per harness stage id. */
export const STAGE_ICONS: Record<string, LucideIcon> = {
  retrieve: Search,
  hunt: Crosshair,
  verify: BadgeCheck,
  diagnose: ScanSearch,
  cluster: Boxes,
  reflect: Lightbulb,
  gate1: ShieldCheck,
  gate2: ShieldAlert,
  memory: Database,
};

export function stageIcon(id: string): LucideIcon {
  return STAGE_ICONS[id] ?? Crosshair;
}
