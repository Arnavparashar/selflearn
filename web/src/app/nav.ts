import { Database, FlaskConical, LayoutDashboard, ListTree, type LucideIcon } from 'lucide-react';

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  end?: boolean;
}

/** The screens in Pass 1. Each one is backed by data in the snapshot. */
export const NAV: NavItem[] = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/runs', label: 'Runs', icon: ListTree },
  { to: '/evals', label: 'Evals', icon: FlaskConical },
  { to: '/datasets', label: 'Datasets', icon: Database },
];
