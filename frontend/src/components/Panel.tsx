import type { ReactNode } from 'react';

interface PanelProps {
  title?: ReactNode;
  subtitle?: string;
  right?: ReactNode;
  className?: string;
  bodyClassName?: string;
  children: ReactNode;
}

/** Standard card container: rounded-xl, 1px tline border, soft shadow, subtle top gradient. */
export function Panel({ title, subtitle, right, className = '', bodyClassName = '', children }: PanelProps) {
  return (
    <section className={`tl-card ${className}`}>
      {(title || right) && (
        <header className="flex items-start justify-between gap-4 border-b border-tline/70 px-5 py-4">
          <div className="min-w-0">
            {title && <h2 className="text-sm font-semibold text-text-primary">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-text-secondary">{subtitle}</p>}
          </div>
          {right && <div className="shrink-0">{right}</div>}
        </header>
      )}
      <div className={`p-5 ${bodyClassName}`}>{children}</div>
    </section>
  );
}

export default Panel;
