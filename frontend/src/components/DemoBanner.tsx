import { FlaskConical } from 'lucide-react';

interface DemoBannerProps {
  className?: string;
}

/** Explains that this workspace contains clearly-labeled sample data. */
export function DemoBanner({ className = '' }: DemoBannerProps) {
  return (
    <div
      className={`flex items-start gap-2.5 rounded-xl border border-warning/40 bg-warning/[0.07] px-4 py-3 ${className}`}
      role="note"
    >
      <FlaskConical className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
      <p className="text-xs leading-relaxed text-text-secondary">
        <span className="font-semibold text-warning">Demo workspace.</span> Every record below is clearly labeled{' '}
        <span className="font-medium text-text-primary">SAMPLE DATA</span> and was seeded offline — no live targets were
        contacted.
      </p>
    </div>
  );
}

export default DemoBanner;
