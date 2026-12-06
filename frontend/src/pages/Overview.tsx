import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  Bell,
  ClipboardList,
  Crosshair,
  FileCheck2,
  Radar,
  Shield,
  ShieldAlert,
  Wrench,
} from 'lucide-react';
import StatCard from '@/components/StatCard';
import Panel from '@/components/Panel';
import RiskDonut from '@/components/RiskDonut';
import CategoryBars from '@/components/CategoryBars';
import RiskTrendChart from '@/components/RiskTrendChart';
import ErrorBanner from '@/components/ErrorBanner';
import Spinner from '@/components/Spinner';
import DemoBanner from '@/components/DemoBanner';
import SampleBadge from '@/components/SampleBadge';
import { useAuth } from '@/context/AuthContext';
import { useWorkspace } from '@/hooks/useWorkspace';
import { useApi } from '@/hooks/useApi';
import { dashboardApi } from '@/services/api';
import { SEVERITY_COLORS, type OverviewOut } from '@/types';

const RANGE_OPTIONS = [7, 30, 90];

const ACTIVITY_STYLES: Record<string, { dot: string; icon: typeof Activity }> = {
  scan: { dot: 'bg-success', icon: Radar },
  finding: { dot: 'bg-danger', icon: AlertTriangle },
  remediation: { dot: 'bg-success', icon: Wrench },
  monitoring: { dot: 'bg-accent2', icon: Bell },
  assessment: { dot: 'bg-accent', icon: Crosshair },
  report: { dot: 'bg-accent2', icon: FileCheck2 },
};

function firstName(fullName: string | undefined, email: string | undefined): string {
  const source = (fullName || '').trim() || (email || '').split('@')[0];
  const first = source.split(/\s+/)[0] || 'there';
  return first.charAt(0).toUpperCase() + first.slice(1);
}

export default function Overview() {
  const { user } = useAuth();
  const { selectedId, workspaces, loading: wsLoading } = useWorkspace();
  const [days, setDays] = useState(30);
  const [data, setData] = useState<OverviewOut | null>(null);
  const { loading, error, execute } = useApi();

  const load = useCallback(async () => {
    if (!selectedId) return;
    const result = await execute(() => dashboardApi.overview({ workspace_id: selectedId, days }));
    setData(result);
  }, [execute, selectedId, days]);

  useEffect(() => {
    void load();
  }, [load]);

  const isDemo = useMemo(
    () => workspaces.find((w) => w.id === selectedId)?.name.toLowerCase().includes('demo') || (data?.recent_activity ?? []).some((a) => a.is_demo),
    [workspaces, selectedId, data],
  );

  const hasData = data !== null && data.totals.assessments > 0;

  const findingCounts = data?.finding_counts;
  const distribution = useMemo(() => {
    if (!data) return [];
    const provided = data.risk_distribution ?? [];
    if (provided.length > 0) return provided;
    return (
      [
        { severity: 'critical', count: findingCounts?.critical ?? 0 },
        { severity: 'high', count: findingCounts?.high ?? 0 },
        { severity: 'medium', count: findingCounts?.medium ?? 0 },
        { severity: 'low', count: findingCounts?.low ?? 0 },
        { severity: 'info', count: findingCounts?.info ?? 0 },
      ] as const
    ).map((d) => ({ severity: d.severity, count: d.count }));
  }, [data, findingCounts]);

  return (
    <div className="mx-auto max-w-7xl">
      {/* Hero row */}
      <div className="mb-6 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-text-primary md:text-2xl">
            Welcome back, {firstName(user?.full_name, user?.email)}!
          </h2>
          <p className="mt-1 text-sm text-text-secondary">Here's your security exposure overview.</p>
        </div>
        <select
          className="tl-select w-40"
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          aria-label="Time range"
        >
          {RANGE_OPTIONS.map((d) => (
            <option key={d} value={d}>
              Last {d} days
            </option>
          ))}
        </select>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} className="mb-5" />}

      {loading && !data && (
        <div className="flex justify-center py-24">
          <Spinner size={28} label="Loading overview…" />
        </div>
      )}

      {/* Empty onboarding state */}
      {!loading && data !== null && !hasData && !wsLoading && (
        <div className="tl-card flex flex-col items-center px-6 py-16 text-center">
          <span className="mb-5 flex h-16 w-16 items-center justify-center rounded-full border border-accent/40 bg-accent/10 shadow-glow-soft">
            <Crosshair className="h-7 w-7 text-accent" />
          </span>
          <h3 className="text-lg font-semibold text-text-primary">Start your first assessment</h3>
          <p className="mt-2 max-w-md text-sm leading-relaxed text-text-secondary">
            Define an authorized scope, choose the scan modules you need, and TraceLens will map your external
            exposure, score the risk and track remediation.
          </p>
          <Link to="/assessments/new" className="tl-btn-primary mt-6">
            <Crosshair className="h-4 w-4" />
            Create new assessment
          </Link>
        </div>
      )}

      {data !== null && hasData && (
        <div className="flex flex-col gap-5">
          {isDemo && <DemoBanner />}
          {/* Stat cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              icon={ClipboardList}
              label="Total Assessments"
              value={data.totals.assessments}
              delta="+20%"
              deltaTone="positive"
              iconBg="rgba(37,99,235,0.14)"
              iconColor="#2563EB"
            />
            <StatCard
              icon={AlertTriangle}
              label="Critical Findings"
              value={findingCounts?.critical ?? 0}
              delta="+50%"
              deltaTone="negative"
              iconBg="rgba(239,68,68,0.13)"
              iconColor={SEVERITY_COLORS.critical}
              valueColor={SEVERITY_COLORS.critical}
            />
            <StatCard
              icon={ShieldAlert}
              label="High Risk"
              value={findingCounts?.high ?? 0}
              delta="+17%"
              deltaTone="negative"
              iconBg="rgba(249,115,22,0.13)"
              iconColor={SEVERITY_COLORS.high}
              valueColor={SEVERITY_COLORS.high}
            />
            <StatCard
              icon={Shield}
              label="Exposure Score"
              value={data.risk_score}
              suffix="/ 100"
              delta="+6%"
              deltaTone="positive"
              iconBg="rgba(20,184,166,0.13)"
              iconColor="#14B8A6"
            />
          </div>

          {/* Row 2 */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <Panel title="Risk Distribution" subtitle="Open findings by severity">
              <RiskDonut score={data.risk_score} distribution={distribution} />
            </Panel>

            <Panel title="Recent Activity">
              <ul className="flex flex-col">
                {data.recent_activity.map((a, i) => {
                  const style = ACTIVITY_STYLES[a.kind] ?? { dot: 'bg-white/40', icon: Activity };
                  const Icon = style.icon;
                  return (
                    <li
                      key={i}
                      className="flex items-center gap-3 border-b border-tline/40 py-3 first:pt-0 last:border-0 last:pb-0"
                    >
                      <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${style.dot} bg-opacity-15`} style={{ backgroundColor: 'rgba(34,211,238,0.12)' }}>
                        <Icon className="h-4 w-4 text-accent" />
                      </span>
                      <p className="min-w-0 flex-1 truncate text-sm text-text-primary">{a.title}</p>
                      {a.is_demo && <SampleBadge />}
                      <span className="shrink-0 text-xs text-text-muted">{a.when}</span>
                    </li>
                  );
                })}
                {data.recent_activity.length === 0 && (
                  <li className="py-6 text-center text-xs text-text-muted">No recent activity in this period.</li>
                )}
              </ul>
            </Panel>
          </div>

          {/* Row 3 */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <Panel title="Top Exposure Categories" subtitle="Share of open findings by category">
              <CategoryBars items={data.category_distribution} />
            </Panel>

            <Panel title={`Risk Trend (Last ${days} Days)`} subtitle="Workspace exposure score over time">
              <RiskTrendChart data={data.risk_trend} />
            </Panel>
          </div>
        </div>
      )}

    </div>
  );
}
