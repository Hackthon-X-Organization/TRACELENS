import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  CalendarPlus,
  Radar,
  Trash2,
} from 'lucide-react';
import PageHeader from '@/components/PageHeader';
import Panel from '@/components/Panel';
import Modal from '@/components/Modal';
import Spinner from '@/components/Spinner';
import EmptyState from '@/components/EmptyState';
import ErrorBanner from '@/components/ErrorBanner';
import { useToast } from '@/context/ToastContext';
import { useWorkspace } from '@/hooks/useWorkspace';
import { assessmentsApi, errMessage, monitoringApi } from '@/services/api';
import type {
  AssessmentOut,
  MonitoringComparison,
  MonitoringInterval,
  MonitoringScheduleOut,
} from '@/types';

function fmtDate(d: string | null): string {
  if (!d) return '—';
  const date = new Date(d);
  return Number.isNaN(date.getTime())
    ? d
    : date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}

function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={() => onChange(!checked)}
      className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors duration-200 ${
        checked ? 'bg-accent2' : 'bg-tline'
      }`}
    >
      <span
        className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform duration-200 ${
          checked ? 'translate-x-6' : 'translate-x-1'
        }`}
      />
    </button>
  );
}

export default function Monitoring() {
  const toast = useToast();
  const { selectedId } = useWorkspace();

  const [schedules, setSchedules] = useState<MonitoringScheduleOut[]>([]);
  const [history, setHistory] = useState<MonitoringComparison[]>([]);
  const [assessments, setAssessments] = useState<AssessmentOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [newAssessment, setNewAssessment] = useState('');
  const [newInterval, setNewInterval] = useState<MonitoringInterval>('weekly');
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [s, h, a] = await Promise.all([
        monitoringApi.listSchedules(),
        monitoringApi.history(selectedId ?? undefined).catch(() => [] as MonitoringComparison[]),
        assessmentsApi.list({ page_size: 50 }).catch(() => [] as AssessmentOut[]),
      ]);
      setSchedules(s);
      setHistory(h);
      setAssessments(a);
    } catch (err) {
      setError(errMessage(err, 'Monitoring data could not be loaded.'));
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  useEffect(() => {
    void load();
  }, [load]);

  const patchSchedule = async (id: string, body: { interval?: MonitoringInterval; active?: boolean }) => {
    try {
      const updated = await monitoringApi.updateSchedule(id, body);
      setSchedules((prev) => prev.map((s) => (s.id === id ? updated : s)));
      toast.success('Schedule updated');
    } catch (err) {
      toast.error('Update failed', errMessage(err));
    }
  };

  const deleteSchedule = async (id: string) => {
    // Contract has PATCH only; disable + remove locally via active=false.
    try {
      const updated = await monitoringApi.updateSchedule(id, { active: false });
      setSchedules((prev) => prev.map((s) => (s.id === id ? updated : s)));
      toast.info('Schedule disabled', 'Re-enable it any time from this page.');
    } catch (err) {
      toast.error('Could not disable schedule', errMessage(err));
    }
  };

  const createSchedule = async () => {
    if (!newAssessment) return;
    setSubmitting(true);
    try {
      const created = await monitoringApi.createSchedule({ assessment_id: newAssessment, interval: newInterval, active: true });
      setSchedules((prev) => [...prev, created]);
      setCreating(false);
      toast.success('Schedule created', `The assessment will be re-scanned ${newInterval}.`);
    } catch (err) {
      toast.error('Could not create schedule', errMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  const intervalOptions = useMemo(() => ['daily', 'weekly', 'monthly'] as MonitoringInterval[], []);

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Monitoring"
        subtitle="Continuous re-scans and score movement over time."
        right={
          <button type="button" onClick={() => { setCreating(true); setNewAssessment(assessments[0]?.id ?? ''); }} className="tl-btn-primary">
            <CalendarPlus className="h-4 w-4" /> New schedule
          </button>
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} className="mb-4" />}

      {/* Schedules */}
      {loading ? (
        <div className="flex justify-center py-16">
          <Spinner size={24} label="Loading monitoring…" />
        </div>
      ) : schedules.length === 0 ? (
        <div className="mb-5">
          <EmptyState
            icon={Radar}
            title="No schedules yet"
            description="Create a schedule so TraceLens re-runs an assessment daily, weekly or monthly and diffs the results."
            action={
              <button type="button" onClick={() => { setCreating(true); setNewAssessment(assessments[0]?.id ?? ''); }} className="tl-btn-primary">
                <CalendarPlus className="h-4 w-4" /> New schedule
              </button>
            }
          />
        </div>
      ) : (
        <div className="mb-6 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {schedules.map((s) => (
            <div key={s.id} className="tl-card px-5 py-4">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-text-primary">{s.assessment_name ?? s.assessment_id}</p>
                  <p className="mt-0.5 text-xs capitalize text-text-secondary">{s.interval} re-scan</p>
                </div>
                <Toggle checked={s.active} onChange={(v) => void patchSchedule(s.id, { active: v })} label={`Toggle schedule ${s.assessment_name ?? ''}`} />
              </div>

              <label className="mt-3 block">
                <span className="sr-only">Interval</span>
                <select
                  className="tl-select !py-1.5 text-xs"
                  value={s.interval}
                  onChange={(e) => void patchSchedule(s.id, { interval: e.target.value as MonitoringInterval })}
                >
                  {intervalOptions.map((i) => (
                    <option key={i} value={i}>
                      Every {i === 'daily' ? 'day' : i}
                    </option>
                  ))}
                </select>
              </label>

              <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
                <div>
                  <dt className="text-text-muted">Next run</dt>
                  <dd className="font-mono text-text-secondary">{fmtDate(s.next_run_at)}</dd>
                </div>
                <div>
                  <dt className="text-text-muted">Last run</dt>
                  <dd className="font-mono text-text-secondary">{fmtDate(s.last_run_at)}</dd>
                </div>
              </dl>

              <div className="mt-3 flex items-center justify-between border-t border-tline/50 pt-3">
                <span className={`text-[11px] font-medium ${s.active ? 'text-success' : 'text-text-muted'}`}>
                  {s.active ? '● Active' : '○ Disabled'}
                </span>
                <button type="button" onClick={() => void deleteSchedule(s.id)} className="inline-flex items-center gap-1 text-[11px] text-text-muted transition-colors hover:text-danger">
                  <Trash2 className="h-3 w-3" /> Disable
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* History */}
      <Panel title="Monitoring history" subtitle="Diffs between the two most recent scheduled runs" bodyClassName="!p-0">
        {history.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={Radar}
              title="No comparison runs yet"
              description="Once a schedule has run twice, comparisons will list new, resolved and unchanged findings."
            />
          </div>
        ) : (
          <div className="scrollbar-thin overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead>
                <tr className="border-b border-tline/70">
                  <th className="tl-table-header px-5 py-3">Assessment</th>
                  <th className="tl-table-header px-4 py-3">Previous</th>
                  <th className="tl-table-header px-4 py-3">Current</th>
                  <th className="tl-table-header px-4 py-3">New</th>
                  <th className="tl-table-header px-4 py-3">Resolved</th>
                  <th className="tl-table-header px-4 py-3">Unchanged</th>
                  <th className="tl-table-header px-5 py-3">Risk movement</th>
                </tr>
              </thead>
              <tbody>
                {history.map((h, i) => {
                  const up = h.score_delta > 0;
                  const flat = h.score_delta === 0;
                  return (
                    <tr key={`${h.assessment_id}-${i}`} className="tl-table-row-hover border-b border-tline/40 last:border-0">
                      <td className="max-w-[220px] truncate px-5 py-3 font-medium text-text-primary">{h.assessment_name}</td>
                      <td className="px-4 py-3 font-mono text-xs text-text-secondary">{fmtDate(h.previous_date)}</td>
                      <td className="px-4 py-3 font-mono text-xs text-text-secondary">{fmtDate(h.current_date)}</td>
                      <td className="px-4 py-3 font-mono text-danger">+{h.new_findings}</td>
                      <td className="px-4 py-3 font-mono text-success">{h.resolved_findings}</td>
                      <td className="px-4 py-3 font-mono text-text-secondary">{h.unchanged_findings}</td>
                      <td className="px-5 py-3">
                        <span
                          className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                            flat
                              ? 'border-tline text-text-secondary'
                              : up
                                ? 'border-danger/50 bg-danger/10 text-danger'
                                : 'border-success/50 bg-success/10 text-success'
                          }`}
                        >
                          {flat ? (
                            <ArrowRight className="h-3 w-3" />
                          ) : up ? (
                            <ArrowUpRight className="h-3 w-3" />
                          ) : (
                            <ArrowDownRight className="h-3 w-3" />
                          )}
                          {flat ? '0' : `${up ? '+' : ''}${h.score_delta}`}
                          <span className="text-text-muted">({h.previous_score} → {h.current_score})</span>
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {/* New schedule modal */}
      <Modal
        open={creating}
        onClose={() => setCreating(false)}
        title="New monitoring schedule"
        footer={
          <div className="flex justify-end gap-2">
            <button type="button" className="tl-btn-ghost" onClick={() => setCreating(false)}>
              Cancel
            </button>
            <button type="button" className="tl-btn-primary" disabled={submitting || !newAssessment} onClick={() => void createSchedule()}>
              {submitting ? 'Creating…' : 'Create schedule'}
            </button>
          </div>
        }
      >
        <label className="block">
          <span className="tl-label">Assessment</span>
          <select className="tl-select" value={newAssessment} onChange={(e) => setNewAssessment(e.target.value)}>
            {assessments.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
            {assessments.length === 0 && <option value="">No assessments available</option>}
          </select>
        </label>
        <label className="mt-3 block">
          <span className="tl-label">Interval</span>
          <select className="tl-select" value={newInterval} onChange={(e) => setNewInterval(e.target.value as MonitoringInterval)}>
            {intervalOptions.map((i) => (
              <option key={i} value={i}>
                {i.charAt(0).toUpperCase() + i.slice(1)}
              </option>
            ))}
          </select>
        </label>
        <p className="mt-3 rounded-lg bg-bg-panel2 px-3 py-2 text-[11px] leading-relaxed text-text-muted">
          The scheduler re-runs the assessment at the chosen interval, deduplicates findings and records the risk
          movement between runs.
        </p>
      </Modal>
    </div>
  );
}
