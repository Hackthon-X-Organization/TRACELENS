import type { ReactNode } from 'react';

interface TabsProps {
  tabs: { id: string; label: ReactNode }[];
  active: string;
  onChange: (id: string) => void;
  className?: string;
}

/** Underline-style tab row with cyan active underline (reference panel 4). */
export function Tabs({ tabs, active, onChange, className = '' }: TabsProps) {
  return (
    <div className={`flex gap-1 overflow-x-auto border-b border-tline ${className}`} role="tablist">
      {tabs.map((tab) => {
        const isActive = tab.id === active;
        return (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={isActive}
            onClick={() => onChange(tab.id)}
            className={`relative whitespace-nowrap px-4 py-2.5 text-sm font-medium transition-colors duration-200 ${
              isActive ? 'text-accent' : 'text-text-secondary hover:text-text-primary'
            }`}
          >
            {tab.label}
            {isActive && (
              <span className="absolute inset-x-2 bottom-0 h-0.5 rounded-full bg-accent shadow-glow-soft" aria-hidden />
            )}
          </button>
        );
      })}
    </div>
  );
}

export default Tabs;
