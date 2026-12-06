import type { LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';

interface StatCardProps {
  icon: LucideIcon;
  label: string;
  value: string | number;
  delta?: string;
  deltaDirection?: 'up' | 'down';
  deltaTone?: 'positive' | 'negative' | 'neutral';
  iconBg?: string;
  iconColor?: string;
  valueColor?: string;
  suffix?: string;
}

/** Reference-style stat card: rounded-xl panel, tinted icon chip, big value, delta caption. */
export function StatCard({
  icon: Icon,
  label,
  value,
  delta,
  deltaDirection = 'up',
  deltaTone = 'neutral',
  iconBg = 'rgba(34,211,238,0.12)',
  iconColor = '#22D3EE',
  valueColor,
  suffix,
}: StatCardProps) {
  const toneClass =
    deltaTone === 'positive' ? 'text-success' : deltaTone === 'negative' ? 'text-danger' : 'text-text-secondary';
  return (
    <div className="tl-card group px-5 py-4 transition-colors duration-200 hover:border-tline-hover">
      <div className="flex items-center justify-between gap-3">
        <span
          className="flex h-10 w-10 items-center justify-center rounded-lg transition-transform duration-200 group-hover:scale-105"
          style={{ backgroundColor: iconBg }}
        >
          <Icon className="h-5 w-5" style={{ color: iconColor }} />
        </span>
        {delta && (
          <span className={`flex items-center gap-0.5 text-xs font-medium ${toneClass}`}>
            <span aria-hidden>{deltaDirection === 'up' ? '↑' : '↓'}</span>
            {delta}
          </span>
        )}
      </div>
      <div className="mt-3 flex items-baseline gap-1">
        <span className="font-mono text-2xl font-semibold tracking-tight" style={valueColor ? { color: valueColor } : undefined}>
          {value}
        </span>
        {suffix && <span className="font-mono text-sm text-text-muted">{suffix}</span>}
      </div>
      <p className="mt-1 text-xs text-text-secondary">{label}</p>
    </div>
  );
}

export function StatCardWrapper({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`tl-card px-5 py-4 ${className}`}>{children}</div>;
}

export default StatCard;
