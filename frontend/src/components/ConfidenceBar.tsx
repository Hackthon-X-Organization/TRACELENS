interface ConfidenceBarProps {
  value: number;
  className?: string;
  color?: string;
  showLabel?: boolean;
}

/** Slim horizontal confidence bar (0-100). */
export function ConfidenceBar({ value, className = '', color = '#22D3EE', showLabel = true }: ConfidenceBarProps) {
  const pct = Math.max(0, Math.min(100, Math.round(value)));
  return (
    <div className={`flex items-center gap-2 ${className}`}>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.06]">
        <div
          className="h-full rounded-full transition-all duration-500"
          style={{ width: `${pct}%`, backgroundColor: color, boxShadow: `0 0 8px ${color}55` }}
        />
      </div>
      {showLabel && <span className="w-8 shrink-0 text-right font-mono text-xs text-text-secondary">{pct}%</span>}
    </div>
  );
}

export default ConfidenceBar;
