import { useCallback, useState } from 'react';
import {
  Building2,
  ExternalLink,
  Fingerprint,
  Globe,
  Mail,
  Repeat2,
  Server,
  ShoppingBag,
  User,
} from 'lucide-react';
import AssessmentPicker from '@/components/AssessmentPicker';
import RunTargetBar, { OutcomeErrors } from '@/components/RunTargetBar';
import Panel from '@/components/Panel';
import PageHeader from '@/components/PageHeader';
import SampleBadge from '@/components/SampleBadge';
import Spinner from '@/components/Spinner';
import ConfidenceBar from '@/components/ConfidenceBar';
import { useJobPolling } from '@/hooks/useJobPolling';
import { errMessage, scansApi } from '@/services/api';
import type { FootprintResults, ScanOutcome } from '@/types';

const CATEGORY_META: Record<string, { label: string; icon: typeof User }> = {
  professional: { label: 'Professional', icon: Building2 },
  contact: { label: 'Contact', icon: Mail },
  account: { label: 'Account', icon: User },
  repository: { label: 'Repository', icon: ShoppingBag },
  infrastructure: { label: 'Infrastructure', icon: Server },
  general: { label: 'General', icon: Globe },
};

export default function DigitalFootprint() {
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
      const q = await scansApi.run('footprint', assessmentId, target.trim());
      setJobId(q.job_id);
    } catch (err) {
      setRunning(false);
      setRunError(errMessage(err, 'The scan could not be queued.'));
    }
  }, [assessmentId, target]);

  const r: FootprintResults | null = outcome ? (outcome.results as FootprintResults) : null;
  const categories = r?.categories ?? [];
  const reuse = r?.cross_platform_reuse ?? false;

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader title="Digital Footprint" subtitle="Map cross-platform exposure of a person or a company." />

      <Panel className="mb-5">
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div>
            <span className="tl-label">Assessment</span>
            <AssessmentPicker value={assessmentId} onChange={(_, id) => setAssessmentId(id)} module="footprint" />
          </div>
          <div className="lg:col-span-2">
            <span className="tl-label">Identifier (username or domain)</span>
            <RunTargetBar
              target={target}
              onTargetChange={setTarget}
              placeholder="sample-user or example.com"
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
          <Spinner size={26} label="Mapping the footprint…" />
        </div>
      )}

      {outcome && (
        <div className="flex flex-col gap-5">
          <div className="flex flex-wrap items-center gap-3">
            {outcome.is_demo && <SampleBadge />}
            {outcome.summary && <p className="text-sm text-text-secondary">{outcome.summary}</p>}
            <OutcomeErrors errors={outcome.errors} />
          </div>

          {(reuse || r?.reuse_summary) && (
            <div
              className={`flex items-start gap-2.5 rounded-xl border px-4 py-3 ${
                reuse ? 'border-warning/50 bg-warning/[0.08]' : 'border-accent/40 bg-accent/[0.06]'
              }`}
            >
              <Repeat2 className={`mt-0.5 h-4 w-4 shrink-0 ${reuse ? 'text-warning' : 'text-accent'}`} />
              <p className="text-xs leading-relaxed text-text-secondary">
                <span className={`font-semibold ${reuse ? 'text-warning' : 'text-accent'}`}>
                  {reuse ? 'Cross-platform username reuse detected.' : 'Footprint summary.'}
                </span>{' '}
                {r?.reuse_summary ??
                  'The same identifier appears on multiple services, which makes correlation and targeted social engineering easier.'}
              </p>
            </div>
          )}

          <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
            {categories.map((cat, ci) => {
              const meta = CATEGORY_META[cat.category.toLowerCase()] ?? { label: cat.label ?? cat.category, icon: Fingerprint };
              const Icon = meta.icon;
              return (
                <Panel
                  key={`${cat.category}-${ci}`}
                  title={
                    <span className="flex items-center gap-2">
                      <Icon className="h-4 w-4 text-accent" />
                      {meta.label}
                    </span>
                  }
                  right={<span className="font-mono text-xs text-text-secondary">{cat.items.length}</span>}
                >
                  <ul className="flex flex-col gap-3">
                    {cat.items.map((item, i) => (
                      <li key={i} className="rounded-lg border border-tline bg-bg-panel2 px-3.5 py-3">
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium text-text-primary">
                              {item.platform && <span className="text-text-secondary">{item.platform} · </span>}
                              {item.identifier ?? item.value ?? item.detail ?? '—'}
                            </p>
                            {item.detail && (item.identifier || item.value) && (
                              <p className="mt-0.5 text-xs text-text-secondary">{item.detail}</p>
                            )}
                          </div>
                          {item.url && (
                            <a href={item.url} target="_blank" rel="noreferrer noopener" className="inline-flex shrink-0 items-center gap-1 text-xs text-accent hover:underline">
                              evidence <ExternalLink className="h-3 w-3" />
                            </a>
                          )}
                        </div>
                        <div className="mt-2.5 w-44">
                          <ConfidenceBar value={item.confidence} />
                        </div>
                      </li>
                    ))}
                    {cat.items.length === 0 && <li className="py-2 text-center text-xs text-text-muted">No items in this category.</li>}
                  </ul>
                </Panel>
              );
            })}
            {categories.length === 0 && (
              <p className="col-span-full rounded-xl border border-dashed border-tline px-4 py-8 text-center text-xs text-text-muted">
                No footprint categories were returned for this identifier.
              </p>
            )}
          </div>
        </div>
      )}

      {!outcome && !running && (
        <div className="flex items-start gap-2.5 rounded-xl border border-tline bg-bg-panel px-4 py-3.5">
          <Fingerprint className="mt-0.5 h-4 w-4 shrink-0 text-text-muted" />
          <p className="text-xs leading-relaxed text-text-secondary">
            Provide a username or a domain within scope. The footprint module aggregates professional profiles, contact
            details, account listings, repositories and infrastructure into categorized panels with evidence links.
          </p>
        </div>
      )}
    </div>
  );
}
