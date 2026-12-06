import { useCallback, useEffect, useState } from 'react';
import { Lock, ShieldOff } from 'lucide-react';
import PageHeader from '@/components/PageHeader';
import Panel from '@/components/Panel';
import SearchInput from '@/components/SearchInput';
import Spinner from '@/components/Spinner';
import EmptyState from '@/components/EmptyState';
import ErrorBanner from '@/components/ErrorBanner';
import StatusBadge from '@/components/StatusBadge';
import { useAuth } from '@/context/AuthContext';
import { auditApi, errMessage } from '@/services/api';
import { isAxiosStatus } from '@/services/api';
import type { AuditOut, AuditPage } from '@/types';

const PAGE_SIZE = 25;

function fmtTime(d: string): string {
  const date = new Date(d);
  return Number.isNaN(date.getTime())
    ? d
    : date.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

export default function AuditLogs() {
  const { user } = useAuth();
  const [items, setItems] = useState<AuditOut[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [action, setAction] = useState('');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [restricted, setRestricted] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    setRestricted(false);
    try {
      const data: AuditPage = await auditApi.list({
        action: action || undefined,
        page,
        page_size: PAGE_SIZE,
      });
      setItems(data.items);
      setTotal(data.total);
    } catch (err) {
      if (isAxiosStatus(err, 403)) {
        setRestricted(true);
      } else {
        setError(errMessage(err, 'Audit logs could not be loaded.'));
      }
    } finally {
      setLoading(false);
    }
  }, [action, page]);

  useEffect(() => {
    void load();
  }, [load]);

  const canView = user?.role === 'administrator' || user?.role === 'auditor';

  if (restricted || (!canView && !loading && !error)) {
    return (
      <div className="mx-auto max-w-4xl">
        <PageHeader title="Audit Logs" subtitle="Immutable trail of security-relevant platform actions." />
        <EmptyState
          icon={Lock}
          title="Restricted"
          description="Audit logs are available to administrator and auditor roles only. Contact your platform administrator if you need access."
          className="!py-20"
        />
      </div>
    );
  }

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const filtered = search
    ? items.filter(
        (a) =>
          a.user_email?.toLowerCase().includes(search.toLowerCase()) ||
          a.action.toLowerCase().includes(search.toLowerCase()) ||
          (a.target ?? '').toLowerCase().includes(search.toLowerCase()),
      )
    : items;

  return (
    <div className="mx-auto max-w-7xl">
      <PageHeader
        title="Audit Logs"
        subtitle="Immutable trail of security-relevant platform actions."
        right={
          <SearchInput value={search} onChange={setSearch} placeholder="Filter user / action / target…" className="w-64" />
        }
      />

      <Panel className="mb-4">
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2 text-xs text-text-secondary">
            Action
            <select
              className="tl-select w-56"
              value={action}
              onChange={(e) => {
                setAction(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All actions</option>
              {Array.from(new Set(items.map((i) => i.action))).map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </select>
          </label>
          <span className="text-xs text-text-muted">
            {total} record(s){action ? ` for “${action}”` : ''}
          </span>
        </div>
      </Panel>

      {error && <ErrorBanner message={error} onRetry={load} className="mb-4" />}

      <Panel bodyClassName="!p-0">
        {loading ? (
          <div className="flex justify-center py-16">
            <Spinner size={24} label="Loading audit trail…" />
          </div>
        ) : filtered.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={ShieldOff}
              title="No audit records"
              description="Actions such as assessment creation, authorization changes and finding updates are recorded here."
            />
          </div>
        ) : (
          <div className="scrollbar-thin overflow-x-auto">
            <table className="w-full min-w-[860px] text-sm">
              <thead>
                <tr className="border-b border-tline/70">
                  <th className="tl-table-header px-5 py-3">Time</th>
                  <th className="tl-table-header px-4 py-3">User</th>
                  <th className="tl-table-header px-4 py-3">Action</th>
                  <th className="tl-table-header px-4 py-3">Assessment</th>
                  <th className="tl-table-header px-4 py-3">Target</th>
                  <th className="tl-table-header px-4 py-3">Result</th>
                  <th className="tl-table-header px-5 py-3">IP</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((a) => (
                  <tr key={a.id} className="tl-table-row-hover border-b border-tline/40 last:border-0">
                    <td className="whitespace-nowrap px-5 py-3 font-mono text-xs text-text-secondary">{fmtTime(a.created_at)}</td>
                    <td className="max-w-[180px] truncate px-4 py-3 text-text-secondary">{a.user_email ?? a.user_id}</td>
                    <td className="px-4 py-3">
                      <code className="rounded-md border border-accent/40 bg-accent/10 px-2 py-0.5 font-mono text-[11px] text-accent">
                        {a.action}
                      </code>
                    </td>
                    <td className="max-w-[160px] truncate px-4 py-3 font-mono text-xs text-text-muted">{a.assessment_id ?? '—'}</td>
                    <td className="max-w-[180px] truncate px-4 py-3 font-mono text-xs text-text-secondary">{a.target ?? '—'}</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={a.result} />
                    </td>
                    <td className="px-5 py-3 font-mono text-xs text-text-muted">{a.ip_address ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="mt-4 flex items-center justify-between">
          <span className="text-xs text-text-muted">
            Page {page} of {totalPages}
          </span>
          <div className="flex gap-2">
            <button type="button" className="tl-btn-ghost" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
              Previous
            </button>
            <button type="button" className="tl-btn-ghost" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
