import { useCallback, useState } from 'react';
import {
  AlertTriangle,
  EyeOff,
  ExternalLink,
  GitBranch,
  ShieldOff,
  Star,
  Wrench,
} from 'lucide-react';
import AssessmentPicker from '@/components/AssessmentPicker';
import RunTargetBar, { OutcomeErrors } from '@/components/RunTargetBar';
import Panel from '@/components/Panel';
import PageHeader from '@/components/PageHeader';
import SampleBadge from '@/components/SampleBadge';
import SeverityBadge from '@/components/SeverityBadge';
import Spinner from '@/components/Spinner';
import ConfidenceBar from '@/components/ConfidenceBar';
import Modal from '@/components/Modal';
import { useToast } from '@/context/ToastContext';
import { useJobPolling } from '@/hooks/useJobPolling';
import { errMessage, findingsApi, remediationApi, scansApi } from '@/services/api';
import type { FindingOut, RepoDetection, RepositoryResults, RemediationPriority, ScanOutcome } from '@/types';

export default function RepositoryExposure() {
  const toast = useToast();
  const [assessmentId, setAssessmentId] = useState<string | null>(null);
  const [target, setTarget] = useState('');
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<ScanOutcome | null>(null);

  const [jobId, setJobId] = useState<string | null>(null);
  const { job } = useJobPolling(jobId, (finished) => {
    setOutcome(finished.result);
    setRunning(false);
    if (finished.status === 'failed') setRunError(finished.error || 'The scan failed.');
  });

  // false-positive modal state
  const [fpDetection, setFpDetection] = useState<RepoDetection | null>(null);
  const [fpReason, setFpReason] = useState('');
  const [fpSubmitting, setFpSubmitting] = useState(false);

  // remediation modal state
  const [remDetection, setRemDetection] = useState<RepoDetection | null>(null);
  const [remPriority, setRemPriority] = useState<RemediationPriority>('high');
  const [remNotes, setRemNotes] = useState('');
  const [remSubmitting, setRemSubmitting] = useState(false);

  const run = useCallback(async () => {
    if (!assessmentId || !target.trim()) return;
    setRunning(true);
    setRunError(null);
    setOutcome(null);
    try {
      const q = await scansApi.run('repository', assessmentId, target.trim());
      setJobId(q.job_id);
    } catch (err) {
      setRunning(false);
      setRunError(errMessage(err, 'The scan could not be queued.'));
    }
  }, [assessmentId, target]);

  const r: RepositoryResults | null = outcome ? (outcome.results as RepositoryResults) : null;
  const detections: RepoDetection[] = r?.detections ?? [];
  const repo = r?.repository;

  const patchFinding = async (findingId: string, status: 'false_positive', reason: string) => {
    setFpSubmitting(true);
    try {
      await findingsApi.update(findingId, { status, false_positive_reason: reason });
      toast.success('Marked as false positive', 'The finding was excluded from active risk.');
      setFpDetection(null);
      setFpReason('');
      setOutcome((prev) => {
        if (!prev) return prev;
        const results = prev.results as RepositoryResults;
        return {
          ...prev,
          results: { ...results, detections: results.detections.filter((d) => d.finding_id !== findingId) },
        };
      });
    } catch (err) {
      toast.error('Update failed', errMessage(err));
    } finally {
      setFpSubmitting(false);
    }
  };

  const createTask = async () => {
    if (!remDetection?.finding_id) return;
    setRemSubmitting(true);
    try {
      await remediationApi.create({
        finding_id: remDetection.finding_id,
        priority: remPriority,
        notes: remNotes || undefined,
      });
      toast.success('Remediation task created', 'Track it in the Remediation Center.');
      setRemDetection(null);
      setRemNotes('');
    } catch (err) {
      toast.error('Could not create task', errMessage(err));
    } finally {
      setRemSubmitting(false);
    }
  };

  const lookupFinding = async (detection: RepoDetection): Promise<FindingOut | null> => {
    if (!assessmentId) return null;
    try {
      const page = await findingsApi.list({ assessment_id: assessmentId, search: detection.file_path, page_size: 10 });
      return page.items.find((f) => f.title.includes(detection.category) || detection.finding_id === f.id) ?? page.items[0] ?? null;
    } catch {
      return null;
    }
  };

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader title="Repository Exposure" subtitle="Detect leaked secrets and sensitive files in public code." />

      <Panel className="mb-5">
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div>
            <span className="tl-label">Assessment</span>
            <AssessmentPicker value={assessmentId} onChange={(_, id) => setAssessmentId(id)} module="repository" />
          </div>
          <div className="lg:col-span-2">
            <span className="tl-label">Repository (owner/repo)</span>
            <RunTargetBar
              target={target}
              onTargetChange={setTarget}
              placeholder="acme-corp/demo-project"
              onRun={() => void run()}
              running={running}
              job={job}
              error={runError}
            />
          </div>
        </div>
      </Panel>

      {running && !outcome && (
        <div className="flex justify-center py-20">
          <Spinner size={26} label="Scanning repository…" />
        </div>
      )}

      {outcome && (
        <div className="flex flex-col gap-5">
          <div className="flex flex-wrap items-center gap-3">
            {outcome.is_demo && <SampleBadge />}
            {outcome.summary && <p className="text-sm text-text-secondary">{outcome.summary}</p>}
            <OutcomeErrors errors={outcome.errors} />
          </div>

          {/* Repo summary */}
          {repo && (
            <div className="tl-card flex flex-wrap items-center gap-x-8 gap-y-3 px-5 py-4">
              <div className="flex items-center gap-3">
                <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-white/[0.06] text-text-primary">
                  <GitBranch className="h-5 w-5" />
                </span>
                <div>
                  <p className="text-sm font-medium text-text-primary">{repo.full_name ?? target}</p>
                  {repo.description && <p className="max-w-md truncate text-xs text-text-secondary">{repo.description}</p>}
                </div>
              </div>
              <span className="flex items-center gap-1.5 text-xs text-text-secondary">
                <Star className="h-3.5 w-3.5 text-warning" /> {repo.stars ?? 0} stars
              </span>
              <span className="text-xs text-text-secondary">
                Language: <span className="text-text-primary">{repo.language ?? '—'}</span>
              </span>
              <span
                className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
                  repo.visibility === 'private'
                    ? 'border-accent2/50 bg-accent2/10 text-blue-400'
                    : 'border-danger/50 bg-danger/10 text-danger'
                }`}
              >
                {repo.visibility ?? 'public'}
              </span>
              {repo.url && (
                <a href={repo.url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1 text-xs text-accent hover:underline">
                  Open repository <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
          )}

          <Panel
            title={`Detections (${detections.length})`}
            subtitle="Snippet values are always masked — TraceLens never stores or displays full secrets."
            bodyClassName="!p-0"
          >
            {detections.length === 0 ? (
              <div className="px-5 py-10 text-center">
                <ShieldOff className="mx-auto mb-3 h-10 w-10 text-success" />
                <p className="text-sm font-medium text-text-primary">No secret patterns detected</p>
                <p className="mt-1 text-xs text-text-secondary">The repository matched none of the configured detection rules.</p>
              </div>
            ) : (
              <div className="scrollbar-thin overflow-x-auto">
                <table className="w-full min-w-[860px] text-sm">
                  <thead>
                    <tr className="border-b border-tline/70">
                      <th className="tl-table-header px-5 py-3">File path</th>
                      <th className="tl-table-header px-4 py-3">Category</th>
                      <th className="tl-table-header px-4 py-3">Line</th>
                      <th className="tl-table-header px-4 py-3">Severity</th>
                      <th className="tl-table-header px-4 py-3">Confidence</th>
                      <th className="tl-table-header px-4 py-3">Masked snippet</th>
                      <th className="tl-table-header px-4 py-3">Source</th>
                      <th className="tl-table-header px-5 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detections.map((d, i) => (
                      <tr key={`${d.file_path}-${i}`} className="tl-table-row-hover border-b border-tline/40 last:border-0">
                        <td className="max-w-[200px] truncate px-5 py-3 font-mono text-xs text-text-primary">{d.file_path}</td>
                        <td className="px-4 py-3 text-xs text-text-secondary capitalize">{d.category.replace(/_/g, ' ')}</td>
                        <td className="px-4 py-3 font-mono text-xs text-text-secondary">{d.line ?? d.line_ref ?? '—'}</td>
                        <td className="px-4 py-3">{d.severity ? <SeverityBadge severity={d.severity} /> : <span className="text-text-muted">—</span>}</td>
                        <td className="w-32 px-4 py-3">
                          <ConfidenceBar value={d.confidence} />
                        </td>
                        <td className="max-w-[220px] px-4 py-3">
                          <code className="block truncate rounded bg-bg-base px-2 py-1 font-mono text-[11px] text-warning">
                            {d.masked_snippet ?? d.snippet ?? '••••'}
                          </code>
                        </td>
                        <td className="px-4 py-3">
                          {d.source_url && (
                            <a href={d.source_url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1 text-xs text-accent hover:underline">
                              link <ExternalLink className="h-3 w-3" />
                            </a>
                          )}
                        </td>
                        <td className="px-5 py-3">
                          <div className="flex items-center justify-end gap-1.5">
                            <button
                              type="button"
                              onClick={async () => {
                                const f = d.finding_id ? null : await lookupFinding(d);
                                const id = d.finding_id ?? f?.id;
                                if (!id) {
                                  toast.error('Finding not found', 'Could not resolve the finding behind this detection.');
                                  return;
                                }
                                setFpDetection({ ...d, finding_id: id });
                                setFpReason('');
                              }}
                              className="tl-btn-ghost !px-2 !py-1 text-[11px]"
                              title="Mark as false positive"
                            >
                              <EyeOff className="h-3 w-3" /> FP
                            </button>
                            <button
                              type="button"
                              onClick={async () => {
                                const f = d.finding_id ? null : await lookupFinding(d);
                                const id = d.finding_id ?? f?.id;
                                if (!id) {
                                  toast.error('Finding not found', 'Could not resolve the finding behind this detection.');
                                  return;
                                }
                                setRemDetection({ ...d, finding_id: id });
                                setRemPriority('high');
                                setRemNotes('');
                              }}
                              className="tl-btn-ghost !px-2 !py-1 text-[11px]"
                              title="Create remediation task"
                            >
                              <Wrench className="h-3 w-3" /> Task
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </div>
      )}

      {!outcome && !running && (
        <div className="flex items-start gap-2.5 rounded-xl border border-tline bg-bg-panel px-4 py-3.5">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-text-muted" />
          <p className="text-xs leading-relaxed text-text-secondary">
            Enter a public repository as <span className="font-mono text-text-primary">owner/repo</span>. TraceLens
            pattern-scans configuration and source files for token-shaped strings and sensitive files. Only masked
            snippets are ever displayed.
          </p>
        </div>
      )}

      {/* False-positive modal */}
      <Modal
        open={fpDetection !== null}
        onClose={() => setFpDetection(null)}
        title="Mark as false positive"
        footer={
          <div className="flex justify-end gap-2">
            <button type="button" className="tl-btn-ghost" onClick={() => setFpDetection(null)}>
              Cancel
            </button>
            <button
              type="button"
              className="tl-btn-primary"
              disabled={fpSubmitting || fpReason.trim().length < 5}
              onClick={() => fpDetection?.finding_id && void patchFinding(fpDetection.finding_id, 'false_positive', fpReason.trim())}
            >
              {fpSubmitting ? 'Saving…' : 'Confirm false positive'}
            </button>
          </div>
        }
      >
        <p className="text-xs leading-relaxed text-text-secondary">
          <span className="font-mono text-text-primary">{fpDetection?.file_path}</span> — the detection will be excluded
          from active risk and from workspace scores. The reason is stored for the audit trail.
        </p>
        <label className="mt-4 block">
          <span className="tl-label">Reason (required)</span>
          <textarea
            className="tl-input min-h-[80px] resize-y"
            value={fpReason}
            onChange={(e) => setFpReason(e.target.value)}
            placeholder="e.g. Test fixture token rotated out in 2024; pattern matched a non-credential string…"
          />
        </label>
      </Modal>

      {/* Remediation task modal */}
      <Modal
        open={remDetection !== null}
        onClose={() => setRemDetection(null)}
        title="Create remediation task"
        footer={
          <div className="flex justify-end gap-2">
            <button type="button" className="tl-btn-ghost" onClick={() => setRemDetection(null)}>
              Cancel
            </button>
            <button type="button" className="tl-btn-primary" disabled={remSubmitting} onClick={() => void createTask()}>
              {remSubmitting ? 'Creating…' : 'Create task'}
            </button>
          </div>
        }
      >
        <dl className="grid grid-cols-2 gap-3 text-sm">
          <div>
            <dt className="text-xs text-text-muted">File</dt>
            <dd className="truncate font-mono text-xs text-text-primary">{remDetection?.file_path}</dd>
          </div>
          <div>
            <dt className="text-xs text-text-muted">Category</dt>
            <dd className="text-text-primary">{remDetection?.category}</dd>
          </div>
        </dl>
        <label className="mt-4 block">
          <span className="tl-label">Priority</span>
          <select className="tl-select" value={remPriority} onChange={(e) => setRemPriority(e.target.value as RemediationPriority)}>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </label>
        <label className="mt-3 block">
          <span className="tl-label">Notes</span>
          <textarea
            className="tl-input min-h-[70px] resize-y"
            value={remNotes}
            onChange={(e) => setRemNotes(e.target.value)}
            placeholder="Plan, owner or ticket reference…"
          />
        </label>
      </Modal>
    </div>
  );
}
