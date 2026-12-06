import { AlertTriangle } from 'lucide-react';
import type { ReactNode } from 'react';

interface ErrorBannerProps {
  message: string;
  onRetry?: () => void;
  className?: string;
  children?: ReactNode;
}

export function ErrorBanner({ message, onRetry, className = '', children }: ErrorBannerProps) {
  return (
    <div
      className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border border-danger/40 bg-danger/[0.08] px-4 py-3 ${className}`}
      role="alert"
    >
      <div className="flex items-start gap-2.5">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-danger" />
        <div>
          <p className="text-sm font-medium text-text-primary">{message}</p>
          {children}
        </div>
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className="tl-btn-ghost !py-1.5">
          Retry
        </button>
      )}
    </div>
  );
}

export default ErrorBanner;
