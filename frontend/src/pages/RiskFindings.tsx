import { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, ExternalLink, Filter, ShieldCheck } from 'lucide-react';
import AssessmentPicker from '@/components/AssessmentPicker';
import PageHeader from '@/components/PageHeader';
import Panel from '@/components/Panel';
import SearchInput from '@/components/SearchInput';
import SeverityBadge from '@/components/SeverityBadge';
import StatusBadge from '@/components/StatusBadge';
import SampleBadge from '@/components/SampleBadge';
import ConfidenceBar from '@/components/ConfidenceBar';
import Modal from '@/components/Modal';
import Spinner from '@/components/Spinner';
import EmptyState from '@/components/EmptyState';
import ErrorBanner from '@/components/ErrorBanner';
import { useToast } from '@/context/ToastContext';
import { useWorkspace } from '@/hooks/useWorkspace';
import { errMessage, findingsApi, mitreApi } from '@/services/api';
import {
  MODULE_LABELS,
  SEVERITY_COLORS,
  SEVERITY_ORDER,
  type FindingDetail,
  type FindingOut,
  type FindingStatus,
  type MitreItem,
  type ScanModule,
  type Severity,
} from '@/types';

const STATUS_OPTIONS: { value: FindingStatus; label: string }[] = [
  { value: 'new', label: 'New' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'remediated', label: 'Resolved' },
  { value: 'false_positive', label: 'False Positive' },
  { value: 'accepted_risk', label: 'Accepted Risk' },
];

export default function RiskFindings() {
  const [params] = useSearchParams();
  const toast = useToast();
  const { selectedId } = useWorkspace();

  const [assessmentId, setAssessmentId] = useState<string | null>(params.get('assessment'));
  const [severities, setSeverities] = useState<Set<Severity>>(new Set());
  const [status, setStatus] = useState('');
  const [category, setCategory] = useState('');
  const [module, setModule] = useState('');
  const [search, setSearch] = useState(params.get('search') ?? '');

  const [items, setItems] = useState<FindingOut[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // detail modal
  const [detail, setDetail] = useState<FindingDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [mitre, setMitre] = useState<MitreItem[]>([]);
  const [mitreDisclaimer, setMitreDisclaimer] = useState('');

  // false positive reason modal
  const [fpTarget, setFpTarget] = useState<FindingOut | null>(null);
  const [fpReason, setFpReason] = useState('');
  const [fpSubmitting, setFpSubmitting] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const page = await findingsApi.list({
        assessment_id: assessmentId ?? undefined,
        workspace_id: assessmentId ? undefined : (selectedId ?? undefined),
        severity: severities.size > 0 ? Array.from(severities).join(',') : undefined,
        status: status || undefined,
        category: category || undefined,
        module: module || undefined,
        search: search || undefined,
        page_size: 100,
      });
      setItems(page.items);
      setTotal(page.total);
    } catch (err) {
      setError(errMessage(err, 'Findings could not be loaded.'));
    } finally {
      setLoading(false);
    }
  }, [assessmentId, selectedId, severities, status, category, module, search]);

  useEffect(() => {
    void load();
  }, [load]);

  const categoryOptions = useMemo(() => {
    if (!assessmentId) return [];
    const all = new Set<string>();
    for (const f of items) all.add(f.category);
    return Array.from(all).sort();
  }, [items, assessmentId]);

  const counts = useMemo(() => {
    const c: Record<string, number> = { critical: 0, high: 0, medium: 0, low: 0, info: 0 };
    for (const f of items) c[f.severity] = (c[f.severity] ?? 0) + 1;
    return c;
  }, [items]);

  const toggleSeverity = (sev: Severity) => {
    setSeverities((prev) => {
      const next = new Set(prev);
      if (next.has(sev)) next.delete(sev);
      else next.add(sev);
      return next;
    });
  };

  const openDetail = async (f: FindingOut) => {
    setDetailLoading(true);
    setDetail(null);
    try {
      const [d, m] = await Promise.all([
        findingsApi.get(f.id),
        mitreApi.map(f.assessment_id).catch(() => ({ disclaimer: '', items: [] })),
      ]);
      setDetail(d);
      setMitre((m.items ?? []).filter((item) => item.finding_id === f.id));
      setMitreDisclaimer(m.disclaimer ?? '');
    } catch (err) {
      toast.error('Could not open finding', errMessage(err));
    } finally {
      setDetailLoading(false);
    }
  };

  const patchStatus = async (f: FindingOut, next: FindingStatus) => {
    if (next === 'false_positive') {
      setFpTarget(f);
      setFpReason('');
      return;
    }
    try {
      const updated = await findingsApi.update(f.id, { status: next });
      setItems((prev) => prev.map((x) => (x.id === f.id ? { ...x, status: updated.status } : x)));
      toast.success('Status updated', `“${f.title.slice(0, 48)}…” is now ${STATUS_OPTIONS.find((s) => s.value === next)?.label}.`);
    } catch (err) {
      toast.error('Update failed', errMessage(err));
    }
  };

  const confirmFalsePositive = async () => {
    if (!fpTarget) return;
    setFpSubmitting(true);
    try {
      const updated = await findingsApi.update(fpTarget.id, { status: 'false_positive', false_positive_reason: fpReason.trim() });
      setItems((prev) => prev.map((x) => (x.id === fpTarget.id ? { ...x, status: updated.status } : x)));
      toast.success('Marked as false positive', 'The reason was recorded for the audit trail.');
      setFpTarget(null);
    } catch (err) {
      toast.error('Update failed', errMessage(err));
    } finally {
      setFpSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl">
      <PageHeader title="Risk Findings" subtitle="Triage, review and track every detected exposure." />

      {/* Filter bar */}
      <Panel className="mb-4">
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-4 lg:grid-cols-5">
            <div className="md:col-span-2">
              <span className="tl-label">Assessment</span>
              <AssessmentPicker value={assessmentId} onChange={(_, id) => setAssessmentId(id)} />
              {!assessmentId && <p className="mt-1 text-[11px] text-text-muted">No assessment selected — showing the whole workspace.</p>}
            </div>
            <div>
              <span className="tl-label">Status</span>
              <select className="tl-select" value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="">All statuses</option>
                {STATUS_OPTIONS.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <span className="tl-label">Category</span>
              <select className="tl-select" value={category} onChange={(e) => setCategory(e.target.value)}>
                <option value="">All categories</option>
                {categoryOptions.map((c) => (
                  <option key={c} value={c}>
                    {c.replace(/_/g, ' ')}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <span className="tl-label">Module</span>
              <select className="tl-select" value={module} onChange={(e) => setModule(e.target.value)}>
                <option value="">All modules</option>
                {(Object.keys(MODULE_LABELS) as ScanModule[]).map((m) => (
                  <option key={m} value={m}>
                    {MODULE_LABELS[m]}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className="flex items-center gap-1.5 text-xs text-text-muted">
              <Filter className="h-3.5 w-3.5" /> Severity:
            </span>
            {SEVERITY_ORDER.map((sev) => {
              const active = severities.has(sev);
              const color = SEVERITY_COLORS[sev];
              return (
                <button
                  key={sev}
                  type="button"
                  onClick={() => toggleSeverity(sev)}
                  className="inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium capitalize transition-all duration-200"
                  style={{
                    borderColor: active ? color : '#16283F',
                    backgroundColor: active ? `${color}26` : 'transparent',
                    color: active ? color : '#8CA3C3',
                  }}
                >
                  <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: color }} />
                  {sev}
                </button>
              );
            })}
            <SearchInput value={search} onChange={setSearch} placeholder="Search titles…" className="ml-auto w-64" />
          </div>
        </div>
      </Panel>

      {/* Counts row */}
      <div className="mb-4 flex flex-wrap items-center gap-2.5">
        <span className="rounded-lg border border-tline bg-bg-panel px-3 py-1.5 text-xs text-text-primary">
          <span className="font-mono font-semibold">{total}</span> <span className="text-text-muted">total</span>
        </span>
        {SEVERITY_ORDER.map((sev) => (
          <span key={sev} className="inline-flex items-center gap-1.5 rounded-lg border border-tline bg-bg-panel px-3 py-1.5 text-xs">
            <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: SEVERITY_COLORS[sev] }} />
            <span className="capitalize text-text-secondary">{sev}</span>
            <span className="font-mono text-text-primary">{counts[sev] ?? 0}</span>
          </span>
        ))}
      </div>

      {error && <ErrorBanner message={error} onRetry={load} className="mb-4" />}

      <Panel bodyClassName="!p-0">
        {loading ? (
          <div className="flex justify-center py-16">
            <Spinner size={24} label="Loading findings…" />
          </div>
        ) : items.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={ShieldCheck}
              title="No findings match the filters"
              description="Adjust severity chips, status or search — or run an assessment to generate findings."
            />
          </div>
        ) : (
          <div className="scrollbar-thin overflow-x-auto">
            <table className="w-full min-w-[880px] text-sm">
              <thead>
                <tr className="border-b border-tline/70">
                  <th className="tl-table-header px-5 py-3">Finding</th>
                  <th className="tl-table-header px-4 py-3">Severity</th>
                  <th className="tl-table-header px-4 py-3">Category</th>
                  <th className="tl-table-header px-4 py-3">Confidence</th>
                  <th className="tl-table-header px-4 py-3">Status</th>
                  <th className="tl-table-header px-4 py-3">Detected</th>
                  <th className="tl-table-header px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map((f) => (
                  <tr key={f.id} className="tl-table-row-hover border-b border-tline/40 last:border-0">
                    <td className="max-w-[300px] px-5 py-3">
                      <p className="truncate font-medium text-text-primary">
                        {f.is_demo && <SampleBadge className="mr-1.5" />}
                        {f.title}
                      </p>
                      <p className="truncate text-[11px] text-text-muted">{MODULE_LABELS[f.module as ScanModule] ?? f.module}</p>
                    </td>
                    <td className="px-4 py-3">
                      <SeverityBadge severity={f.severity} />
                    </td>
                    <td className="px-4 py-3 text-xs capitalize text-text-secondary">{f.category.replace(/_/g, ' ')}</td>
                    <td className="w-32 px-4 py-3">
                      <ConfidenceBar value={f.confidence} showLabel={false} />
                    </td>
                    <td className="px-4 py-3">
                      <select
                        className="tl-select !py-1 text-xs"
                        value={f.status}
                        onChange={(e) => void patchStatus(f, e.target.value as FindingStatus)}
                        aria-label={`Status for ${f.title}`}
                      >
                        {STATUS_OPTIONS.map((s) => (
                          <option key={s.value} value={s.value}>
                            {s.label}
                          </option>
                        ))}
                      </select>
                      <span className="sr-only">
                        <StatusBadge status={f.status} />
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-text-secondary">{f.detection_date.slice(0, 10)}</td>
                    <td className="px-5 py-3 text-right">
                      <button type="button" onClick={() => void openDetail(f)} className="text-xs font-medium text-accent hover:underline">
                        View
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {/* Detail modal */}
      <Modal open={detailLoading || detail !== null} onClose={() => { setDetail(null); setDetailLoading(false); }} title="Finding detail" width="max-w-2xl">
        {detailLoading ? (
          <div className="flex justify-center py-10">
            <Spinner size={24} />
          </div>
        ) : detail ? (
          <div className="flex flex-col gap-4">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <SeverityBadge severity={detail.severity} />
                <StatusBadge status={detail.status} />
                <span className="rounded-full border border-tline px-2.5 py-0.5 text-[11px] capitalize text-text-secondary">
                  {detail.category.replace(/_/g, ' ')}
                </span>
                {detail.is_demo && <SampleBadge />}
              </div>
              <h3 className="mt-3 text-base font-semibold text-text-primary">{detail.title}</h3>
              <p className="mt-1.5 text-xs text-text-muted">
                Detected {detail.detection_date.slice(0, 10)} · Module {MODULE_LABELS[detail.module as ScanModule] ?? detail.module} · Confidence {detail.confidence}%
              </p>
            </div>

            <section>
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wider text-text-secondary">Description</h4>
              <p className="text-sm leading-relaxed text-text-secondary">{detail.description}</p>
            </section>

            <section>
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wider text-text-secondary">Impact</h4>
              <p className="text-sm leading-relaxed text-text-secondary">{detail.impact}</p>
            </section>

            <section>
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wider text-text-secondary">Evidence summary</h4>
              <p className="rounded-lg bg-bg-panel2 px-3 py-2 font-mono text-xs leading-relaxed text-text-primary">{detail.evidence_summary}</p>
              {detail.source_url && (
                <a href={detail.source_url} target="_blank" rel="noreferrer noopener" className="mt-2 inline-flex items-center gap-1 text-xs text-accent hover:underline">
                  Source <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </section>

            {detail.evidence.length > 0 && (
              <section>
                <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-text-secondary">Evidence ({detail.evidence.length})</h4>
                <ul className="flex flex-col gap-1.5">
                  {detail.evidence.slice(0, 8).map((ev, i) => (
                    <li key={i} className="rounded-lg bg-bg-panel2 px-3 py-2 font-mono text-[11px] leading-relaxed text-text-secondary">
                      {ev.content}
                    </li>
                  ))}
                </ul>
              </section>
            )}

            <section>
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wider text-text-secondary">Remediation recommendation</h4>
              <p className="rounded-lg border border-success/30 bg-success/[0.07] px-3 py-2 text-sm leading-relaxed text-text-secondary">
                {detail.remediation_recommendation}
              </p>
            </section>

            <section>
              <h4 className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-text-secondary">
                <AlertTriangle className="h-3.5 w-3.5 text-warning" /> MITRE ATT&CK mapping
              </h4>
              {mitre.length > 0 ? (
                <ul className="flex flex-wrap gap-2">
                  {mitre.map((m, i) => (
                    <li key={i} className="rounded-lg border border-tline bg-bg-panel2 px-3 py-1.5 text-xs">
                      <span className="font-mono text-accent">{m.technique_id}</span>{' '}
                      <span className="text-text-primary">{m.technique_name}</span>
                      <span className="ml-1.5 text-text-muted">· {m.tactic}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-text-muted">No ATT&CK techniques mapped for this finding.</p>
              )}
              {mitreDisclaimer && (
                <p className="mt-2 text-[10px] italic leading-relaxed text-text-muted">{mitreDisclaimer}</p>
              )}
            </section>

            {detail.remediation_task && (
              <section className="rounded-lg border border-accent/40 bg-accent/[0.06] px-3 py-2.5 text-xs text-text-secondary">
                Remediation task exists — status <span className="font-medium text-text-primary">{detail.remediation_task.status}</span>
                {detail.remediation_task.assignee_name ? ` · assigned to ${detail.remediation_task.assignee_name}` : ''}.
              </section>
            )}
          </div>
        ) : null}
      </Modal>

      {/* False positive reason modal */}
      <Modal
        open={fpTarget !== null}
        onClose={() => setFpTarget(null)}
        title="Mark as false positive"
        footer={
          <div className="flex justify-end gap-2">
            <button type="button" className="tl-btn-ghost" onClick={() => setFpTarget(null)}>
              Cancel
            </button>
            <button
              type="button"
              className="tl-btn-primary"
              disabled={fpSubmitting || fpReason.trim().length < 5}
              onClick={() => void confirmFalsePositive()}
            >
              {fpSubmitting ? 'Saving…' : 'Confirm'}
            </button>
          </div>
        }
      >
        <p className="text-xs leading-relaxed text-text-secondary">
          “{fpTarget?.title}” will be excluded from active risk. A reason is required and recorded in the audit log.
        </p>
        <label className="mt-4 block">
          <span className="tl-label">Reason</span>
          <textarea
            className="tl-input min-h-[80px] resize-y"
            value={fpReason}
            onChange={(e) => setFpReason(e.target.value)}
            placeholder="Why is this detection a false positive?"
          />
        </label>
      </Modal>
    </div>
  );
}
