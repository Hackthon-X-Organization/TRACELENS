import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  Check,
  ClipboardList,
  Crosshair,
  FileUp,
  Fingerprint,
  Globe,
  Github,
  Info,
  MailWarning,
  Play,
  ScrollText,
  ShieldCheck,
  UserSearch,
  Wrench,
  X,
} from 'lucide-react';
import Stepper from '@/components/Stepper';
import Panel from '@/components/Panel';
import Spinner from '@/components/Spinner';
import StatusBadge from '@/components/StatusBadge';
import SeverityBadge from '@/components/SeverityBadge';
import TagsInput from '@/components/TagsInput';
import Modal from '@/components/Modal';
import EmptyState from '@/components/EmptyState';
import SampleBadge from '@/components/SampleBadge';
import CircularProgressRing from '@/components/CircularProgressRing';
import PageHeader from '@/components/PageHeader';
import { useWorkspace } from '@/hooks/useWorkspace';
import { useToast } from '@/context/ToastContext';
import { assessmentsApi, scansApi, findingsApi, riskApi, errMessage } from '@/services/api';
import {
  MODULE_LABELS,
  type AssessmentCreate,
  type AssessmentOut,
  type AssessmentStatusOut,
  type FindingOut,
  type RiskSummary,
  type ScanJobOut,
  type ScanModule,
} from '@/types';

const MODULE_META: Record<ScanModule, { icon: typeof Globe; description: string }> = {
  username: { icon: UserSearch, description: 'Enumerate public platform profiles using the same username.' },
  email: { icon: MailWarning, description: 'Check an address against known public breach records.' },
  domain: { icon: Globe, description: 'DNS, mail security, certificates, subdomains and tech fingerprints.' },
  repository: { icon: Github, description: 'Detect leaked secrets and sensitive files in public code.' },
  footprint: { icon: Fingerprint, description: 'Cross-platform footprint of a person or a company.' },
};

const STEPS = ['Define Scope', 'Select Modules', 'Scanning', 'Review Results'];

interface QueuedJob {
  module: ScanModule;
  target: string;
  jobId: string | null;
  error: string | null;
}

type Phase = 'form' | 'review' | 'scanning' | 'results';

const emptyForm = {
  name: '',
  client_org: '',
  assessment_type: 'org_owned' as AssessmentCreate['assessment_type'],
  targets: [] as string[],
  excluded_targets: [] as string[],
  modules: [] as ScanModule[],
  scope_description: '',
  start_date: '',
  expiration_date: '',
  notes: '',
  authorization_confirmed: false,
  document_ref: '',
  authorization_notes: '',
};

function Waveform() {
  const bars = [6, 10, 14, 9, 16, 11, 7, 13, 17, 8, 12, 15, 9, 6, 11, 14, 7, 10, 13, 8];
  return (
    <div className="flex h-8 items-center gap-[3px]" aria-hidden>
      {bars.map((h, i) => (
        <span
          key={i}
          className="w-[3px] rounded-full bg-accent/70"
          style={{
            height: `${h * 2}px`,
            animation: `pulse-ring 1.4s ${i * 0.08}s cubic-bezier(0.4,0,0.6,1) infinite alternate`,
          }}
        />
      ))}
    </div>
  );
}

function fmtElapsed(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  return [h, m, s].map((n) => String(n).padStart(2, '0')).join(':');
}

export default function NewAssessment() {
  const navigate = useNavigate();
  const toast = useToast();
  const { workspaces, selectedId } = useWorkspace();
  const [phase, setPhase] = useState<Phase>('form');
  const [form, setForm] = useState<typeof emptyForm>({ ...emptyForm });
  const [formError, setFormError] = useState<string | null>(null);
  const [launching, setLaunching] = useState(false);
  const [recent, setRecent] = useState<AssessmentOut[]>([]);
  const [recentLoading, setRecentLoading] = useState(true);

  // launch state
  const [assessment, setAssessment] = useState<AssessmentOut | null>(null);
  const [queued, setQueued] = useState<QueuedJob[]>([]);
  const [status, setStatus] = useState<AssessmentStatusOut | null>(null);
  const [jobs, setJobs] = useState<ScanJobOut[]>([]);
  const [startedAt, setStartedAt] = useState<number>(0);
  const [elapsed, setElapsed] = useState(0);
  const [logOpen, setLogOpen] = useState(false);

  // results state
  const [findings, setFindings] = useState<FindingOut[]>([]);
  const [risk, setRisk] = useState<RiskSummary | null>(null);

  const statusRef = useRef<number | null>(null);
  const jobsRef = useRef<number | null>(null);
  const finishedRef = useRef(false);

  /* --------------------------- recent assessments --------------------------- */
  const loadRecent = useCallback(async () => {
    if (!selectedId) {
      setRecent([]);
      setRecentLoading(false);
      return;
    }
    setRecentLoading(true);
    try {
      const list = await assessmentsApi.list({ workspace_id: selectedId, page_size: 6 });
      setRecent(list);
    } catch {
      setRecent([]);
    } finally {
      setRecentLoading(false);
    }
  }, [selectedId]);

  useEffect(() => {
    void loadRecent();
  }, [loadRecent]);

  /* ------------------------------ authorization ----------------------------- */
  const onAuthFile = async (file: File | null) => {
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text) as {
        assessment_name?: string;
        assessment_type?: AssessmentCreate['assessment_type'];
        targets?: string[];
        allowed_modules?: ScanModule[];
        excluded_targets?: string[];
        authorization_confirmed?: boolean;
        client_org?: string;
        scope_description?: string;
        document_ref?: string;
      };
      setForm((f) => ({
        ...f,
        name: parsed.assessment_name ?? f.name,
        client_org: parsed.client_org ?? f.client_org,
        assessment_type: parsed.assessment_type ?? f.assessment_type,
        targets: parsed.targets ?? f.targets,
        excluded_targets: parsed.excluded_targets ?? f.excluded_targets,
        modules: parsed.allowed_modules ?? f.modules,
        scope_description: parsed.scope_description ?? f.scope_description,
        document_ref: parsed.document_ref ?? f.document_ref,
        authorization_confirmed: parsed.authorization_confirmed ?? f.authorization_confirmed,
      }));
      toast.info('Authorization JSON loaded', 'Scope fields were filled from the uploaded file.');
    } catch {
      toast.error('Invalid JSON', 'The selected file could not be parsed as scope JSON.');
    }
  };

  /* --------------------------------- launch --------------------------------- */
  const validateForm = (): string | null => {
    if (!form.name.trim()) return 'Assessment name is required.';
    if (!form.client_org.trim()) return 'Client / organization is required.';
    if (form.targets.length === 0) return 'Add at least one scope target (Enter to add).';
    if (form.modules.length === 0) return 'Select at least one scan module.';
    if (form.assessment_type === 'third_party' && !form.document_ref.trim())
      return 'Third-party assessments require an authorization document reference.';
    if (!form.authorization_confirmed) return 'You must confirm written authorization before launching scans.';
    return null;
  };

  const launch = async () => {
    const problem = validateForm();
    if (problem) {
      setFormError(problem);
      return;
    }
    if (!selectedId) {
      setFormError('Select a workspace first.');
      return;
    }
    setFormError(null);
    setLaunching(true);
    try {
      const created = await assessmentsApi.create({
        name: form.name.trim(),
        client_org: form.client_org.trim(),
        assessment_type: form.assessment_type,
        workspace_id: selectedId,
        targets: form.targets,
        allowed_modules: form.modules,
        excluded_targets: form.excluded_targets,
        scope_description: form.scope_description || undefined,
        start_date: form.start_date || undefined,
        expiration_date: form.expiration_date || undefined,
        notes: form.notes || undefined,
        authorization: {
          confirmed: true,
          document_ref: form.document_ref || undefined,
          notes: form.authorization_notes || undefined,
        },
      });
      try {
        await assessmentsApi.start(created.id);
      } catch {
        /* start may be implicit — continue queueing */
      }
      setAssessment(created);
      setStartedAt(Date.now());

      // Queue one job per allowed module × target, catching per-job errors.
      const results: QueuedJob[] = [];
      for (const mod of created.allowed_modules) {
        for (const target of created.targets) {
          try {
            const q = await scansApi.run(mod, created.id, target);
            results.push({ module: mod, target, jobId: q.job_id, error: null });
          } catch (err) {
            results.push({ module: mod, target, jobId: null, error: errMessage(err) });
          }
        }
      }
      setQueued(results);
      setPhase('scanning');
      toast.success('Assessment launched', `${results.filter((r) => r.jobId).length} scan job(s) queued.`);
    } catch (err) {
      setFormError(errMessage(err, 'The assessment could not be created.'));
    } finally {
      setLaunching(false);
    }
  };

  /* ----------------------------- polling phase ------------------------------ */
  useEffect(() => {
    if (phase !== 'scanning' || !assessment) return;
    finishedRef.current = false;

    const pollStatus = async () => {
      try {
        const s = await assessmentsApi.status(assessment.id);
        setStatus(s);
        const total = s.progress.total_jobs;
        const done = s.progress.completed_jobs + s.progress.failed_jobs;
        if (total > 0 && done >= total && !finishedRef.current) {
          finishedRef.current = true;
          void loadResults(assessment.id);
        }
      } catch {
        /* transient */
      }
    };

    const pollJobs = async () => {
      try {
        const list = await scansApi.jobs(assessment.id);
        setJobs(list);
      } catch {
        /* transient */
      }
    };

    void pollStatus();
    void pollJobs();
    statusRef.current = window.setInterval(pollStatus, 2000);
    jobsRef.current = window.setInterval(pollJobs, 3000);

    return () => {
      if (statusRef.current) window.clearInterval(statusRef.current);
      if (jobsRef.current) window.clearInterval(jobsRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase, assessment]);

  useEffect(() => {
    if (phase !== 'scanning') return;
    const t = window.setInterval(() => setElapsed((Date.now() - startedAt) / 1000), 1000);
    return () => window.clearInterval(t);
  }, [phase, startedAt]);

  const loadResults = async (assessmentId: string) => {
    setPhase('results');
    try {
      const [page, summary] = await Promise.all([
        findingsApi.list({ assessment_id: assessmentId, page_size: 100 }),
        riskApi.summary(assessmentId).catch(() => null),
      ]);
      setFindings(page.items);
      setRisk(summary);
      toast.success('Assessment complete', `${page.total} finding(s) recorded. Review the results below.`);
      void loadRecent();
    } catch (err) {
      toast.error('Could not load results', errMessage(err));
    }
  };

  /* ------------------------------- derived ---------------------------------- */
  const totalJobs = status?.progress.total_jobs ?? queued.filter((q) => q.jobId).length;
  const doneJobs = status ? status.progress.completed_jobs + status.progress.failed_jobs : 0;
  const percent = totalJobs > 0 ? (doneJobs / totalJobs) * 100 : 0;
  const findingsFound = jobs.reduce((sum, j) => sum + (j.result?.findings_created ?? 0), 0);
  const assetsScanned = jobs.reduce((sum, j) => sum + (j.result?.assets?.length ?? 0), 0);
  const runningJob = status?.jobs.find((j) => j.status === 'running') ?? status?.jobs.find((j) => j.status === 'queued');
  const failedJobs = status?.progress.failed_jobs ?? queued.filter((q) => !q.jobId).length;

  const stepIndex = phase === 'form' ? 0 : phase === 'review' ? 1 : phase === 'scanning' ? 2 : 3;
  const doneUpTo = phase === 'results' ? 3 : phase === 'scanning' ? 2 : 0;

  const set = <K extends keyof typeof emptyForm>(key: K, value: (typeof emptyForm)[K]) =>
    setForm((f) => ({ ...f, [key]: value }));

  const moduleSummary = useMemo(() => {
    const map = new Map<ScanModule, { findings: number; jobs: number }>();
    for (const mod of form.modules) map.set(mod, { findings: 0, jobs: 0 });
    for (const j of jobs) {
      const entry = map.get(j.module) ?? { findings: 0, jobs: 0 };
      entry.jobs += 1;
      entry.findings += j.result?.findings_created ?? 0;
      map.set(j.module, entry);
    }
    return map;
  }, [jobs, form.modules]);

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader title="New Assessment" subtitle="Define an authorized scope, launch scan modules and review the results." />

      {/* Stepper */}
      <div className="tl-card mb-6 px-5 py-4">
        <Stepper steps={STEPS} current={stepIndex} doneUpTo={doneUpTo} />
      </div>

      {/* ------------------------------- FORM ---------------------------------- */}
      {phase === 'form' && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          <div className="flex flex-col gap-5 lg:col-span-2">
            <Panel title="Scope" subtitle="Who is in scope and what will be tested">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <label className="block">
                  <span className="tl-label">Assessment name *</span>
                  <input
                    className="tl-input"
                    value={form.name}
                    onChange={(e) => set('name', e.target.value)}
                    placeholder="Acme Corp External Audit"
                  />
                </label>
                <label className="block">
                  <span className="tl-label">Client / organization *</span>
                  <input
                    className="tl-input"
                    value={form.client_org}
                    onChange={(e) => set('client_org', e.target.value)}
                    placeholder="Acme Corporation"
                  />
                </label>
              </div>

              <div className="mt-4">
                <span className="tl-label">Assessment type *</span>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  {(
                    [
                      { value: 'self_audit', label: 'Personal self-audit', hint: 'Assets you personally own.' },
                      { value: 'org_owned', label: 'Organization-owned', hint: 'Assets owned by your org.' },
                      { value: 'third_party', label: 'Authorized third-party', hint: 'Requires a document reference.' },
                    ] as const
                  ).map((opt) => (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => set('assessment_type', opt.value)}
                      className={`rounded-lg border px-3 py-2.5 text-left transition-all duration-200 ${
                        form.assessment_type === opt.value
                          ? 'border-accent/60 bg-accent/10'
                          : 'border-tline bg-bg-panel2 hover:border-tline-hover'
                      }`}
                    >
                      <span className="block text-sm font-medium text-text-primary">{opt.label}</span>
                      <span className="mt-0.5 block text-[11px] text-text-muted">{opt.hint}</span>
                    </button>
                  ))}
                </div>
              </div>

              {form.assessment_type === 'third_party' && (
                <label className="mt-4 block">
                  <span className="tl-label">Authorization document reference *</span>
                  <input
                    className="tl-input"
                    value={form.document_ref}
                    onChange={(e) => set('document_ref', e.target.value)}
                    placeholder="e.g. SOW-2025-041 (contract, letter or ticket)"
                  />
                </label>
              )}

              <label className="mt-4 block">
                <span className="tl-label">Workspace *</span>
                <select className="tl-select" value={selectedId ?? ''} disabled>
                  {workspaces.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name}
                    </option>
                  ))}
                </select>
                <span className="mt-1 block text-[11px] text-text-muted">Change the active workspace in the top bar.</span>
              </label>

              <label className="mt-4 block">
                <span className="tl-label">Scope targets * (Enter to add)</span>
                <TagsInput
                  value={form.targets}
                  onChange={(v) => set('targets', v)}
                  placeholder="example.com, api.example.com, owner/repo, username…"
                />
              </label>

              <label className="mt-4 block">
                <span className="tl-label">Excluded targets</span>
                <TagsInput value={form.excluded_targets} onChange={(v) => set('excluded_targets', v)} placeholder="Targets to skip" />
              </label>

              <label className="mt-4 block">
                <span className="tl-label">Scope description</span>
                <textarea
                  className="tl-input min-h-[70px] resize-y"
                  value={form.scope_description}
                  onChange={(e) => set('scope_description', e.target.value)}
                  placeholder="Describe what is in and out of scope…"
                />
              </label>

              <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
                <label className="block">
                  <span className="tl-label">Start date</span>
                  <input type="date" className="tl-input" value={form.start_date} onChange={(e) => set('start_date', e.target.value)} />
                </label>
                <label className="block">
                  <span className="tl-label">Expiration date</span>
                  <input
                    type="date"
                    className="tl-input"
                    value={form.expiration_date}
                    onChange={(e) => set('expiration_date', e.target.value)}
                  />
                </label>
              </div>

              <label className="mt-4 block">
                <span className="tl-label">Notes</span>
                <textarea className="tl-input min-h-[60px] resize-y" value={form.notes} onChange={(e) => set('notes', e.target.value)} />
              </label>
            </Panel>

            <Panel title="Scan modules" subtitle="Choose what TraceLens will check">
              <ul className="flex flex-col gap-2">
                {(Object.keys(MODULE_META) as ScanModule[]).map((mod) => {
                  const meta = MODULE_META[mod];
                  const checked = form.modules.includes(mod);
                  return (
                    <li key={mod}>
                      <button
                        type="button"
                        onClick={() =>
                          set('modules', checked ? form.modules.filter((m) => m !== mod) : [...form.modules, mod])
                        }
                        className={`flex w-full items-center gap-3 rounded-lg border px-3.5 py-3 text-left transition-all duration-200 ${
                          checked ? 'border-accent/60 bg-accent/[0.08]' : 'border-tline bg-bg-panel2 hover:border-tline-hover'
                        }`}
                      >
                        <span
                          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${
                            checked ? 'bg-accent/15 text-accent' : 'bg-white/[0.04] text-text-muted'
                          }`}
                        >
                          <meta.icon className="h-5 w-5" />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block text-sm font-medium text-text-primary">{MODULE_LABELS[mod]}</span>
                          <span className="block text-xs text-text-secondary">{meta.description}</span>
                        </span>
                        <span
                          className={`flex h-5 w-5 shrink-0 items-center justify-center rounded border ${
                            checked ? 'border-accent bg-accent text-bg-base' : 'border-tline'
                          }`}
                        >
                          {checked && <Check className="h-3.5 w-3.5" />}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </Panel>
          </div>

          <div className="flex flex-col gap-5">
            <Panel title="Authorization" subtitle="Written permission is mandatory">
              <div className="flex items-start gap-3">
                <input
                  id="auth-confirm"
                  type="checkbox"
                  checked={form.authorization_confirmed}
                  onChange={(e) => set('authorization_confirmed', e.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded border-tline bg-bg-panel2 accent-accent2"
                />
                <label htmlFor="auth-confirm" className="text-xs leading-relaxed text-text-secondary">
                  I confirm that I hold <span className="font-medium text-text-primary">written authorization</span> from
                  the owner of every target listed above, and I accept responsibility for testing within that scope.
                </label>
              </div>

              <label className="mt-4 block">
                <span className="tl-label">Authorization notes</span>
                <textarea
                  className="tl-input min-h-[56px] resize-y"
                  value={form.authorization_notes}
                  onChange={(e) => set('authorization_notes', e.target.value)}
                  placeholder="Who authorized it, when, under which agreement…"
                />
              </label>

              <div className="mt-4 rounded-lg border border-dashed border-tline bg-bg-panel2 p-3">
                <p className="flex items-center gap-1.5 text-xs font-medium text-text-secondary">
                  <FileUp className="h-3.5 w-3.5 text-accent" />
                  Load authorization JSON
                </p>
                <p className="mt-1 text-[11px] leading-relaxed text-text-muted">
                  Parses{' '}
                  <code className="font-mono text-[10px] text-text-secondary">
                    {'{assessment_name, assessment_type, targets, allowed_modules, excluded_targets, authorization_confirmed}'}
                  </code>
                </p>
                <input
                  type="file"
                  accept="application/json,.json"
                  onChange={(e) => void onAuthFile(e.target.files?.[0] ?? null)}
                  className="mt-2 w-full text-xs text-text-secondary file:mr-3 file:rounded-md file:border-0 file:bg-accent2/20 file:px-2.5 file:py-1 file:text-xs file:font-medium file:text-accent"
                />
              </div>
            </Panel>

            <Panel title="Ready to launch">
              <ul className="flex flex-col gap-2 text-xs text-text-secondary">
                <li className="flex justify-between">
                  <span>Targets</span>
                  <span className="font-mono text-text-primary">{form.targets.length}</span>
                </li>
                <li className="flex justify-between">
                  <span>Modules</span>
                  <span className="font-mono text-text-primary">{form.modules.length}</span>
                </li>
                <li className="flex justify-between">
                  <span>Jobs to queue</span>
                  <span className="font-mono text-text-primary">{form.targets.length * form.modules.length}</span>
                </li>
              </ul>
              {formError && (
                <p className="mt-3 flex items-start gap-1.5 rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  {formError}
                </p>
              )}
              <button type="button" onClick={() => setPhase('review')} className="tl-btn-primary mt-4 w-full" disabled={launching}>
                Review scope
              </button>
            </Panel>
          </div>
        </div>
      )}

      {/* ------------------------------ REVIEW ---------------------------------- */}
      {phase === 'review' && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          <Panel title="Review summary" className="lg:col-span-2">
            <dl className="grid grid-cols-1 gap-x-8 gap-y-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-xs text-text-muted">Name</dt>
                <dd className="text-text-primary">{form.name}</dd>
              </div>
              <div>
                <dt className="text-xs text-text-muted">Client</dt>
                <dd className="text-text-primary">{form.client_org}</dd>
              </div>
              <div>
                <dt className="text-xs text-text-muted">Type</dt>
                <dd className="capitalize text-text-primary">{form.assessment_type.replace(/_/g, ' ')}</dd>
              </div>
              <div>
                <dt className="text-xs text-text-muted">Workspace</dt>
                <dd className="text-text-primary">{workspaces.find((w) => w.id === selectedId)?.name ?? '—'}</dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-xs text-text-muted">Targets</dt>
                <dd className="mt-1 flex flex-wrap gap-1.5">
                  {form.targets.map((t) => (
                    <span key={t} className="rounded-md border border-accent/30 bg-accent/10 px-2 py-0.5 font-mono text-xs text-text-primary">
                      {t}
                    </span>
                  ))}
                </dd>
              </div>
              {form.excluded_targets.length > 0 && (
                <div className="sm:col-span-2">
                  <dt className="text-xs text-text-muted">Excluded</dt>
                  <dd className="mt-1 flex flex-wrap gap-1.5">
                    {form.excluded_targets.map((t) => (
                      <span key={t} className="rounded-md border border-tline bg-bg-panel2 px-2 py-0.5 font-mono text-xs text-text-secondary">
                        {t}
                      </span>
                    ))}
                  </dd>
                </div>
              )}
              <div className="sm:col-span-2">
                <dt className="text-xs text-text-muted">Modules</dt>
                <dd className="mt-1 flex flex-wrap gap-1.5">
                  {form.modules.map((m) => (
                    <span key={m} className="rounded-md border border-accent2/40 bg-accent2/10 px-2 py-0.5 text-xs text-text-primary">
                      {MODULE_LABELS[m]}
                    </span>
                  ))}
                </dd>
              </div>
              {form.scope_description && (
                <div className="sm:col-span-2">
                  <dt className="text-xs text-text-muted">Scope description</dt>
                  <dd className="text-text-secondary">{form.scope_description}</dd>
                </div>
              )}
              <div className="sm:col-span-2">
                <dt className="text-xs text-text-muted">Authorization</dt>
                <dd className="flex items-center gap-2 text-text-primary">
                  <ShieldCheck className="h-4 w-4 text-success" />
                  Confirmed
                  {form.document_ref && <span className="text-xs text-text-secondary">· Ref {form.document_ref}</span>}
                </dd>
              </div>
            </dl>
          </Panel>

          <Panel title="Launch">
            <p className="text-xs leading-relaxed text-text-secondary">
              Launching creates the assessment, records the authorization, then queues{' '}
              <span className="font-mono text-text-primary">{form.targets.length * form.modules.length}</span> scan
              job(s). You will be moved to the live progress view.
            </p>
            {formError && (
              <p className="mt-3 rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger">{formError}</p>
            )}
            <div className="mt-4 flex flex-col gap-2">
              <button type="button" onClick={() => void launch()} disabled={launching} className="tl-btn-primary w-full">
                {launching ? (
                  <>
                    <Spinner size={14} /> Launching…
                  </>
                ) : (
                  <>
                    <Play className="h-4 w-4" /> Launch assessment
                  </>
                )}
              </button>
              <button type="button" onClick={() => setPhase('form')} className="tl-btn-ghost w-full" disabled={launching}>
                Back to form
              </button>
            </div>
          </Panel>
        </div>
      )}

      {/* ----------------------------- SCANNING --------------------------------- */}
      {phase === 'scanning' && assessment && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          <div className="flex flex-col gap-5 lg:col-span-2">
            <Panel
              title="Assessment Details"
              right={<StatusBadge status={failedJobs > 0 ? 'failed' : 'running'} />}
            >
              <dl className="grid grid-cols-1 gap-x-8 gap-y-3 text-sm sm:grid-cols-2">
                <div>
                  <dt className="text-xs text-text-muted">Name</dt>
                  <dd className="text-text-primary">{assessment.name}</dd>
                </div>
                <div>
                  <dt className="text-xs text-text-muted">Client</dt>
                  <dd className="text-text-primary">{assessment.client_org}</dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-xs text-text-muted">Scope</dt>
                  <dd className="font-mono text-xs text-text-secondary">{assessment.targets.join(',  ')}</dd>
                </div>
                <div>
                  <dt className="text-xs text-text-muted">Started</dt>
                  <dd className="text-text-primary">{new Date(startedAt).toLocaleString('en-US')}</dd>
                </div>
              </dl>
            </Panel>

            <Panel title="Current Module">
              {runningJob ? (
                <div className="flex items-center gap-4">
                  <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-accent" style={{ backgroundColor: 'rgba(34,211,238,0.12)' }}>
                    {(() => {
                      const Icon = MODULE_META[runningJob.module]?.icon ?? Globe;
                      return <Icon className="h-5 w-5" />;
                    })()}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-text-primary">{MODULE_LABELS[runningJob.module]}</p>
                    <p className="truncate text-xs text-text-secondary">
                      {runningJob.target} — {runningJob.summary || 'Analyzing…'}
                    </p>
                  </div>
                  <Waveform />
                </div>
              ) : (
                <p className="text-xs text-text-muted">Waiting for the next available job…</p>
              )}
              {queued.some((q) => q.error) && (
                <div className="mt-4 flex flex-col gap-1.5">
                  {queued
                    .filter((q) => q.error)
                    .map((q, i) => (
                      <p key={i} className="flex items-start gap-1.5 rounded-lg border border-warning/40 bg-warning/10 px-3 py-2 text-xs text-warning">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        {q.module} · {q.target}: {q.error}
                      </p>
                    ))}
                </div>
              )}
            </Panel>
          </div>

          <div className="flex flex-col gap-5">
            <Panel className="flex flex-col items-center">
              <CircularProgressRing percent={percent} label="completed" sublabel="Scanning in progress… This may take a few minutes. You can safely leave this page." />
              <button type="button" onClick={() => setLogOpen(true)} className="tl-btn-ghost mt-4 w-full">
                <ScrollText className="h-4 w-4" />
                View Live Log
              </button>
            </Panel>

            <Panel>
              <ul className="flex flex-col gap-3.5">
                <li className="flex items-center justify-between">
                  <span className="text-xs text-text-secondary">Elapsed Time</span>
                  <span className="font-mono text-sm text-text-primary">{fmtElapsed(elapsed)}</span>
                </li>
                <li className="flex items-center justify-between">
                  <span className="text-xs text-text-secondary">Findings Found</span>
                  <span className="font-mono text-sm text-danger">{findingsFound}</span>
                </li>
                <li className="flex items-center justify-between">
                  <span className="text-xs text-text-secondary">Assets Scanned</span>
                  <span className="font-mono text-sm text-text-primary">{assetsScanned.toLocaleString()}</span>
                </li>
              </ul>
            </Panel>
          </div>
        </div>
      )}

      {/* ------------------------------ RESULTS --------------------------------- */}
      {phase === 'results' && assessment && (
        <div className="flex flex-col gap-5">
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
            <Panel title="Risk Score" className="lg:col-span-1">
              <div className="flex items-center gap-4">
                <CircularProgressRing percent={risk?.score ?? 0} size={110} stroke={8} label="risk score" suffix="/ 100" />
                <div className="min-w-0">
                  <p className="text-lg font-semibold capitalize text-text-primary">{risk?.classification ?? '—'}</p>
                  <p className="mt-1 text-xs text-text-secondary">
                    {findings.length} finding(s) across {assessment.allowed_modules.length} module(s).
                  </p>
                </div>
              </div>
              {risk && risk.explanation.length > 0 && (
                <ul className="mt-4 flex flex-col gap-1.5 text-xs text-text-secondary">
                  {risk.explanation.slice(0, 4).map((line, i) => (
                    <li key={i} className="flex items-start gap-1.5">
                      <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                      {line}
                    </li>
                  ))}
                </ul>
              )}
            </Panel>

            <Panel title="Per-module summary" className="lg:col-span-2">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {Array.from(moduleSummary.entries()).map(([mod, s]) => {
                  const Icon = MODULE_META[mod].icon;
                  return (
                    <div key={mod} className="flex items-center gap-3 rounded-lg border border-tline bg-bg-panel2 px-3.5 py-3">
                      <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-accent/10 text-accent">
                        <Icon className="h-4 w-4" />
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="text-sm font-medium text-text-primary">{MODULE_LABELS[mod]}</p>
                        <p className="text-xs text-text-secondary">{s.jobs} job(s)</p>
                      </div>
                      <span className="font-mono text-sm text-danger">{s.findings}</span>
                    </div>
                  );
                })}
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                <button type="button" onClick={() => navigate(`/remediation?assessment=${assessment.id}`)} className="tl-btn-primary">
                  <Wrench className="h-4 w-4" />
                  Open Remediation Center
                </button>
                <button type="button" onClick={() => navigate(`/graph?assessment=${assessment.id}`)} className="tl-btn-ghost">
                  View attack surface graph
                </button>
              </div>
            </Panel>
          </div>

          <Panel title={`Findings (${findings.length})`} bodyClassName="!p-0">
            {findings.length === 0 ? (
              <div className="p-5">
                <EmptyState icon={ShieldCheck} title="No findings" description="This assessment finished without recording findings." />
              </div>
            ) : (
              <div className="scrollbar-thin overflow-x-auto">
                <table className="w-full min-w-[720px] text-sm">
                  <thead>
                    <tr className="border-b border-tline/70">
                      <th className="tl-table-header px-5 py-3">Finding</th>
                      <th className="tl-table-header px-4 py-3">Severity</th>
                      <th className="tl-table-header px-4 py-3">Category</th>
                      <th className="tl-table-header px-4 py-3">Module</th>
                      <th className="tl-table-header px-4 py-3">Confidence</th>
                      <th className="tl-table-header px-5 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {findings.slice(0, 20).map((f) => (
                      <tr key={f.id} className="tl-table-row-hover border-b border-tline/40 last:border-0">
                        <td className="max-w-[260px] truncate px-5 py-3 text-text-primary">
                          {f.is_demo && <SampleBadge className="mr-2" />}
                          {f.title}
                        </td>
                        <td className="px-4 py-3">
                          <SeverityBadge severity={f.severity} />
                        </td>
                        <td className="px-4 py-3 text-text-secondary">{f.category}</td>
                        <td className="px-4 py-3 text-text-secondary">{MODULE_LABELS[f.module as ScanModule] ?? f.module}</td>
                        <td className="px-4 py-3 font-mono text-text-secondary">{f.confidence}%</td>
                        <td className="px-5 py-3 text-right">
                          <Link to={`/findings?assessment=${f.assessment_id}&search=${encodeURIComponent(f.title)}`} className="text-xs font-medium text-accent hover:underline">
                            View
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {findings.length > 20 && (
                  <p className="border-t border-tline/40 px-5 py-2.5 text-xs text-text-muted">
                    Showing 20 of {findings.length} findings — see Risk Findings for the full list.
                  </p>
                )}
              </div>
            )}
          </Panel>
        </div>
      )}

      {/* --------------------------- RECENT ASSESSMENTS ------------------------- */}
      <div className="mt-6">
        <Panel title="Recent assessments" bodyClassName="!p-0">
          {recentLoading ? (
            <div className="flex justify-center py-8">
              <Spinner size={20} />
            </div>
          ) : recent.length === 0 ? (
            <div className="p-5">
              <EmptyState
                icon={ClipboardList}
                title="No assessments yet"
                description="Assessments you launch will be listed here with their status and risk score."
              />
            </div>
          ) : (
            <ul className="divide-y divide-tline/40">
              {recent.map((a) => (
                <li key={a.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-white/[0.04] text-text-secondary">
                    <Crosshair className="h-4 w-4" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="flex items-center gap-2 truncate text-sm font-medium text-text-primary">
                      {a.name}
                      {a.is_demo && <SampleBadge />}
                    </p>
                    <p className="truncate text-xs text-text-muted">
                      {a.client_org} · {a.targets.join(', ')}
                    </p>
                  </div>
                  <StatusBadge status={a.status} />
                  <span className="w-14 text-right font-mono text-sm text-text-secondary">
                    {a.risk_score !== null ? `${a.risk_score}/100` : '—'}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      {/* Live log modal */}
      <Modal open={logOpen} onClose={() => setLogOpen(false)} title="Live job log" width="max-w-2xl">
        <ul className="flex flex-col gap-2">
          {(status?.jobs ?? []).map((j) => (
            <li key={j.id} className="flex items-center gap-3 rounded-lg border border-tline bg-bg-panel2 px-3.5 py-2.5">
              {j.status === 'running' ? (
                <Spinner size={16} />
              ) : j.status === 'completed' ? (
                <Check className="h-4 w-4 text-success" />
              ) : j.status === 'failed' ? (
                <X className="h-4 w-4 text-danger" />
              ) : (
                <span className="h-4 w-4 rounded-full border border-tline" aria-hidden />
              )}
              <div className="min-w-0 flex-1">
                <p className="text-xs font-medium text-text-primary">
                  {MODULE_LABELS[j.module]} — <span className="font-mono text-text-secondary">{j.target}</span>
                </p>
                {j.summary && <p className="truncate text-[11px] text-text-muted">{j.summary}</p>}
              </div>
              <span className="font-mono text-xs text-text-muted">{j.progress}%</span>
              <StatusBadge status={j.status} dot={false} />
            </li>
          ))}
          {(status?.jobs ?? []).length === 0 && <li className="py-4 text-center text-xs text-text-muted">No jobs recorded yet.</li>}
        </ul>
      </Modal>
    </div>
  );
}
