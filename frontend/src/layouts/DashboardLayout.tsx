import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  AlertTriangle,
  Bell,
  Blocks,
  Crosshair,
  Fingerprint,
  FileText,
  Github,
  Globe,
  LayoutDashboard,
  MailWarning,
  Menu,
  Radar,
  ScrollText,
  Settings,
  Share2,
  Shield,
  UserSearch,
  Wrench,
  X,
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { useWorkspace } from '@/hooks/useWorkspace';
import { dashboardApi } from '@/services/api';
import type { OverviewOut } from '@/types';

/** TraceLens lens/target logo: concentric rings cyan->teal with center dot. */
export function TraceLensLogo({ size = 34 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" fill="none" aria-hidden>
      <circle cx="20" cy="20" r="17" stroke="#22D3EE" strokeWidth="2.4" opacity="0.85" />
      <circle cx="20" cy="20" r="11.5" stroke="#14B8A6" strokeWidth="2" opacity="0.75" />
      <circle cx="20" cy="20" r="5.5" stroke="#2563EB" strokeWidth="1.8" opacity="0.9" />
      <circle cx="20" cy="20" r="2.2" fill="#22D3EE" />
      <path d="M20 3v5M20 32v5M3 20h5M32 20h5" stroke="#22D3EE" strokeWidth="1.6" opacity="0.5" strokeLinecap="round" />
    </svg>
  );
}

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
}

const NAV_GROUPS: { heading?: string; items: NavItem[] }[] = [
  {
    items: [
      { to: '/overview', label: 'Overview', icon: LayoutDashboard },
      { to: '/assessments/new', label: 'New Assessment', icon: Crosshair },
    ],
  },
  {
    heading: 'Intelligence',
    items: [
      { to: '/username', label: 'Username Intelligence', icon: UserSearch },
      { to: '/email', label: 'Email Exposure', icon: MailWarning },
      { to: '/domain', label: 'Domain Intelligence', icon: Globe },
      { to: '/repository', label: 'Repository Exposure', icon: Github },
      { to: '/footprint', label: 'Digital Footprint', icon: Fingerprint },
    ],
  },
  {
    heading: 'Surface & Risk',
    items: [
      { to: '/graph', label: 'Attack Surface Graph', icon: Share2 },
      { to: '/findings', label: 'Risk Findings', icon: AlertTriangle },
      { to: '/remediation', label: 'Remediation Center', icon: Wrench },
    ],
  },
  {
    heading: 'Operations',
    items: [
      { to: '/monitoring', label: 'Monitoring', icon: Radar },
      { to: '/reports', label: 'Reports', icon: FileText },
      { to: '/audit', label: 'Audit Logs', icon: ScrollText },
    ],
  },
  {
    heading: 'Administration',
    items: [
      { to: '/integrations', label: 'Integrations', icon: Blocks },
      { to: '/settings', label: 'Settings', icon: Settings },
    ],
  },
];

const ROUTE_META: Record<string, { title: string; subtitle: string }> = {
  '/overview': { title: 'Overview', subtitle: 'Your security exposure at a glance.' },
  '/assessments/new': { title: 'New Assessment', subtitle: 'Define an authorized scope and launch scan modules.' },
  '/username': { title: 'Username Intelligence', subtitle: 'Enumerate public profiles tied to a username.' },
  '/email': { title: 'Email Exposure', subtitle: 'Check an address against known breach records.' },
  '/domain': { title: 'Domain Intelligence', subtitle: 'DNS, mail security, certificates and infrastructure checks.' },
  '/repository': { title: 'Repository Exposure', subtitle: 'Detect leaked secrets and sensitive files in code.' },
  '/footprint': { title: 'Digital Footprint', subtitle: 'Map cross-platform exposure of a person or company.' },
  '/graph': { title: 'Attack Surface Graph', subtitle: 'Visualize the relationships between your digital assets.' },
  '/findings': { title: 'Risk Findings', subtitle: 'Triage, review and track every detected exposure.' },
  '/remediation': { title: 'Remediation Center', subtitle: 'Manage and verify the resolution of security findings.' },
  '/monitoring': { title: 'Monitoring', subtitle: 'Continuous re-scans and score movement over time.' },
  '/reports': { title: 'Reports', subtitle: 'Generate and download professional assessment reports.' },
  '/audit': { title: 'Audit Logs', subtitle: 'Immutable trail of security-relevant platform actions.' },
  '/integrations': { title: 'Integrations', subtitle: 'Connect external data sources and export channels.' },
  '/settings': { title: 'Settings', subtitle: 'Profile, risk methodology and workspace administration.' },
};

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return '?';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

const ACTIVITY_ICON: Record<string, string> = {
  scan: 'bg-accent/20 text-accent',
  finding: 'bg-danger/20 text-danger',
  remediation: 'bg-success/20 text-success',
  monitoring: 'bg-accent2/20 text-blue-400',
  default: 'bg-white/10 text-text-secondary',
};

export default function DashboardLayout() {
  const { user } = useAuth();
  const location = useLocation();
  const { workspaces, selectedId, setSelectedId } = useWorkspace();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [bellOpen, setBellOpen] = useState(false);
  const [overview, setOverview] = useState<OverviewOut | null>(null);
  const bellRef = useRef<HTMLDivElement>(null);

  const meta = ROUTE_META[location.pathname] ?? { title: 'TraceLens', subtitle: '' };

  useEffect(() => {
    setMobileOpen(false);
    setBellOpen(false);
  }, [location.pathname]);

  // Bell data: latest notifications from the dashboard overview.
  useEffect(() => {
    let cancelled = false;
    if (!selectedId) return;
    dashboardApi
      .overview({ workspace_id: selectedId, days: 30 })
      .then((data) => {
        if (!cancelled) setOverview(data);
      })
      .catch(() => {
        /* bell is non-critical */
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId, location.pathname]);

  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (bellRef.current && !bellRef.current.contains(e.target as Node)) setBellOpen(false);
    };
    if (bellOpen) document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, [bellOpen]);

  const handleWorkspace = useCallback(
    (id: string) => {
      setSelectedId(id);
    },
    [setSelectedId],
  );

  const unread = useMemo(() => overview?.recent_activity?.length ?? 0, [overview]);
  const sidebar = (
    <div className="flex h-full flex-col bg-bg-sidebar">
      {/* Logo */}
      <div className="flex items-center gap-2.5 px-5 py-5">
        <TraceLensLogo />
        <span className="text-lg font-semibold tracking-tight text-text-primary">
          Trace<span className="text-accent">Lens</span>
        </span>
        <button
          type="button"
          className="ml-auto rounded-md p-1 text-text-muted hover:text-text-primary lg:hidden"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Nav */}
      <nav className="scrollbar-thin flex-1 overflow-y-auto px-3 pb-4">
        {NAV_GROUPS.map((group, gi) => (
          <div key={group.heading ?? `g${gi}`} className={gi > 0 ? 'mt-5' : ''}>
            {group.heading && (
              <p className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-widest text-text-muted/80">
                {group.heading}
              </p>
            )}
            <ul className="flex flex-col gap-0.5">
              {group.items.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    className={({ isActive }) =>
                      `relative flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-all duration-200 ${
                        isActive
                          ? 'bg-gradient-to-r from-accent2/25 via-accent/10 to-transparent text-text-primary'
                          : 'text-text-secondary hover:bg-white/[0.04] hover:text-text-primary'
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        {isActive && <span className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-r bg-accent shadow-glow" aria-hidden />}
                        <item.icon className={`h-4 w-4 shrink-0 ${isActive ? 'text-accent' : 'text-text-muted'}`} />
                        <span className="truncate">{item.label}</span>
                      </>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>

      {/* Footer user block */}
      <div className="border-t border-tline/60 px-4 py-4">
        <div className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-accent/40 bg-gradient-to-br from-accent2/30 to-accent/10 font-mono text-xs font-semibold text-accent">
            {initials(user?.full_name || user?.email || '?')}
          </span>
          <div className="min-w-0">
            <p className="truncate text-sm font-medium text-text-primary">{user?.full_name || user?.email || 'Signed in'}</p>
            <p className="truncate text-[11px] capitalize text-text-muted">{user?.role?.replace(/_/g, ' ') ?? ''}</p>
          </div>
          <Shield className="ml-auto h-4 w-4 shrink-0 text-text-muted" aria-hidden />
        </div>
      </div>
    </div>
  );

  return (
    <div className="relative min-h-screen bg-bg-base">
      {/* faint dotted world-map background */}
      <div className="tl-dotted-map pointer-events-none fixed inset-0" aria-hidden />

      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-60 border-r border-tline/70 lg:block">{sidebar}</aside>

      {/* Mobile sidebar */}
      {mobileOpen && (
        <>
          <div className="fixed inset-0 z-40 bg-black/60 lg:hidden" onClick={() => setMobileOpen(false)} aria-hidden />
          <aside className="fixed inset-y-0 left-0 z-50 w-60 border-r border-tline/70 lg:hidden">{sidebar}</aside>
        </>
      )}

      {/* Main column */}
      <div className="relative lg:pl-60">
        {/* Topbar */}
        <header className="sticky top-0 z-30 border-b border-tline/70 bg-bg-base/85 backdrop-blur">
          <div className="flex h-14 items-center gap-3 px-4 md:px-6">
            <button
              type="button"
              className="rounded-md p-1.5 text-text-secondary hover:text-text-primary lg:hidden"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>

            <div className="min-w-0 flex-1">
              <h1 className="truncate text-sm font-semibold text-text-primary md:text-base">{meta.title}</h1>
              <p className="hidden truncate text-xs text-text-muted md:block">{meta.subtitle}</p>
            </div>

            {/* Workspace selector */}
            <label className="relative">
              <span className="sr-only">Workspace</span>
              <select
                className="tl-select w-44 !py-1.5 text-xs md:w-52"
                value={selectedId ?? ''}
                onChange={(e) => handleWorkspace(e.target.value)}
                disabled={workspaces.length === 0}
              >
                {workspaces.length === 0 && <option value="">No workspaces</option>}
                {workspaces.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name}
                  </option>
                ))}
              </select>
            </label>

            {/* Notification bell */}
            <div className="relative" ref={bellRef}>
              <button
                type="button"
                onClick={() => setBellOpen((v) => !v)}
                className="relative rounded-lg border border-tline bg-bg-panel p-2 text-text-secondary transition-colors hover:border-tline-hover hover:text-text-primary"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unread > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[9px] font-bold text-white">
                    {unread > 9 ? '9+' : unread}
                  </span>
                )}
              </button>
              {bellOpen && (
                <div className="absolute right-0 top-11 w-80 overflow-hidden rounded-xl border border-tline bg-bg-panel shadow-panel">
                  <p className="border-b border-tline/70 px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Notifications
                  </p>
                  <ul className="scrollbar-thin max-h-72 overflow-y-auto">
                    {(overview?.recent_activity ?? []).map((a, i) => (
                      <li key={i} className="flex items-start gap-2.5 border-b border-tline/40 px-4 py-2.5 last:border-0">
                        <span
                          className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${ACTIVITY_ICON[a.kind] ?? ACTIVITY_ICON.default}`.split(' ')[0]}
                          aria-hidden
                        />
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-xs text-text-primary">{a.title}</p>
                          <p className="text-[11px] text-text-muted">{a.when}</p>
                        </div>
                        {a.is_demo && (
                          <span className="rounded border border-warning/50 bg-warning/10 px-1 text-[9px] font-bold text-warning">SAMPLE</span>
                        )}
                      </li>
                    ))}
                    {(overview?.recent_activity?.length ?? 0) === 0 && (
                      <li className="px-4 py-6 text-center text-xs text-text-muted">No notifications yet.</li>
                    )}
                  </ul>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Page content */}
        <main className="relative px-4 py-6 md:px-6 md:py-7">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
