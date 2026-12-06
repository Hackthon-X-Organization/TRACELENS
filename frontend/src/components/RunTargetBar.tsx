import { AlertTriangle, CheckCircle2, Loader2, Play } from 'lucide-react';
import StatusBadge from './StatusBadge';
import type { ScanJobOut } from '@/types';

interface RunTargetBarProps {
  target: string;
  onTargetChange: (v: string) => void;
  placeholder: string;
  onRun: () => void;
  running: boolean;
  job: ScanJobOut | null;
  error: string | null;
}

/** Target input + Run button + inline job progress used on module pages. */
export function RunTargetBar({ target, onTargetChange, placeholder, onRun, running, job, error }: RunTargetBarProps) {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-stretch gap-2">
        <input
          className="tl-input flex-1 min-w-[220px] font-mono"
          value={target}
          onChange={(e) => onTargetChange(e.target.value)}
          placeholder={placeholder}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !running) onRun();
          }}
        />
        <button type="button" onClick={onRun} disabled={running || !target.trim()} className="tl-btn-primary">
          {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
          {running ? 'Scanning…' : 'Run check'}
        </button>
      </div>

      {running && job && (
        <div className="flex items-center gap-3 rounded-lg border border-accent/40 bg-accent/[0.06] px-3.5 py-2.5">
          <div className="h-1.5 w-full max-w-xs overflow-hidden rounded-full bg-white/10">
            <div
              className="h-full rounded-full bg-accent transition-all duration-500"
              style={{ width: `${Math.max(5, job.progress)}%`, boxShadow: '0 0 8px rgba(34,211,238,.5)' }}
            />
          </div>
          <span className="font-mono text-xs text-accent">{job.progress}%</span>
          <StatusBadge status={job.status} dot={false} />
        </div>
      )}

      {error && (
        <p className="flex items-center gap-1.5 rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger" role="alert">
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" /> {error}
        </p>
      )}
    </div>
  );
}

/** Warning chips for ScanOutcome.errors (rate limits, source failures…). */
export function OutcomeErrors({ errors }: { errors: string[] }) {
  if (errors.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-2">
      {errors.map((e, i) => (
        <span
          key={i}
          className="inline-flex items-center gap-1.5 rounded-full border border-warning/50 bg-warning/10 px-2.5 py-1 text-[11px] text-warning"
        >
          <AlertTriangle className="h-3 w-3" /> {e}
        </span>
      ))}
    </div>
  );
}

export function ScanDoneNote({ job }: { job: ScanJobOut }) {
  if (job.status !== 'completed') return null;
  return (
    <p className="flex items-center gap-1.5 text-xs text-text-muted">
      <CheckCircle2 className="h-3.5 w-3.5 text-success" />
      {job.summary || 'Scan completed.'}
    </p>
  );
}

export default RunTargetBar;
