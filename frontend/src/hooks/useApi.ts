import { useCallback, useRef, useState } from 'react';
import { errMessage } from '@/services/api';

interface UseApiState {
  loading: boolean;
  error: string | null;
}

/**
 * Small loading/error wrapper around async calls.
 * `execute` resolves with the fn result, or rejects — callers may try/catch.
 */
export function useApi() {
  const [state, setState] = useState<UseApiState>({ loading: false, error: null });
  const mounted = useRef(true);

  const execute = useCallback(async <T,>(fn: () => Promise<T>): Promise<T> => {
    setState({ loading: true, error: null });
    try {
      const result = await fn();
      if (mounted.current) setState({ loading: false, error: null });
      return result;
    } catch (err) {
      const message = errMessage(err);
      if (mounted.current) setState({ loading: false, error: message });
      throw err;
    }
  }, []);

  const setError = useCallback((message: string | null) => {
    if (mounted.current) setState((s) => ({ ...s, error: message }));
  }, []);

  return { ...state, execute, setError };
}
