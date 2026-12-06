import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import { SEVERITY_COLORS, type Severity, type SeverityCount } from '@/types';

interface RiskDonutProps {
  score: number;
  distribution: SeverityCount[];
  height?: number;
}

const LABELS: Record<string, string> = {
  critical: 'Critical',
  high: 'High',
  medium: 'Medium',
  low: 'Low',
  info: 'Info',
};

/** Reference panel 1: thick donut with center score + right legend with counts and %. */
export function RiskDonut({ score, distribution, height = 200 }: RiskDonutProps) {
  const total = distribution.reduce((sum, d) => sum + d.count, 0);
  const data = distribution.filter((d) => d.count > 0);

  return (
    <div className="flex items-center gap-4">
      <div className="relative shrink-0" style={{ width: height, height }}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data.length > 0 ? data : [{ severity: 'none', count: 1 }]}
              dataKey="count"
              nameKey="severity"
              innerRadius="72%"
              outerRadius="94%"
              paddingAngle={data.length > 1 ? 2 : 0}
              strokeWidth={0}
              startAngle={90}
              endAngle={-270}
            >
              {(data.length > 0 ? data : [{ severity: 'none', count: 1 }]).map((entry) => (
                <Cell
                  key={entry.severity}
                  fill={SEVERITY_COLORS[entry.severity as Severity] ?? '#2563EB'}
                  opacity={data.length === 0 ? 0.25 : 1}
                />
              ))}
            </Pie>
            <Tooltip
              contentStyle={{
                background: '#0D1B2E',
                border: '1px solid #16283F',
                borderRadius: 10,
                fontSize: 12,
                color: '#E6EDF7',
              }}
              formatter={(value: number, name: string) => [value, LABELS[name] ?? name]}
            />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="font-mono text-2xl font-semibold text-text-primary">{score}</span>
          <span className="text-[11px] text-text-muted">Score</span>
        </div>
      </div>

      <ul className="flex min-w-0 flex-1 flex-col gap-2.5">
        {distribution.map((d) => {
          const pct = total > 0 ? Math.round((d.count / total) * 100) : 0;
          const color = SEVERITY_COLORS[d.severity] ?? SEVERITY_COLORS.info;
          return (
            <li key={d.severity} className="flex items-center gap-2 text-xs">
              <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: color }} />
              <span className="flex-1 text-text-secondary">{LABELS[d.severity] ?? d.severity}</span>
              <span className="font-mono text-text-primary">{d.count}</span>
              <span className="w-9 text-right font-mono text-text-muted">{pct}%</span>
            </li>
          );
        })}
        {distribution.length === 0 && <li className="text-xs text-text-muted">No findings recorded yet.</li>}
      </ul>
    </div>
  );
}

export default RiskDonut;
