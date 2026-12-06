import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Blocks,
  CheckCircle2,
  ExternalLink,
  FileKey,
  Github,
  Globe,
  KeyRound,
  Radar,
  RefreshCw,
  XCircle,
} from 'lucide-react';
import PageHeader from '@/components/PageHeader';
import Panel from '@/components/Panel';
import Spinner from '@/components/Spinner';
import EmptyState from '@/components/EmptyState';
import ErrorBanner from '@/components/ErrorBanner';
import { useToast } from '@/context/ToastContext';
import { useAuth } from '@/context/AuthContext';
import { errMessage, integrationsApi } from '@/services/api';
import type { IntegrationHealthOut, IntegrationOut } from '@/types';

const META: Record<string, { icon: typeof Globe; docs: string }> = {
  hibp: { icon: Radar, docs: 'https://haveibeenpwned.com/API/v3' },
  github: { icon: Github, docs: 'https://docs.github.com/rest' },
  crtsh: { icon: FileKey, docs: 'https://crt.sh/' },
  rdap: { icon: Globe, docs: 'https://www.icann.org/rdap' },
  dns: { icon: Globe, docs: 'https://dns.google/' },
  mitre: { icon: Blocks, docs: 'https://attack.mitre.org/' },
  siem: { icon: Activity, docs: '/api/v1/findings/export' },
};

const DEFAULTS: Record<string, { label: string; description: string }> = {
  hibp: { label: 'Have I Been Pwned', description: 'Breach metadata for email exposure checks. Requires a paid API key.' },
  github: { label: 'GitHub', description: 'Repository metadata and code search for secret detection. Optional token raises rate limits.' },
  crtsh: { label: 'Certificate Transparency (crt.sh)', description: 'Public CT log search for subdomain and certificate discovery.' },
  rdap: { label: 'RDAP', description: 'Domain registration data: registrar, dates and status.' },
  dns: { label: 'DNS Resolvers', description: 'Public DNS lookups for records and mail-security policies.' },
  mitre: { label: 'MITRE ATT&CK', description: 'Local knowledge base mapping findings to techniques and tactics.' },
  siem: { label: 'SIEM Export', description: 'SIEM-friendly JSON export of findings via the export endpoint.' },
};

export default function Integrations() {
  const toast = useToast();
  const { user } = useAuth();
  const isAdmin = user?.role === 'administrator';

  const [integrations, setIntegrations] = useState<IntegrationOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [keys, setKeys] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState<string | null>(null);
  const [checking, setChecking] = useState<string | null>(null);
  const [health, setHealth] = useState<Record<string, IntegrationHealthOut>>({});

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await integrationsApi.list();
      setIntegrations(list);
    } catch (err) {
      setError(errMessage(err, 'Integrations could not be loaded.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const patch = async (name: string, body: { enabled?: boolean; config?: { api_key?: string } }) => {
    setSaving(name);
    try {
      const updated = await integrationsApi.update(name, body);
      setIntegrations((prev) => prev.map((i) => (i.name === name ? updated : i)));
      setKeys((prev) => ({ ...prev, [name]: '' }));
    } catch (err) {
      toast.error('Update failed', errMessage(err));
    } finally {
      setSaving(null);
    }
  };

  const checkHealth = async (name: string) => {
    setChecking(name);
    try {
      const result = await integrationsApi.healthCheck(name);
      setHealth((prev) => ({ ...prev, [name]: result }));
    } catch (err) {
      setHealth((prev) => ({
        ...prev,
        [name]: { status: 'error', detail: errMessage(err), latency_ms: 0 },
      }));
    } finally {
      setChecking(null);
    }
  };

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Integrations"
        subtitle="Connect external data sources and export channels."
        right={
          !isAdmin ? (
            <span className="rounded-lg border border-tline bg-bg-panel px-3 py-1.5 text-xs text-text-muted">
              Read-only — administrator required to configure
            </span>
          ) : undefined
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} className="mb-4" />}

      {loading ? (
        <div className="flex justify-center py-16">
          <Spinner size={24} label="Loading integrations…" />
        </div>
      ) : integrations.length === 0 ? (
        <EmptyState icon={Blocks} title="No integrations registered" description="The integration registry is empty — check the backend health." />
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {integrations.map((i) => {
            const meta = META[i.name] ?? { icon: Blocks, docs: undefined };
            const fallback = DEFAULTS[i.name as string] ?? { label: i.name, description: '' };
            const Icon = meta.icon;
            const h = health[i.name];
            const statusColor = h
              ? h.status === 'ok'
                ? '#22C55E'
                : h.status === 'error'
                  ? '#EF4444'
                  : '#F59E0B'
              : i.configured
                ? '#22C55E'
                : '#64748B';
            return (
              <Panel
                key={i.name}
                title={
                  <span className="flex items-center gap-2">
                    <Icon className="h-4 w-4 text-accent" />
                    {i.label || fallback.label}
                  </span>
                }
                right={
                  <div className="flex items-center gap-2">
                    <span className="flex items-center gap-1.5 text-[11px] text-text-muted">
                      <span className="h-2 w-2 rounded-full" style={{ backgroundColor: statusColor }} />
                      {h ? h.status : i.configured ? 'configured' : i.enabled ? 'enabled' : 'not configured'}
                    </span>
                    <button
                      type="button"
                      role="switch"
                      aria-checked={i.enabled}
                      disabled={!isAdmin}
                      onClick={() => void patch(i.name, { enabled: !i.enabled })}
                      className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors duration-200 disabled:opacity-40 ${
                        i.enabled ? 'bg-accent2' : 'bg-tline'
                      }`}
                      aria-label={`Enable ${i.label}`}
                    >
                      <span
                        className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform duration-200 ${
                          i.enabled ? 'translate-x-6' : 'translate-x-1'
                        }`}
                      />
                    </button>
                  </div>
                }
              >
                <p className="text-xs leading-relaxed text-text-secondary">{i.description || fallback.description}</p>

                {meta.docs && (
                  <a href={meta.docs} target="_blank" rel="noreferrer noopener" className="mt-2 inline-flex items-center gap-1 text-[11px] text-accent hover:underline">
                    Documentation <ExternalLink className="h-3 w-3" />
                  </a>
                )}

                <div className="mt-4 flex flex-wrap items-center gap-2">
                  <div className="relative min-w-[200px] flex-1">
                    <KeyRound className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted" />
                    <input
                      type="password"
                      className="tl-input pl-9 text-xs"
                      placeholder={i.name === 'github' ? 'Optional token' : 'API key'}
                      value={keys[i.name] ?? ''}
                      onChange={(e) => setKeys((prev) => ({ ...prev, [i.name]: e.target.value }))}
                      disabled={!isAdmin}
                      autoComplete="off"
                    />
                  </div>
                  <button
                    type="button"
                    disabled={!isAdmin || saving === i.name || !(keys[i.name] ?? '').trim()}
                    onClick={() => void patch(i.name, { config: { api_key: keys[i.name].trim() } })}
                    className="tl-btn-ghost !py-1.5 text-xs"
                  >
                    {saving === i.name ? <Spinner size={12} /> : null} Save key
                  </button>
                  <button type="button" disabled={checking === i.name} onClick={() => void checkHealth(i.name)} className="tl-btn-ghost !py-1.5 text-xs">
                    {checking === i.name ? <Spinner size={12} /> : <RefreshCw className="h-3.5 w-3.5" />} Health check
                  </button>
                </div>

                {h && (
                  <p
                    className={`mt-2.5 flex items-center gap-1.5 text-xs ${
                      h.status === 'ok' ? 'text-success' : h.status === 'error' ? 'text-danger' : 'text-warning'
                    }`}
                  >
                    {h.status === 'ok' ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}
                    {h.detail}
                    <span className="ml-auto font-mono text-text-muted">{h.latency_ms} ms</span>
                  </p>
                )}
              </Panel>
            );
          })}
        </div>
      )}
    </div>
  );
}
