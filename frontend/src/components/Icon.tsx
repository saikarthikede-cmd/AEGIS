import type { SVGProps } from "react";

export type IconName =
  | "dashboard"
  | "ask"
  | "workspaces"
  | "documents"
  | "intelligence"
  | "privacy"
  | "agents"
  | "approvals"
  | "tasks"
  | "results"
  | "audit"
  | "settings"
  | "shield"
  | "plus"
  | "trash"
  | "refresh"
  | "lock"
  | "alert";

const paths: Record<IconName, string[]> = {
  dashboard: [
    "M3 3h7v9H3z",
    "M14 3h7v5h-7z",
    "M14 12h7v9h-7z",
    "M3 16h7v5H3z",
  ],
  ask: ["M21 12a8 8 0 0 1-8 8H7l-4 3v-6a8 8 0 0 1 8-8h2a8 8 0 0 1 8 3z"],
  workspaces: ["M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"],
  documents: ["M6 2h8l4 4v16H6z", "M14 2v5h5", "M9 13h6", "M9 17h6"],
  intelligence: ["M12 3v3", "M12 18v3", "M4.9 4.9l2.1 2.1", "M17 17l2.1 2.1", "M3 12h3", "M18 12h3", "M4.9 19.1l2.1-2.1", "M17 7l2.1-2.1", "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z"],
  privacy: ["M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z", "M9 12l2 2 4-4"],
  agents: ["M9 3h6v4H9z", "M7 7h10v8a3 3 0 0 1-3 3h-4a3 3 0 0 1-3-3z", "M12 18v3", "M4 12h3", "M17 12h3"],
  approvals: ["M4 4h16v16H4z", "M8 12l3 3 5-6"],
  tasks: ["M3 12h4l3-7 4 14 3-7h4"],
  results: ["M4 20V10", "M10 20V4", "M16 20v-7", "M22 20H2"],
  audit: ["M7 3h10v3H7z", "M5 6h14v15H5z", "M9 11h6", "M9 15h6", "M9 19h4"],
  settings: ["M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z", "M19 12a7 7 0 0 0-.1-1l2-1.6-2-3.4-2.4 1a7 7 0 0 0-1.7-1L14.4 3h-4l-.4 2.6a7 7 0 0 0-1.7 1l-2.4-1-2 3.4 2 1.6a7 7 0 0 0 0 2l-2 1.6 2 3.4 2.4-1a7 7 0 0 0 1.7 1l.4 2.6h4l.4-2.6a7 7 0 0 0 1.7-1l2.4 1 2-3.4-2-1.6c.06-.33.1-.66.1-1z"],
  shield: ["M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"],
  plus: ["M12 5v14", "M5 12h14"],
  trash: ["M4 7h16", "M9 7V4h6v3", "M6 7l1 13h10l1-13", "M10 11v6", "M14 11v6"],
  refresh: ["M20 12a8 8 0 1 1-2.3-5.6", "M20 4v5h-5"],
  lock: ["M6 11h12v10H6z", "M8 11V8a4 4 0 0 1 8 0v3"],
  alert: ["M12 3l9 16H3z", "M12 9v5", "M12 17h.01"],
};

interface IconProps extends SVGProps<SVGSVGElement> {
  name: IconName;
  size?: number;
}

export function Icon({ name, size = 18, ...rest }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...rest}
    >
      {paths[name].map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}
