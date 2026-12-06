const STATUS_CONFIG: Record<string, { label: string; color: string }> = {
  new: { label: 'New', color: '#818CF8' },
  in_progress: { label: 'In Progress', color: '#2563EB' },
  remediated: { label: 'Resolved', color: '#22C55E' },
  false_positive: { label: 'False Positive', color: '#64748B' },
  accepted_risk: { label: 'Accepted Risk', color: '#F59E0B' },
  // assessment / job statuses
  draft: { label: 'Draft', color: '#64748B' },
  queued: { label: 'Queued', color: '#F59E0B' },
  running: { label: 'Running', color: '#22D3EE' },
  completed: { label: 'Completed', color: '#22C55E' },
  failed: { label: 'Failed', color: '#EF4444' },
  expired: { label: 'Expired', color: '#64748B' },
  open: { label: 'Open', color: '#F59E0B' },
  resolved: { label: 'Resolved', color: '#22C55E' },
  verified: { label: 'Verified', color: '#22C55E' },
  manual_required: { label: 'Manual Review', color: '#F59E0B' },
  success: { label: 'Success', color: '#22C55E' },
  failure: { label: 'Failure', color: '#EF4444' },
  denied: { label: 'Denied', color: '#F59E0B' },
  ok: { label: 'Healthy', color: '#22C55E' },
  error: { label: 'Error', color: '#EF4444' },
  degraded: { label: 'Degraded', color: '#F59E0B' },
};

interface StatusBadgeProps {
  status: string;
  className?: string;
  dot?: boolean;
}

export function StatusBadge({ status, className = '', dot = true }: StatusBadgeProps) {
  const cfg = STATUS_CONFIG[status] ?? { label: status.replace(/_/g, ' '), color: '#8CA3C3' };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${className}`}
      style={{ borderColor: `${cfg.color}66`, backgroundColor: `${cfg.color}22`, color: cfg.color }}
    >
      {dot && <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: cfg.color }} />}
      {cfg.label.charAt(0).toUpperCase() + cfg.label.slice(1)}
    </span>
  );
}

export default StatusBadge;
