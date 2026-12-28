import type { IconName } from "../components/Icon";

export interface NavItem {
  to: string;
  label: string;
  icon: IconName;
}

export interface NavSection {
  label: string;
  items: NavItem[];
}

export const navigation: NavSection[] = [
  {
    label: "Overview",
    items: [
      { to: "/ask", label: "Ask", icon: "ask" },
      { to: "/", label: "Dashboard", icon: "dashboard" },
    ],
  },
  {
    label: "Workspace",
    items: [
      { to: "/workspaces", label: "Workspaces", icon: "workspaces" },
      { to: "/documents", label: "Documents", icon: "documents" },
      { to: "/intelligence", label: "Intelligence", icon: "intelligence" },
      { to: "/privacy", label: "Privacy Center", icon: "privacy" },
    ],
  },
  {
    label: "External AI",
    items: [
      { to: "/agents", label: "Agent Manager", icon: "agents" },
      { to: "/approvals", label: "Approval Center", icon: "approvals" },
      { to: "/tasks", label: "Task Monitor", icon: "tasks" },
      { to: "/results", label: "Results", icon: "results" },
    ],
  },
  {
    label: "Governance",
    items: [
      { to: "/audit", label: "Audit Center", icon: "audit" },
      { to: "/settings", label: "Settings", icon: "settings" },
    ],
  },
];
