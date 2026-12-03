import type { IconName } from "../components/Icon";

export interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  phase?: number;
}

export interface NavSection {
  label: string;
  items: NavItem[];
}

export const navigation: NavSection[] = [
  {
    label: "Overview",
    items: [{ to: "/", label: "Dashboard", icon: "dashboard" }],
  },
  {
    label: "Workspace",
    items: [
      { to: "/workspaces", label: "Workspaces", icon: "workspaces" },
      { to: "/documents", label: "Documents", icon: "documents", phase: 2 },
      { to: "/intelligence", label: "Intelligence", icon: "intelligence", phase: 3 },
      { to: "/privacy", label: "Privacy Center", icon: "privacy", phase: 4 },
    ],
  },
  {
    label: "External AI",
    items: [
      { to: "/agents", label: "Agent Manager", icon: "agents", phase: 7 },
      { to: "/approvals", label: "Approval Center", icon: "approvals", phase: 6 },
      { to: "/tasks", label: "Task Monitor", icon: "tasks", phase: 7 },
      { to: "/results", label: "Results", icon: "results", phase: 7 },
    ],
  },
  {
    label: "Governance",
    items: [
      { to: "/audit", label: "Audit Center", icon: "audit", phase: 7 },
      { to: "/settings", label: "Settings", icon: "settings" },
    ],
  },
];
