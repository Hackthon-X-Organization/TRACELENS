import type { CategoryDistribution } from '@/types';

interface CategoryBarsProps {
  items: CategoryDistribution[];
}

/** Reference panel 1: horizontal cyan bars with % labels. */
export function CategoryBars({ items }: CategoryBarsProps) {
  const max = Math.max(...items.map((i) => i.value), 1);
  return (
    <ul className="flex flex-col gap-4">
      {items.map((item) => (
        <li key={item.category}>
          <div className="mb-1.5 flex items-center justify-between text-xs">
            <span className="text-text-secondary">{item.label}</span>
            <span className="font-mono text-text-primary">{item.value}%</span>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-white/[0.05]">
            <div
              className="h-full rounded-full transition-all duration-700"
              style={{
                width: `${Math.round((item.value / max) * 100)}%`,
                background: 'linear-gradient(90deg, #2563EB, #22D3EE)',
                boxShadow: '0 0 10px rgba(34,211,238,.35)',
              }}
            />
          </div>
        </li>
      ))}
      {items.length === 0 && <li className="text-xs text-text-muted">No category data yet.</li>}
    </ul>
  );
}

export default CategoryBars;
