import { useCallback, useState } from 'react';
import { AlertTriangle, KeySquare, Link2, Lock, Mail, ShieldCheck, Wrench } from 'lucide-react';
import AssessmentPicker from '@/components/AssessmentPicker';
import RunTargetBar, { OutcomeErrors } from '@/components/RunTargetBar';
import Panel from '@/components/Panel';
import PageHeader from '@/components/PageHeader';
import SampleBadge from '@/components/SampleBadge';
import Spinner from '@/components/Spinner';
import ConfidenceBar from '@/components/ConfidenceBar';
import { useJobPolling } from '@/hooks/useJobPolling';
import { errMessage, scansApi } from '@/services/api';
import type { EmailResults, ScanOutcome } from '@/types';

const CHECKLIST = [
  {
    icon: Lock,
    title: 'Reset the password',
    detail: 'Force a reset for the affected mailbox and any account reusing the same password. Use a long, unique passphrase.',
  },
  {
    icon: ShieldCheck,
    title: 'Enable multi-factor authentication',
    detail: 'Prefer app-based or hardware MFA over SMS. MFA neutralizes most credential-stuffing attempts even when passwords leak.',
  },
  {
    icon: KeySquare,
    title: 'Adopt a password manager',
    detail: 'Generate and store a unique password per service so one breach never cascades into account takeover elsewhere.',
  },
];

export default function EmailExposure() {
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

  const run = useCallback(async () => {
    if (!assessmentId || !target.trim()) return;
    setRunning(true);
    setRunError(null);
    setOutcome(null);
    try {
      const q = await scansApi.run('email', assessmentId, target.trim());
      setJobId(q.job_id);
    } catch (err) {
      setRunning(false);
      setRunError(errMessage(err, 'The scan could not be queued.'));
    }
  }, [assessmentId, target]);

  const result: EmailResults | null = outcome ? (outcome.results as EmailResults) : null;
  const breaches = result?.breaches ?? [];
  const hibpConfigured = result?.configured ?? result?.hibp_configured ?? true;
  const masked = result?.masked_email ?? target.replace(/^(.).*(@.*)$/, '$***$2');

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader title="Email Exposure" subtitle="Check an address against known public breach records." />

      <Panel className="mb-5">
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div>
            <span className="tl-label">Assessment</span>
            <AssessmentPicker value={assessmentId} onChange={(_, id) => setAssessmentId(id)} module="email" />
          </div>
          <div className="lg:col-span-2">
            <span className="tl-label">Email address</span>
            <RunTargetBar
              target={target}
              onTargetChange={setTarget}
              placeholder="name@company.com"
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
          <Spinner size={26} label="Querying breach sources…" />
        </div>
      )}

      {outcome && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          <div className="flex flex-col gap-5 lg:col-span-2">
            <div className="flex flex-wrap items-center gap-3">
              {outcome.is_demo && <SampleBadge />}
              <span className="inline-flex items-center gap-1.5 rounded-full border border-tline bg-bg-panel2 px-3 py-1 font-mono text-xs text-text-secondary">
                <Mail className="h-3.5 w-3.5 text-accent" />
                Results for <span className="text-text-primary">{masked}</span>
              </span>
              <OutcomeErrors errors={outcome.errors} />
            </div>

            {!hibpConfigured && (
              <div className="flex items-start gap-3 rounded-xl border border-warning/50 bg-warning/[0.08] px-4 py-3.5">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
                <div className="flex-1">
                  <p className="text-sm font-medium text-warning">HIBP API key required</p>
                  <p className="mt-0.5 text-xs text-text-secondary">
                    Live breach lookups use Have I Been Pwned. Add an API key in Integrations to enable real queries —
                    the results shown here come from other configured sources.
                  </p>
                </div>
                <a href="/integrations" className="tl-btn-ghost !py-1.5 text-xs">
                  <Wrench className="h-3.5 w-3.5" /> Integrations
                </a>
              </div>
            )}

            <Panel title="Breach timeline" subtitle={`${breaches.length} breach record(s) found`} bodyClassName="!p-0">
              {breaches.length === 0 ? (
                <div className="px-5 py-10 text-center">
                  <ShieldCheck className="mx-auto mb-3 h-10 w-10 text-success" />
                  <p className="text-sm font-medium text-text-primary">No breach records found</p>
                  <p className="mt-1 text-xs text-text-secondary">This address does not appear in any configured breach source.</p>
                </div>
              ) : (
                <div className="scrollbar-thin overflow-x-auto">
                  <table className="w-full min-w-[640px] text-sm">
                    <thead>
                      <tr className="border-b border-tline/70">
                        <th className="tl-table-header px-5 py-3">Breach name</th>
                        <th className="tl-table-header px-4 py-3">Breach date</th>
                        <th className="tl-table-header px-4 py-3">Exposed data classes</th>
                        <th className="tl-table-header px-4 py-3">Confidence</th>
                        <th className="tl-table-header px-5 py-3">Source</th>
                      </tr>
                    </thead>
                    <tbody>
                      {breaches.map((b, i) => (
                        <tr key={`${b.breach_name}-${i}`} className="tl-table-row-hover border-b border-tline/40 last:border-0">
                          <td className="px-5 py-3 font-medium text-text-primary">{b.breach_name}</td>
                          <td className="px-4 py-3 font-mono text-xs text-text-secondary">{b.breach_date}</td>
                          <td className="px-4 py-3">
                            <span className="flex flex-wrap gap-1.5">
                              {b.data_classes.map((c) => (
                                <span key={c} className="rounded-full border border-danger/40 bg-danger/10 px-2 py-0.5 text-[11px] text-danger">
                                  {c}
                                </span>
                              ))}
                            </span>
                          </td>
                          <td className="px-4 py-3 w-36">
                            <ConfidenceBar value={b.confidence ?? 80} />
                          </td>
                          <td className="max-w-[180px] truncate px-5 py-3">
                            {b.source.startsWith('http') ? (
                              <a href={b.source} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1 text-xs text-accent hover:underline">
                                <Link2 className="h-3 w-3" /> source
                              </a>
                            ) : (
                              <span className="text-xs text-text-secondary">{b.source}</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>
          </div>

          <Panel title="Account Security Checklist" subtitle="Immediate containment steps">
            <ul className="flex flex-col gap-4">
              {CHECKLIST.map((item) => (
                <li key={item.title} className="flex items-start gap-3 rounded-lg border border-tline bg-bg-panel2 px-3.5 py-3">
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent/10 text-accent">
                    <item.icon className="h-4 w-4" />
                  </span>
                  <div>
                    <p className="text-sm font-medium text-text-primary">{item.title}</p>
                    <p className="mt-0.5 text-xs leading-relaxed text-text-secondary">{item.detail}</p>
                  </div>
                </li>
              ))}
            </ul>
            <p className="mt-4 rounded-lg bg-bg-panel2 px-3 py-2 text-[11px] leading-relaxed text-text-muted">
              TraceLens never renders or stores password fields — only breach metadata and data-class categories.
            </p>
          </Panel>
        </div>
      )}

      {!outcome && !running && (
        <div className="flex items-start gap-2.5 rounded-xl border border-tline bg-bg-panel px-4 py-3.5">
          <Mail className="mt-0.5 h-4 w-4 shrink-0 text-text-muted" />
          <p className="text-xs leading-relaxed text-text-secondary">
            Enter the email address to investigate. Results are displayed with the address partially masked, and only
            public breach metadata is shown — never credentials.
          </p>
        </div>
      )}
    </div>
  );
}
