import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { RiskTrendPoint } from '@/types';

interface RiskTrendChartProps {
  data: RiskTrendPoint[];
  height?: number;
}

/** Reference panel 1: cyan area chart, y 0-100, soft glow gradient fill, dot markers. */
export function RiskTrendChart({ data, height = 240 }: RiskTrendChartProps) {
  const last = data.length > 0 ? data[data.length - 1] : null;

  return (
    <div className="relative" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 10, right: 18, left: -18, bottom: 0 }}>
          <defs>
            <linearGradient id="riskTrendFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#22D3EE" stopOpacity={0.28} />
              <stop offset="100%" stopColor="#22D3EE" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="#16283F" strokeDasharray="3 6" vertical={false} />
          <XAxis
            dataKey="date"
            tickLine={false}
            axisLine={{ stroke: '#16283F' }}
            tickFormatter={(v: string) => {
              const d = new Date(v);
              return Number.isNaN(d.getTime()) ? v : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
            }}
            minTickGap={28}
          />
          <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tickLine={false} axisLine={false} width={40} />
          <Tooltip
            contentStyle={{
              background: '#0D1B2E',
              border: '1px solid #16283F',
              borderRadius: 10,
              fontSize: 12,
              color: '#E6EDF7',
            }}
            formatter={(value: number) => [value, 'Risk score']}
            labelFormatter={(label: string) => {
              const d = new Date(label);
              return Number.isNaN(d.getTime())
                ? label
                : d.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
            }}
          />
          <Area
            type="monotone"
            dataKey="score"
            stroke="#22D3EE"
            strokeWidth={2}
            fill="url(#riskTrendFill)"
            dot={{ r: 3, fill: '#22D3EE', strokeWidth: 0 }}
            activeDot={{ r: 5, fill: '#22D3EE', stroke: '#0A1424', strokeWidth: 2 }}
            filter="url(#glow)"
          />
        </AreaChart>
      </ResponsiveContainer>
      {last && (
        <span
          className="absolute right-2 top-2 rounded-md border border-accent/50 bg-accent/10 px-2 py-0.5 font-mono text-xs text-accent"
          aria-label="Latest risk score"
        >
          {last.score}
        </span>
      )}
      {data.length === 0 && (
        <div className="absolute inset-0 flex items-center justify-center">
          <p className="text-xs text-text-muted">No trend data yet — run an assessment to start tracking.</p>
        </div>
      )}
    </div>
  );
}

export default RiskTrendChart;
