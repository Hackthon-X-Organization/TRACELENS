import { useCallback, useState } from 'react';
import {
  CheckCircle2,
  FileKey,
  Fingerprint,
  Globe,
  KeyRound,
  Layers,
  MailWarning,
  Server,
  ShieldAlert,
  XCircle,
} from 'lucide-react';
import AssessmentPicker from '@/components/AssessmentPicker';
import RunTargetBar, { OutcomeErrors } from '@/components/RunTargetBar';
import Panel from '@/components/Panel';
import PageHeader from '@/components/PageHeader';
import SampleBadge from '@/components/SampleBadge';
import SeverityBadge from '@/components/SeverityBadge';
import Spinner from '@/components/Spinner';
import { useJobPolling } from '@/hooks/useJobPolling';
import { errMessage, scansApi } from '@/services/api';
import type { DomainResults, ScanOutcome } from '@/types';

function MailChip({ status, detail }: { status: string; detail: string }) {
  const color =
    status === 'pass' ? 'text-success border-success/50 bg-success/10' : status === 'warn' ? 'text-warning border-warning/50 bg-warning/10' : 'text-danger border-danger/50 bg-danger/10';
  const Icon = status === 'pass' ? CheckCircle2 : status === 'warn' ? ShieldAlert : XCircle;
  return (
    <div className={`flex items-start gap-2 rounded-lg border px-3 py-2 ${color}`}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0">
        <p className="text-xs font-semibold uppercase tracking-wide">{status === 'pass' ? 'Pass' : status === 'warn' ? 'Warning' : 'Fail'}</p>
        <p className="mt-0.5 break-words text-[11px] text-text-secondary">{detail}</p>
      </div>
    </div>
  );
}

export default function DomainIntel() {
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
      const q = await scansApi.run('domain', assessmentId, target.trim());
      setJobId(q.job_id);
    } catch (err) {
      setRunning(false);
      setRunError(errMessage(err, 'The scan could not be queued.'));
    }
  }, [assessmentId, target]);

  const r: DomainResults | null = outcome ? (outcome.results as DomainResults) : null;
  const cert = r?.certificates?.[0];
  const certDays = cert?.days_to_expiry ?? null;

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader title="Domain Intelligence" subtitle="DNS, mail security, registration, certificates and infrastructure checks." />

      <Panel className="mb-5">
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div>
            <span className="tl-label">Assessment</span>
            <AssessmentPicker value={assessmentId} onChange={(_, id) => setAssessmentId(id)} module="domain" />
          </div>
          <div className="lg:col-span-2">
            <span className="tl-label">Domain</span>
            <RunTargetBar
              target={target}
              onTargetChange={setTarget}
              placeholder="example.com"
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
          <Spinner size={26} label="Resolving and checking the domain…" />
        </div>
      )}

      {outcome && r && (
        <div className="flex flex-col gap-5">
          <div className="flex flex-wrap items-center gap-3">
            {outcome.is_demo && <SampleBadge />}
            {outcome.summary && <p className="text-sm text-text-secondary">{outcome.summary}</p>}
            <OutcomeErrors errors={outcome.errors} />
          </div>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            {/* DNS */}
            <Panel title="DNS Records" bodyClassName="!p-0">
              <div className="scrollbar-thin overflow-x-auto">
                <table className="w-full min-w-[420px] text-sm">
                  <thead>
                    <tr className="border-b border-tline/70">
                      <th className="tl-table-header px-5 py-2.5">Type</th>
                      <th className="tl-table-header px-4 py-2.5">Name</th>
                      <th className="tl-table-header px-5 py-2.5">Value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(r.dns_records ?? []).map((rec, i) => (
                      <tr key={`${rec.type}-${rec.name}-${i}`} className="tl-table-row-hover border-b border-tline/40 last:border-0">
                        <td className="px-5 py-2.5">
                          <span className="rounded-md border border-accent/40 bg-accent/10 px-1.5 py-0.5 font-mono text-[11px] text-accent">{rec.type}</span>
                        </td>
                        <td className="max-w-[160px] truncate px-4 py-2.5 font-mono text-xs text-text-secondary">{rec.name}</td>
                        <td className="max-w-[240px] truncate px-5 py-2.5 font-mono text-xs text-text-primary">{rec.value}</td>
                      </tr>
                    ))}
                    {(r.dns_records ?? []).length === 0 && (
                      <tr>
                        <td colSpan={3} className="px-5 py-6 text-center text-xs text-text-muted">No DNS records returned.</td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </Panel>

            {/* Email security */}
            <Panel title="Email Security" subtitle="SPF / DMARC / DKIM posture">
              <div className="grid grid-cols-1 gap-2.5">
                {r.email_security ? (
                  <>
                    <MailChip status={r.email_security.spf.status} detail={r.email_security.spf.detail} />
                    <MailChip status={r.email_security.dmarc.status} detail={r.email_security.dmarc.detail} />
                    <MailChip status={r.email_security.dkim.status} detail={r.email_security.dkim.detail} />
                  </>
                ) : (
                  <p className="text-xs text-text-muted">No mail-security data returned.</p>
                )}
              </div>
            </Panel>

            {/* Registration (RDAP) */}
            <Panel title="Registration (RDAP)">
              {r.registration ? (
                <dl className="grid grid-cols-1 gap-x-6 gap-y-2.5 text-sm sm:grid-cols-2">
                  <div>
                    <dt className="text-xs text-text-muted">Registrar</dt>
                    <dd className="text-text-primary">{r.registration.registrar ?? '—'}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-text-muted">Registrant org</dt>
                    <dd className="text-text-primary">{r.registration.registrant_org ?? '—'}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-text-muted">Created</dt>
                    <dd className="font-mono text-xs text-text-secondary">{r.registration.created ?? '—'}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-text-muted">Updated</dt>
                    <dd className="font-mono text-xs text-text-secondary">{r.registration.updated ?? '—'}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-text-muted">Expires</dt>
                    <dd className="font-mono text-xs text-text-secondary">{r.registration.expires ?? '—'}</dd>
                  </div>
                  {r.registration.status && (
                    <div>
                      <dt className="text-xs text-text-muted">Status</dt>
                      <dd className="font-mono text-xs text-text-secondary">{r.registration.status.join(', ')}</dd>
                    </div>
                  )}
                </dl>
              ) : (
                <p className="text-xs text-text-muted">No registration data returned.</p>
              )}
            </Panel>

            {/* Certificate */}
            <Panel title="Certificate" right={cert?.source ? <span className="text-[11px] text-text-muted">{cert.source}</span> : undefined}>
              {cert ? (
                <>
                  <dl className="grid grid-cols-1 gap-x-6 gap-y-2.5 text-sm sm:grid-cols-2">
                    <div>
                      <dt className="text-xs text-text-muted">Issuer</dt>
                      <dd className="text-text-primary">{cert.issuer}</dd>
                    </div>
                    <div>
                      <dt className="text-xs text-text-muted">Valid to</dt>
                      <dd className="font-mono text-xs text-text-secondary">{cert.valid_to ?? '—'}</dd>
                    </div>
                  </dl>
                  {certDays !== null && (
                    <div className="mt-4">
                      <div className="mb-1.5 flex justify-between text-xs">
                        <span className="text-text-secondary">Days to expiry</span>
                        <span className={`font-mono ${certDays < 30 ? 'text-danger' : certDays < 60 ? 'text-warning' : 'text-success'}`}>{certDays}</span>
                      </div>
                      <div className="h-2 w-full overflow-hidden rounded-full bg-white/[0.06]">
                        <div
                          className="h-full rounded-full transition-all duration-700"
                          style={{
                            width: `${Math.min(100, Math.max(4, (certDays / 365) * 100))}%`,
                            backgroundColor: certDays < 30 ? '#EF4444' : certDays < 60 ? '#F59E0B' : '#22C55E',
                          }}
                        />
                      </div>
                    </div>
                  )}
                  {(r.ct_logs ?? []).length > 0 && (
                    <div className="mt-4">
                      <p className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-text-secondary">
                        <FileKey className="h-3.5 w-3.5 text-accent" /> Certificate transparency logs
                      </p>
                      <ul className="flex flex-col gap-1">
                        {(r.ct_logs ?? []).slice(0, 8).map((log, i) => (
                          <li key={i} className="flex items-center justify-between rounded bg-bg-panel2 px-2.5 py-1.5 font-mono text-xs">
                            <span className="truncate text-text-primary">{log.hostname}</span>
                            <span className="shrink-0 text-text-muted">{log.logged_at ?? ''}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </>
              ) : (
                <p className="text-xs text-text-muted">No certificate data returned.</p>
              )}
            </Panel>

            {/* Subdomains */}
            <Panel title="Subdomains" right={<span className="font-mono text-xs text-text-secondary">{(r.subdomains ?? []).length}</span>}>
              <ul className="flex flex-col gap-1.5">
                {(r.subdomains ?? []).map((s, i) => (
                  <li key={`${s.name}-${i}`} className="flex items-center justify-between rounded-lg bg-bg-panel2 px-3 py-2">
                    <span className="truncate font-mono text-xs text-text-primary">{s.name}</span>
                    <span className="shrink-0 rounded-full border border-tline px-2 py-0.5 text-[10px] text-text-muted">{s.source}</span>
                  </li>
                ))}
                {(r.subdomains ?? []).length === 0 && <li className="py-3 text-center text-xs text-text-muted">None discovered.</li>}
              </ul>
            </Panel>

            {/* Technology */}
            <Panel title="Technology fingerprints">
              <div className="flex flex-wrap gap-2">
                {(r.technology ?? []).map((t, i) => (
                  <span key={`${t.name}-${i}`} className="inline-flex items-center gap-1.5 rounded-full border border-accent2/40 bg-accent2/10 px-3 py-1 text-xs text-text-primary">
                    <Layers className="h-3 w-3 text-accent2" />
                    {t.name}
                    {t.category && <span className="text-text-muted">· {t.category}</span>}
                  </span>
                ))}
                {(r.technology ?? []).length === 0 && <p className="text-xs text-text-muted">No technologies fingerprinted.</p>}
              </div>
            </Panel>
          </div>

          {/* Security checks */}
          <Panel title="Security Checks" subtitle="Configuration review with recommendations">
            <ul className="flex flex-col gap-3">
              {(r.security_checks ?? []).map((c, i) => (
                <li key={`${c.title}-${i}`} className="flex flex-col gap-2 rounded-lg border border-tline bg-bg-panel2 px-4 py-3 sm:flex-row sm:items-start">
                  <div className="flex items-center gap-2.5 sm:w-64 sm:shrink-0">
                    <ShieldAlert className="h-4 w-4 shrink-0 text-text-muted" />
                    <p className="text-sm font-medium text-text-primary">{c.title}</p>
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <SeverityBadge severity={c.severity} />
                      {c.status && <span className="text-[11px] uppercase text-text-muted">{c.status}</span>}
                    </div>
                    <p className="mt-1.5 text-xs leading-relaxed text-text-secondary">{c.detail}</p>
                    {c.recommendation && (
                      <p className="mt-1.5 flex items-start gap-1.5 text-xs text-text-primary">
                        <KeyRound className="mt-0.5 h-3 w-3 shrink-0 text-accent" />
                        <span>
                          <span className="font-medium text-accent">Recommendation: </span>
                          {c.recommendation}
                        </span>
                      </p>
                    )}
                  </div>
                </li>
              ))}
              {(r.security_checks ?? []).length === 0 && <li className="py-3 text-center text-xs text-text-muted">No checks recorded.</li>}
            </ul>
          </Panel>
        </div>
      )}

      {!outcome && !running && (
        <div className="flex items-start gap-2.5 rounded-xl border border-tline bg-bg-panel px-4 py-3.5">
          <Globe className="mt-0.5 h-4 w-4 shrink-0 text-text-muted" />
          <p className="text-xs leading-relaxed text-text-secondary">
            Enter a domain covered by the assessment scope. TraceLens resolves DNS, checks mail-security records, reads
            RDAP registration, pulls certificate-transparency data, fingerprints technologies and runs configuration
            checks. <Server className="inline h-3.5 w-3.5 text-text-muted" /> <Fingerprint className="inline h-3.5 w-3.5 text-text-muted" />{' '}
            <MailWarning className="inline h-3.5 w-3.5 text-text-muted" />
          </p>
        </div>
      )}
    </div>
  );
}
