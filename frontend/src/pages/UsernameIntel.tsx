import { useCallback, useEffect, useState } from 'react';
import {
  Camera,
  CheckCircle2,
  Code2,
  ExternalLink,
  GitBranch,
  Globe,
  HelpCircle,
  Info,
  MessageSquare,
  Music,
  ShoppingBag,
  User,
  Video,
} from 'lucide-react';
import AssessmentPicker from '@/components/AssessmentPicker';
import RunTargetBar, { OutcomeErrors } from '@/components/RunTargetBar';
import Panel from '@/components/Panel';
import PageHeader from '@/components/PageHeader';
import ConfidenceBar from '@/components/ConfidenceBar';
import SampleBadge from '@/components/SampleBadge';
import Spinner from '@/components/Spinner';
import { useJobPolling } from '@/hooks/useJobPolling';
import { errMessage, scansApi } from '@/services/api';
import type { ScanOutcome, UsernamePlatformHit, UsernameResults } from '@/types';

const PLATFORM_ICONS: Record<string, typeof Globe> = {
  github: GitBranch,
  gitlab: Code2,
  twitter: MessageSquare,
  x: MessageSquare,
  instagram: Camera,
  reddit: MessageSquare,
  medium: Code2,
  youtube: Video,
  spotify: Music,
  tiktok: Video,
  etsy: ShoppingBag,
  hackernews: Code2,
  hacker_news: Code2,
};

const STATUS_STYLE: Record<string, { label: string; color: string }> = {
  confirmed: { label: 'Confirmed public profile', color: '#22C55E' },
  possible: { label: 'Possible match', color: '#F59E0B' },
  not_found: { label: 'Not found', color: '#64748B' },
  unavailable: { label: 'Unavailable', color: '#F97316' },
  verification_required: { label: 'Verification required', color: '#22D3EE' },
};

function platformIcon(platform: string): typeof Globe {
  return PLATFORM_ICONS[platform.toLowerCase()] ?? User;
}

export default function UsernameIntel() {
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

  useEffect(() => {
    if (job && job.status === 'running') setRunning(true);
  }, [job]);

  const run = useCallback(async () => {
    if (!assessmentId || !target.trim()) return;
    setRunning(true);
    setRunError(null);
    setOutcome(null);
    try {
      const q = await scansApi.run('username', assessmentId, target.trim());
      setJobId(q.job_id);
    } catch (err) {
      setRunning(false);
      setRunError(errMessage(err, 'The scan could not be queued.'));
    }
  }, [assessmentId, target]);

  const result: UsernameResults | null = outcome ? (outcome.results as UsernameResults) : null;
  const platforms: UsernamePlatformHit[] = result?.platforms ?? [];

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Username Intelligence"
        subtitle="Enumerate public profiles tied to a username across known platforms."
      />

      <Panel className="mb-5">
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div className="lg:col-span-1">
            <span className="tl-label">Assessment</span>
            <AssessmentPicker value={assessmentId} onChange={(_, id) => setAssessmentId(id)} module="username" />
          </div>
          <div className="lg:col-span-2">
            <span className="tl-label">Username</span>
            <RunTargetBar
              target={target}
              onTargetChange={setTarget}
              placeholder="e.g. sample-user"
              onRun={() => void run()}
              running={running}
              job={job}
              error={runError}
            />
          </div>
        </div>
        {outcome && (
          <div className="mt-4 flex flex-col gap-2">
            {outcome.summary && (
              <p className="flex items-center gap-1.5 text-xs text-text-muted">
                <CheckCircle2 className="h-3.5 w-3.5 text-success" />
                {outcome.summary}
              </p>
            )}
            <OutcomeErrors errors={outcome.errors} />
          </div>
        )}
      </Panel>

      {running && !outcome && (
        <div className="flex justify-center py-20">
          <Spinner size={26} label="Checking platforms…" />
        </div>
      )}

      {outcome && (
        <div className="flex flex-col gap-5">
          <div className="flex flex-wrap items-center gap-3">
            {outcome.is_demo && <SampleBadge />}
            {outcome.summary && <p className="text-sm text-text-secondary">{outcome.summary}</p>}
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {platforms.map((p, i) => {
              const Icon = platformIcon(p.platform);
              const st = STATUS_STYLE[p.status] ?? { label: p.status_label ?? p.status, color: '#8CA3C3' };
              return (
                <article key={`${p.platform}-${i}`} className="tl-card px-5 py-4 transition-colors hover:border-tline-hover">
                  <div className="flex items-center gap-3">
                    <span
                      className="flex h-10 w-10 items-center justify-center rounded-lg"
                      style={{ backgroundColor: `${st.color}1f`, color: st.color }}
                    >
                      <Icon className="h-5 w-5" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium capitalize text-text-primary">{p.platform}</p>
                      <p className="truncate font-mono text-xs text-text-secondary">@{p.username}</p>
                    </div>
                  </div>

                  <div className="mt-3 flex items-center justify-between gap-2">
                    <span
                      className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium"
                      style={{ borderColor: `${st.color}66`, backgroundColor: `${st.color}1a`, color: st.color }}
                    >
                      {st.label}
                    </span>
                    {p.profile_url && (
                      <a
                        href={p.profile_url}
                        target="_blank"
                        rel="noreferrer noopener"
                        className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
                      >
                        Profile URL <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </div>

                  <div className="mt-3">
                    <span className="mb-1 block text-[11px] text-text-muted">Confidence</span>
                    <ConfidenceBar value={p.confidence} />
                  </div>

                  {p.bio && <p className="mt-3 line-clamp-2 rounded-lg bg-bg-panel2 px-3 py-2 text-xs italic text-text-secondary">“{p.bio}”</p>}

                  <p className="mt-3 text-[11px] text-text-muted">
                    {p.last_checked ? `Last checked ${new Date(p.last_checked).toLocaleString('en-US')}` : 'Just checked'}
                    {p.source ? ` · Source: ${p.source}` : ''}
                  </p>
                </article>
              );
            })}
            {platforms.length === 0 && !running && (
              <p className="col-span-full rounded-xl border border-dashed border-tline px-4 py-8 text-center text-xs text-text-muted">
                No platform results were returned for this username.
              </p>
            )}
          </div>

          <div className="flex items-start gap-2.5 rounded-xl border border-accent/40 bg-accent/[0.06] px-4 py-3">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
            <p className="text-xs leading-relaxed text-text-secondary">
              <span className="font-semibold text-accent">Interpret with care.</span> Identical usernames do not prove the
              same person. Treat cross-platform matches as leads that require verification before any conclusion.
            </p>
          </div>
        </div>
      )}

      {!outcome && !running && (
        <div className="flex items-start gap-2.5 rounded-xl border border-tline bg-bg-panel px-4 py-3.5">
          <HelpCircle className="mt-0.5 h-4 w-4 shrink-0 text-text-muted" />
          <p className="text-xs leading-relaxed text-text-secondary">
            Pick an assessment whose scope includes the username module, enter the identifier and run the check. Results
            include profile URLs, status and per-platform confidence.
          </p>
        </div>
      )}
    </div>
  );
}
