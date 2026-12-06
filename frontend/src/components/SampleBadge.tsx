interface SampleBadgeProps {
  className?: string;
}

/** Amber "SAMPLE DATA" chip shown whenever is_demo is true. */
export function SampleBadge({ className = '' }: SampleBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-md border border-warning/60 bg-warning/10 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-warning ${className}`}
      title="Clearly-labeled sample data — not a real scan result"
    >
      <svg viewBox="0 0 12 12" className="h-2.5 w-2.5" fill="currentColor" aria-hidden>
        <path d="M6 1 11.5 11H.5L6 1Zm-.75 4v3h1.5V5h-1.5Zm0 4v1.5h1.5V9h-1.5Z" />
      </svg>
      Sample Data
    </span>
  );
}

export default SampleBadge;
