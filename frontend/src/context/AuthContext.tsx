import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import type { UserOut } from '@/types';
import { authApi, requestAutoSession, TOKEN_KEY } from '@/services/api';

interface AuthContextValue {
  user: UserOut | null;
  token: string | null;
  /** True while the silent sign-in against the local server is in flight. */
  initializing: boolean;
  /** True when the local auto-session could not be established. */
  autoSessionFailed: boolean;
  retryAutoSession: () => void;
  updateUser: (user: UserOut) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/**
 * TraceLens runs on the operator's own machine (server bound to 127.0.0.1),
 * so there is no login screen: on boot the UI silently requests a local
 * session from /auth/auto-session and lands directly on the dashboard.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserOut | null>(null);
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(TOKEN_KEY));
  const [initializing, setInitializing] = useState<boolean>(true);
  const [autoSessionFailed, setAutoSessionFailed] = useState<boolean>(false);
  const [attempt, setAttempt] = useState<number>(0);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      setInitializing(true);
      setAutoSessionFailed(false);
      try {
        let current = localStorage.getItem(TOKEN_KEY);
        if (!current) {
          current = await requestAutoSession();
          if (cancelled) return;
        }
        if (!current) throw new Error('no local session available');
        const me = await authApi.me();
        if (cancelled) return;
        setToken(current);
        setUser(me);
      } catch {
        if (cancelled) return;
        localStorage.removeItem(TOKEN_KEY);
        setToken(null);
        setUser(null);
        setAutoSessionFailed(true);
      } finally {
        if (!cancelled) setInitializing(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  const retryAutoSession = useCallback(() => setAttempt((n) => n + 1), []);
  const updateUser = useCallback((next: UserOut) => setUser(next), []);

  const value = useMemo(
    () => ({ user, token, initializing, autoSessionFailed, retryAutoSession, updateUser }),
    [user, token, initializing, autoSessionFailed, retryAutoSession, updateUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
