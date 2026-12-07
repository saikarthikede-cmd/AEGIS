import { NavLink, Outlet } from "react-router-dom";
import { Badge } from "../components/ui";
import { Icon } from "../components/Icon";
import { navigation } from "../app/navigation";
import { useHealth } from "../app/HealthContext";
import { modeLabel } from "../lib/format";

export function AppLayout() {
  const { health, error } = useHealth();
  const connected = Boolean(health) && !error;

  return (
    <div className="flex h-full bg-surface-950">
      <aside className="flex w-64 shrink-0 flex-col border-r border-edge bg-surface-900/60">
        <div className="flex items-center gap-3 px-5 py-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-accent-500/40 bg-accent-500/10 text-accent-400">
            <Icon name="shield" size={20} />
          </div>
          <div>
            <p className="text-sm font-semibold tracking-[0.18em] text-slate-100">AEGIS</p>
            <p className="text-[10px] uppercase tracking-widest text-slate-500">Context Firewall</p>
          </div>
        </div>

        <nav className="scrollbar-thin flex-1 overflow-y-auto px-3 pb-4">
          {navigation.map((section) => (
            <div key={section.label} className="mb-5">
              <p className="mb-1.5 px-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-600">
                {section.label}
              </p>
              <ul className="space-y-0.5">
                {section.items.map((item) => (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      end={item.to === "/"}
                      className={({ isActive }) =>
                        `group flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors ${
                          isActive
                            ? "bg-accent-500/10 text-accent-400"
                            : "text-slate-400 hover:bg-surface-800 hover:text-slate-200"
                        }`
                      }
                    >
                      <Icon name={item.icon} size={16} />
                      <span className="flex-1">{item.label}</span>
                      {item.phase ? (
                        <span className="rounded border border-edge px-1 py-0.5 text-[9px] uppercase tracking-wide text-slate-600">
                          P{item.phase}
                        </span>
                      ) : null}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>

        <div className="border-t border-edge px-4 py-4">
          <div className="flex items-center justify-between">
            <span className="text-[10px] uppercase tracking-widest text-slate-600">Backend</span>
            <Badge tone={connected ? "accent" : "danger"}>
              <span
                className={`h-1.5 w-1.5 rounded-full ${connected ? "bg-accent-400" : "bg-danger-400"}`}
              />
              {connected ? "Connected" : "Offline"}
            </Badge>
          </div>
          <p className="mt-2 text-[11px] text-slate-500">
            {modeLabel(health?.operating_mode)} mode
          </p>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="grid-glow flex h-14 shrink-0 items-center justify-between border-b border-edge px-6">
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <Icon name="lock" size={14} />
            <span>Loopback API · Encrypted blob storage · External egress disabled by default</span>
          </div>
          <span className="font-mono text-[11px] text-slate-600">
            {health ? `v${health.version}` : "backend offline"}
          </span>
        </header>
        <main className="scrollbar-thin flex-1 overflow-y-auto px-6 py-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
