import { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  CalendarDays,
  CheckCircle2,
  FileText,
  Flag,
  FileDown,
  UserPlus,
  XCircle,
  ClipboardCheck,
} from 'lucide-react';
import AssessmentPicker from '@/components/AssessmentPicker';
import PageHeader from '@/components/PageHeader';
import Panel from '@/components/Panel';
import Tabs from '@/components/Tabs';
import SeverityBadge from '@/components/SeverityBadge';
import StatusBadge from '@/components/StatusBadge';
import SampleBadge from '@/components/SampleBadge';
import Modal from '@/components/Modal';
import Spinner from '@/components/Spinner';
import EmptyState from '@/components/EmptyState';
import ErrorBanner from '@/components/ErrorBanner';
import { useToast } from '@/context/ToastContext';
import { useAuth } from '@/context/AuthContext';
import { useWorkspace } from '@/hooks/useWorkspace';
import {
  assessmentsApi,
  downloadBlob,
  errMessage,
  remediationApi,
  reportsApi,
  usersApi,
} from '@/services/api';
import type {
  AssessmentOut,
  RemediationPriority,
  RemediationTaskOut,
  ReportOut,
  UserOut,
  VerificationOut,
} from '@/types';

const TABS = [
  { id: 'open', label: 'Open' },
  { id: 'in_progress', label: 'In Progress' },
  { id: 'resolved', label: 'Resolved' },
  { id: 'accepted_risk', label: 'Accepted Risk' },
];

function fmtDate(d: string | null): string {
  if (!d) return '—';
  const date = new Date(d);
  return Number.isNaN(date.getTime())
    ? d
    : date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}

export default function RemediationCenter() {
  const [params] = useSearchParams();
  const toast = useToast();
  const { user } = useAuth();
  const { selectedId } = useWorkspace();

  const [assessmentId, setAssessmentId] = useState<string | null>(params.get('assessment'));
  const [tasks, setTasks] = useState<RemediationTaskOut[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState('open');

  const [users, setUsers] = useState<UserOut[]>([]);

  // assign modal
  const [assignTarget, setAssignTarget] = useState<RemediationTaskOut | null>(null);
  const [assignCreateFinding, setAssignCreateFinding] = useState<string | null>(null);
  const [assigneeId, setAssigneeId] = useState('');
  const [priority, setPriority] = useState<RemediationPriority>('high');
  const [dueDate, setDueDate] = useState('');
  const [notes, setNotes] = useState('');
  const [assignSubmitting, setAssignSubmitting] = useState(false);

  // verification
  const [verifying, setVerifying] = useState<string | null>(null);
  const [verification, setVerification] = useState<VerificationOut | null>(null);
  const [verifyTask, setVerifyTask] = useState<RemediationTaskOut | null>(null);

  // report
  const [reportAssessmentId, setReportAssessmentId] = useState<string | null>(null);
  const [assessments, setAssessments] = useState<AssessmentOut[]>([]);
  const [generating, setGenerating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await remediationApi.list({
        assessment_id: assessmentId ?? undefined,
        workspace_id: assessmentId ? undefined : (selectedId ?? undefined),
      });
      setTasks(list);
    } catch (err) {
      setError(errMessage(err, 'Remediation tasks could not be loaded.'));
    } finally {
      setLoading(false);
    }
  }, [assessmentId, selectedId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    assessmentsApi
      .list({ page_size: 50 })
      .then((list) => {
        setAssessments(list);
        setReportAssessmentId((prev) => prev ?? assessmentId ?? list[0]?.id ?? null);
      })
      .catch(() => setAssessments([]));
    if (user?.role === 'administrator') {
      usersApi
        .list()
        .then(setUsers)
        .catch(() => setUsers([]));
    } else {
      setUsers([]);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.role]);

  const counts = useMemo(() => {
    const c: Record<string, number> = { open: 0, in_progress: 0, resolved: 0, accepted_risk: 0 };
    for (const t of tasks) c[t.status] = (c[t.status] ?? 0) + 1;
    return c;
  }, [tasks]);

  const visible = useMemo(() => tasks.filter((t) => t.status === tab), [tasks, tab]);

  const openAssign = (task: RemediationTaskOut | null, createFindingId?: string) => {
    setAssignTarget(task);
    setAssignCreateFinding(createFindingId ?? null);
    setAssigneeId(task?.assignee_id ?? '');
    setPriority((task?.priority as RemediationPriority) ?? 'high');
    setDueDate(task?.due_date ? task.due_date.slice(0, 10) : '');
    setNotes(task?.notes ?? '');
  };

  const submitAssign = async () => {
    setAssignSubmitting(true);
    try {
      const payload = {
        assignee_id: assigneeId || null,
        priority,
        due_date: dueDate || undefined,
        notes: notes || undefined,
      };
      if (assignTarget) {
        await remediationApi.update(assignTarget.id, payload);
        toast.success('Task updated', 'The remediation task was reassigned.');
      } else if (assignCreateFinding) {
        await remediationApi.create({ finding_id: assignCreateFinding, ...payload, priority });
        toast.success('Task created', 'The finding now has a remediation task.');
      }
      setAssignTarget(null);
      setAssignCreateFinding(null);
      void load();
    } catch (err) {
      toast.error('Could not save the task', errMessage(err));
    } finally {
      setAssignSubmitting(false);
    }
  };

  const verify = async (task: RemediationTaskOut) => {
    setVerifying(task.id);
    setVerifyTask(task);
    try {
      const result = await remediationApi.verify(task.id);
      if (result.verification_status === 'verified') {
        toast.success(
          'Remediation Verified!',
          'The exposure has been confirmed as resolved.',
          { label: 'View Details', onClick: () => setVerification(result) },
        );
        void load();
      } else {
        toast.error('Verification failed', result.detail || 'The source check reports the exposure is still present.');
      }
    } catch (err) {
      toast.error('Verification error', errMessage(err));
    } finally {
      setVerifying(null);
    }
  };

  const generatePdf = async () => {
    if (!reportAssessmentId) {
      toast.error('No assessment selected', 'Choose an assessment for the report first.');
      return;
    }
    setGenerating(true);
    try {
      const report: ReportOut = await reportsApi.generate({ assessment_id: reportAssessmentId, format: 'pdf' });
      const blob = await reportsApi.download(report.id);
      downloadBlob(blob, `tracelens-report-${report.id.slice(0, 8)}.pdf`);
      toast.success('Report generated', 'The PDF was downloaded with the TraceLens branding.');
    } catch (err) {
      toast.error('Report failed', errMessage(err));
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl">
      <PageHeader
        title="Remediation Center"
        subtitle="Manage and verify the resolution of security findings."
      />

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[1fr_300px]">
        <div className="min-w-0">
          {/* Assessment filter */}
          <div className="mb-4 w-full max-w-md">
            <span className="tl-label">Assessment</span>
            <AssessmentPicker value={assessmentId} onChange={(_, id) => setAssessmentId(id)} />
            {!assessmentId && <p className="mt-1 text-[11px] text-text-muted">Showing tasks across the whole workspace.</p>}
          </div>

          <Tabs
            tabs={TABS.map((t) => ({ id: t.id, label: `${t.label} (${counts[t.id] ?? 0})` }))}
            active={tab}
            onChange={setTab}
            className="mb-4"
          />

          {error && <ErrorBanner message={error} onRetry={load} className="mb-4" />}

          <Panel bodyClassName="!p-0">
            {loading ? (
              <div className="flex justify-center py-16">
                <Spinner size={24} label="Loading tasks…" />
              </div>
            ) : visible.length === 0 ? (
              <div className="p-5">
                <EmptyState
                  icon={ClipboardCheck}
                  title={`No ${TABS.find((t) => t.id === tab)?.label.toLowerCase()} tasks`}
                  description="Create tasks from findings or the Repository Exposure page; they will show up here."
                />
              </div>
            ) : (
              <div className="scrollbar-thin overflow-x-auto">
                <table className="w-full min-w-[780px] text-sm">
                  <thead>
                    <tr className="border-b border-tline/70">
                      <th className="tl-table-header px-5 py-3">Finding</th>
                      <th className="tl-table-header px-4 py-3">Severity</th>
                      <th className="tl-table-header px-4 py-3">Status</th>
                      <th className="tl-table-header px-4 py-3">Assigned To</th>
                      <th className="tl-table-header px-4 py-3">Due Date</th>
                      <th className="tl-table-header px-5 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {visible.map((t) => (
                      <tr key={t.id} className="tl-table-row-hover border-b border-tline/40 last:border-0">
                        <td className="max-w-[280px] px-5 py-3">
                          <p className="truncate font-medium text-text-primary">
                            {t.finding?.is_demo && <SampleBadge className="mr-1.5" />}
                            {t.finding?.title ?? t.finding_id}
                          </p>
                          {t.notes && <p className="truncate text-[11px] text-text-muted">{t.notes}</p>}
                        </td>
                        <td className="px-4 py-3">{t.finding?.severity ? <SeverityBadge severity={t.finding.severity} /> : '—'}</td>
                        <td className="px-4 py-3">
                          <StatusBadge status={t.status} />
                        </td>
                        <td className="px-4 py-3 text-text-secondary">
                          {t.assignee_name ?? (t.assignee_id ? users.find((u) => u.id === t.assignee_id)?.full_name ?? '—' : '—')}
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-text-secondary">{fmtDate(t.due_date)}</td>
                        <td className="px-5 py-3">
                          <div className="flex items-center justify-end gap-1.5">
                            <button type="button" onClick={() => openAssign(t)} className="tl-btn-ghost !px-2 !py-1 text-[11px]">
                              <UserPlus className="h-3 w-3" /> Assign
                            </button>
                            <button
                              type="button"
                              onClick={() => void verify(t)}
                              disabled={verifying === t.id}
                              className="tl-btn-ghost !px-2 !py-1 text-[11px] !text-success !border-success/40"
                              title="Re-run the source check to verify remediation"
                            >
                              {verifying === t.id ? <Spinner size={12} /> : <CheckCircle2 className="h-3 w-3" />} Verify
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setTasks((prev) => prev.map((x) => (x.id === t.id ? { ...x, status: 'accepted_risk' } : x)));
                                void remediationApi
                                  .update(t.id, { status: 'accepted_risk' })
                                  .then(() => void load())
                                  .catch((err) => toast.error('Could not accept risk', errMessage(err)));
                              }}
                              className="tl-btn-ghost !px-2 !py-1 text-[11px]"
                              title="Accept risk"
                            >
                              <Flag className="h-3 w-3" /> Accept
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

        {/* Generate report card */}
        <aside className="h-fit xl:sticky xl:top-20">
          <div
            className="rounded-xl border border-accent2/40 bg-gradient-to-b from-[#12203A] to-[#0C1626] px-5 py-6 text-center shadow-panel"
            style={{ borderColor: 'rgba(37,99,235,0.35)' }}
          >
            <span className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-xl bg-accent2/15" style={{ backgroundColor: 'rgba(37,99,235,0.18)' }}>
              <FileText className="h-7 w-7 text-blue-400" />
            </span>
            <h3 className="text-base font-semibold text-text-primary">Generate Report</h3>
            <p className="mt-1 text-xs leading-relaxed text-text-secondary">
              Create a professional security report for the selected assessment.
            </p>
            <div className="mt-4 text-left">
              <span className="tl-label">Assessment</span>
              <select
                className="tl-select"
                value={reportAssessmentId ?? ''}
                onChange={(e) => setReportAssessmentId(e.target.value)}
              >
                {assessments.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
                {assessments.length === 0 && <option value="">No assessments</option>}
              </select>
            </div>
            <button type="button" onClick={() => void generatePdf()} disabled={generating || assessments.length === 0} className="tl-btn-primary mt-4 w-full">
              {generating ? <Spinner size={14} /> : <FileDown className="h-4 w-4" />}
              {generating ? 'Generating…' : 'Generate PDF'}
            </button>
          </div>

          <div className="mt-5 flex items-start gap-2.5 rounded-xl border border-tline bg-bg-panel px-4 py-3">
            <CalendarDays className="mt-0.5 h-4 w-4 shrink-0 text-text-muted" />
            <p className="text-[11px] leading-relaxed text-text-muted">
              Verified tasks re-run the original detection check. Only a passing re-check marks the finding remediated.
            </p>
          </div>
        </aside>
      </div>

      {/* Assign / create modal */}
      <Modal
        open={assignTarget !== null || assignCreateFinding !== null}
        onClose={() => {
          setAssignTarget(null);
          setAssignCreateFinding(null);
        }}
        title={assignTarget ? 'Assign remediation task' : 'Create remediation task'}
        footer={
          <div className="flex justify-end gap-2">
            <button
              type="button"
              className="tl-btn-ghost"
              onClick={() => {
                setAssignTarget(null);
                setAssignCreateFinding(null);
              }}
            >
              Cancel
            </button>
            <button type="button" className="tl-btn-primary" disabled={assignSubmitting} onClick={() => void submitAssign()}>
              {assignSubmitting ? 'Saving…' : 'Save'}
            </button>
          </div>
        }
      >
        <label className="block">
          <span className="tl-label">Assignee</span>
          <select className="tl-select" value={assigneeId} onChange={(e) => setAssigneeId(e.target.value)} disabled={users.length === 0}>
            <option value="">Unassigned</option>
            {users.map((u) => (
              <option key={u.id} value={u.id}>
                {u.full_name} ({u.role.replace(/_/g, ' ')})
              </option>
            ))}
            {users.length === 0 && assignTarget?.assignee_name && (
              <option value={assignTarget.assignee_id ?? ''}>{assignTarget.assignee_name}</option>
            )}
          </select>
          {users.length === 0 && (
            <span className="mt-1 block text-[11px] text-text-muted">Only administrators can list org users.</span>
          )}
        </label>
        <label className="mt-3 block">
          <span className="tl-label">Priority</span>
          <select className="tl-select" value={priority} onChange={(e) => setPriority(e.target.value as RemediationPriority)}>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </label>
        <label className="mt-3 block">
          <span className="tl-label">Due date</span>
          <input type="date" className="tl-input" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
        </label>
        <label className="mt-3 block">
          <span className="tl-label">Notes</span>
          <textarea className="tl-input min-h-[70px] resize-y" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Plan, ticket reference, context…" />
        </label>
      </Modal>

      {/* Before/after verification modal */}
      <Modal open={verification !== null} onClose={() => setVerification(null)} title="Verification details" width="max-w-xl">
        {verification && verifyTask && (
          <div className="flex flex-col gap-4">
            <div className="flex items-center gap-3">
              {verification.verification_status === 'verified' ? (
                <span className="flex h-10 w-10 items-center justify-center rounded-full bg-success/15" style={{ backgroundColor: 'rgba(34,197,94,0.15)' }}>
                  <CheckCircle2 className="h-5 w-5 text-success" />
                </span>
              ) : (
                <span className="flex h-10 w-10 items-center justify-center rounded-full bg-danger/15" style={{ backgroundColor: 'rgba(239,68,68,0.15)' }}>
                  <XCircle className="h-5 w-5 text-danger" />
                </span>
              )}
              <div>
                <p className="text-sm font-semibold capitalize text-text-primary">{verification.verification_status.replace(/_/g, ' ')}</p>
                <p className="text-xs text-text-secondary">{verification.detail}</p>
              </div>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="rounded-xl border border-danger/40 bg-danger/[0.07] px-4 py-3">
                <p className="text-xs font-semibold uppercase tracking-wider text-danger">Before</p>
                <p className="mt-1.5 text-xs leading-relaxed text-text-secondary">
                  {verifyTask.finding?.title ?? verifyTask.finding_id}
                </p>
                <p className="mt-1 text-[11px] text-text-muted">Exposure detected and tracked as an open finding.</p>
              </div>
              <div className="rounded-xl border border-success/40 bg-success/[0.07] px-4 py-3">
                <p className="text-xs font-semibold uppercase tracking-wider text-success">After</p>
                <pre className="mt-1.5 max-h-40 overflow-auto whitespace-pre-wrap break-all font-mono text-[11px] leading-relaxed text-text-secondary scrollbar-thin">
                  {verification.after_snapshot ? JSON.stringify(verification.after_snapshot, null, 2) : 'Source check passed — no residual exposure detected.'}
                </pre>
              </div>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
