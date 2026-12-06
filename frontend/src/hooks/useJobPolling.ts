import { useCallback, useEffect, useRef, useState } from 'react';
import { scansApi } from '@/services/api';
import { isAxiosStatus } from '@/services/api';
import type { ScanJobOut } from '@/types';

const TERMINAL_STATUSES = new Set(['completed', 'failed']);

/**
 * Poll a scan job every 1.5s until completed/failed.
 * Stops polling after ~5 minutes of inactivity as a safety valve.
 */
export function useJobPolling(jobId: string | null, onDone?: (job: ScanJobOut) => void) {
  const [job, setJob] = useState<ScanJobOut | null>(null);
  const [pollError, setPollError] = useState<string | null>(null);
  const doneRef = useRef(false);

  const reset = useCallback(() => {
    setJob(null);
    setPollError(null);
    doneRef.current = false;
  }, []);

  useEffect(() => {
    if (!jobId) {
      reset();
      return;
    }
    doneRef.current = false;
    let cancelled = false;
    const startedAt = Date.now();

    const tick = async () => {
      try {
        const next = await scansApi.job(jobId);
        if (cancelled) return;
        setJob(next);
        setPollError(null);
        if (TERMINAL_STATUSES.has(next.status) && !doneRef.current) {
          doneRef.current = true;
          onDone?.(next);
        }
      } catch (err) {
        if (cancelled) return;
        if (isAxiosStatus(err, 404)) {
          setPollError('Job not found.');
          doneRef.current = true;
        } else {
          setPollError('Lost connection to the job status endpoint.');
        }
      }
    };

    void tick();
    const interval = window.setInterval(() => {
      if (doneRef.current || Date.now() - startedAt > 300_000) {
        window.clearInterval(interval);
        return;
      }
      void tick();
    }, 1500);

    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId]);

  return { job, pollError, running: job !== null && !TERMINAL_STATUSES.has(job.status) };
}
