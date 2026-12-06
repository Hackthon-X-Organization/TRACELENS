import { Check } from 'lucide-react';

export type StepState = 'pending' | 'active' | 'done';

export interface Step {
  label: string;
  state: StepState;
}

interface StepperProps {
  steps: string[];
  current: number; // index of active step
  doneUpTo?: number; // indices < this are marked done
  className?: string;
}

/** 4-step stepper: numbered circles, check icons for done, pulsing ring on active. */
export function Stepper({ steps, current, doneUpTo, className = '' }: StepperProps) {
  const doneCount = doneUpTo ?? Math.max(0, current);

  return (
    <ol className={`flex flex-wrap items-center gap-x-2 gap-y-3 ${className}`} aria-label="Progress">
      {steps.map((label, i) => {
        const state: StepState = i < doneCount ? 'done' : i === current ? 'active' : 'pending';
        return (
          <li key={label} className="flex items-center gap-2">
            <div className="relative flex items-center gap-2">
              {state === 'active' && (
                <span
                  className="absolute left-2 top-1/2 h-7 w-7 -translate-x-1/2 -translate-y-1/2 rounded-full border border-accent/60 animate-pulse-ring"
                  aria-hidden
                />
              )}
              <span
                className={`relative flex h-7 w-7 items-center justify-center rounded-full border text-xs font-semibold transition-colors duration-200 ${
                  state === 'done'
                    ? 'border-success/60 bg-success/15 text-success'
                    : state === 'active'
                      ? 'border-accent bg-accent/15 text-accent'
                      : 'border-tline bg-bg-panel2 text-text-muted'
                }`}
              >
                {state === 'done' ? <Check className="h-3.5 w-3.5" /> : i + 1}
              </span>
              <span
                className={`text-sm font-medium transition-colors duration-200 ${
                  state === 'active' ? 'text-text-primary' : state === 'done' ? 'text-text-secondary' : 'text-text-muted'
                }`}
              >
                {label}
              </span>
            </div>
            {i < steps.length - 1 && <span className="mx-1 hidden h-px w-10 bg-tline md:block" aria-hidden />}
          </li>
        );
      })}
    </ol>
  );
}

export default Stepper;
