import { MessagesSquare } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';

export type WorkspaceModule = {
  id: string;
  label: string;
  path: string;
  icon: LucideIcon;
};

// The modules shown in the rail, in order. Only modules that exist are listed:
// Veille, Jobs and Applications join here when they are built.
export const MODULES: WorkspaceModule[] = [
  { id: 'ask', label: 'Ask', path: '/ask', icon: MessagesSquare },
];
