import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Crosshair } from 'lucide-react';
import { assessmentsApi } from '@/services/api';
import type { AssessmentOut, ScanModule } from '@/types';
import { SampleBadge } from './SampleBadge';
import Spinner from './Spinner';

interface AssessmentPickerProps {
  value: string | null;
  onChange: (assessment: AssessmentOut | null, id: string | null) => void;
  /** Only enable assessments whose scope permits this module for the target bar. */
  module?: ScanModule;
  className?: string;
}

/** Select of assessments for the active workspace; defaults to the most recent. */
export function AssessmentPicker({ value, onChange, module, className = '' }: AssessmentPickerProps) {
  const [assessments, setAssessments] = useState<AssessmentOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await assessmentsApi.list({ page_size: 50 });
      const usable = module ? list.filter((a) => a.allowed_modules.includes(module)) : list;
      setAssessments(usable);
      const stored = value && usable.some((a) => a.id === value) ? value : usable[0]?.id ?? null;
      if (stored !== value) {
        onChange(usable.find((a) => a.id === stored) ?? null, stored);
      }
    } catch {
      setError('Could not load assessments.');
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [module]);

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-xs text-text-muted">
        <Spinner size={14} /> Loading assessments…
      </div>
    );
  }

  if (error) {
    return <p className="text-xs text-danger">{error}</p>;
  }

  if (assessments.length === 0) {
    return (
      <p className="flex flex-wrap items-center gap-2 text-xs text-warning">
        No assessment with this module enabled.{' '}
        <Link to="/assessments/new" className="tl-btn-ghost !px-2.5 !py-1 text-[11px]">
          <Crosshair className="h-3 w-3" /> Create one
        </Link>
      </p>
    );
  }

  const selected = assessments.find((a) => a.id === value) ?? null;

  return (
    <div className={`flex flex-col gap-1 ${className}`}>
      <select
        className="tl-select"
        value={value ?? ''}
        onChange={(e) => onChange(assessments.find((a) => a.id === e.target.value) ?? null, e.target.value || null)}
        aria-label="Assessment"
      >
        {assessments.map((a) => (
          <option key={a.id} value={a.id}>
            {a.name} — {a.status}
          </option>
        ))}
      </select>
      {selected?.is_demo && <SampleBadge className="w-fit" />}
    </div>
  );
}

export default AssessmentPicker;
