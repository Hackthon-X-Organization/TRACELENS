import { SEVERITY_COLORS, type Severity } from '@/types';

const LABELS: Record<string, string> = {
  critical: 'Critical',
  high: 'High',
  medium: 'Medium',
  low: 'Low',
  info: 'Info',
  none: 'None',
};

interface SeverityBadgeProps {
  severity: string;
  className?: string;
  dot?: boolean;
}

/** Pill badge: 15% opacity tinted bg + solid colored text + 1px colored border. */
export function SeverityBadge({ severity, className = '', dot = true }: SeverityBadgeProps) {
  const color = SEVERITY_COLORS[severity as Severity] ?? SEVERITY_COLORS.info;
  const label = LABELS[severity] ?? severity;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${className}`}
      style={{ borderColor: `${color}66`, backgroundColor: `${color}26`, color }}
    >
      {dot && <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: color }} />}
      {label}
    </span>
  );
}

export default SeverityBadge;
