import { useCallback, useEffect, useState } from 'react';
import { workspacesApi } from '@/services/api';
import { WORKSPACE_KEY } from '@/services/api';
import type { WorkspaceOut } from '@/types';

const STORAGE_EVENT = 'tracelens-workspace-change';

export function setStoredWorkspace(id: string | null): void {
  if (id) localStorage.setItem(WORKSPACE_KEY, id);
  else localStorage.removeItem(WORKSPACE_KEY);
  window.dispatchEvent(new Event(STORAGE_EVENT));
}

/**
 * Selected workspace id (persisted in localStorage) + workspace list.
 * Pages reuse this hook so the topbar selector and page data stay in sync.
 */
export function useWorkspace() {
  const [workspaces, setWorkspaces] = useState<WorkspaceOut[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(() => localStorage.getItem(WORKSPACE_KEY));
  const [loading, setLoading] = useState<boolean>(true);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const list = await workspacesApi.list();
      setWorkspaces(list);
      const stored = localStorage.getItem(WORKSPACE_KEY);
      if (stored && list.some((w) => w.id === stored)) {
        setSelectedId(stored);
      } else if (list.length > 0) {
        setStoredWorkspace(list[0].id);
        setSelectedId(list[0].id);
      } else {
        setStoredWorkspace(null);
        setSelectedId(null);
      }
    } catch {
      /* caller surfaces errors elsewhere */
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const onChange = () => setSelectedId(localStorage.getItem(WORKSPACE_KEY));
    window.addEventListener(STORAGE_EVENT, onChange);
    window.addEventListener('storage', onChange);
    return () => {
      window.removeEventListener(STORAGE_EVENT, onChange);
      window.removeEventListener('storage', onChange);
    };
  }, [refresh]);

  return { workspaces, selectedId, setSelectedId: setStoredWorkspace, refresh, loading };
}
