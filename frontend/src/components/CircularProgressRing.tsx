import { useEffect, useState } from 'react';

interface CircularProgressRingProps {
  percent: number;
  size?: number;
  stroke?: number;
  label?: string;
  sublabel?: string;
  color?: string;
  suffix?: string;
}

/** SVG ring with animated stroke-dashoffset, value in the center. */
export function CircularProgressRing({
  percent,
  size = 180,
  stroke = 10,
  label,
  sublabel,
  color = '#22D3EE',
  suffix = '%',
}: CircularProgressRingProps) {
  const [animated, setAnimated] = useState(0);
  const pct = Math.max(0, Math.min(100, Math.round(percent)));

  useEffect(() => {
    const t = window.setTimeout(() => setAnimated(pct), 80);
    return () => window.clearTimeout(t);
  }, [pct]);

  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (animated / 100) * circumference;

  return (
    <div className="relative inline-flex flex-col items-center" style={{ width: size }}>
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="-rotate-90">
          <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="#16283F" strokeWidth={stroke} />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke={color}
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            style={{ transition: 'stroke-dashoffset 900ms cubic-bezier(0.4,0,0.2,1)', filter: 'drop-shadow(0 0 6px rgba(34,211,238,.45))' }}
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="font-mono text-3xl font-semibold text-text-primary">
            {pct}
            {suffix}
          </span>
          {label && <span className="mt-0.5 text-xs text-text-secondary">{label}</span>}
        </div>
      </div>
      {sublabel && <span className="mt-3 max-w-[240px] text-center text-xs text-text-muted">{sublabel}</span>}
    </div>
  );
}

export default CircularProgressRing;
