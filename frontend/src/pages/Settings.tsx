import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, KeyRound, Plus, Save, ShieldAlert, Trash2, UserCircle2 } from 'lucide-react';
import PageHeader from '@/components/PageHeader';
import Panel from '@/components/Panel';
import Modal from '@/components/Modal';
import Spinner from '@/components/Spinner';
import StatusBadge from '@/components/StatusBadge';
import { useToast } from '@/context/ToastContext';
import { useAuth } from '@/context/AuthContext';
import { useWorkspace } from '@/hooks/useWorkspace';
import { demoApi, errMessage, settingsApi, workspacesApi } from '@/services/api';
import type { RiskWeightsOut, WorkspaceOut } from '@/types';

const WEIGHT_KEYS = [
  { key: 'credential_exposure', label: 'Credential Exposure' },
  { key: 'infrastructure', label: 'Infrastructure' },
  { key: 'repository', label: 'Repository' },
  { key: 'account_exposure', label: 'Account Exposure' },
  { key: 'public_information', label: 'Public Information' },
] as const;

type WeightKey = (typeof WEIGHT_KEYS)[number]['key'];

function normalize(weights: Record<WeightKey, number>): Record<WeightKey, number> {
  const sum = WEIGHT_KEYS.reduce((s, w) => s + Math.max(0, weights[w.key]), 0);
  if (sum <= 0) {
    const even = Math.round(100 / WEIGHT_KEYS.length);
    return Object.fromEntries(WEIGHT_KEYS.map((w) => [w.key, even])) as Record<WeightKey, number>;
  }
  const scaled = WEIGHT_KEYS.map((w) => ({ key: w.key, value: Math.round((Math.max(0, weights[w.key]) / sum) * 100) }));
  // fix rounding drift on the last key
  const drift = 100 - scaled.reduce((s, w) => s + w.value, 0);
  scaled[scaled.length - 1].value += drift;
  return Object.fromEntries(scaled.map((w) => [w.key, w.value])) as Record<WeightKey, number>;
}

export default function SettingsPage() {
  const toast = useToast();
  const { user, updateUser } = useAuth();
  const { workspaces, refresh, selectedId } = useWorkspace();

  // profile
  const [fullName, setFullName] = useState(user?.full_name ?? '');
  const [password, setPassword] = useState('');
  const [profileSaving, setProfileSaving] = useState(false);

  // weights
  const [weights, setWeights] = useState<Record<WeightKey, number>>({
    credential_exposure: 30,
    infrastructure: 25,
    repository: 20,
    account_exposure: 15,
    public_information: 10,
  });
  const [weightsVersion, setWeightsVersion] = useState('1.0');
  const [weightsLoading, setWeightsLoading] = useState(true);
  const [weightsSaving, setWeightsSaving] = useState(false);

  // workspaces
  const [wsCreating, setWsCreating] = useState(false);
  const [wsName, setWsName] = useState('');
  const [wsClient, setWsClient] = useState('');
  const [wsDescription, setWsDescription] = useState('');
  const [wsList, setWsList] = useState<WorkspaceOut[]>(workspaces);
  const [wsSubmitting, setWsSubmitting] = useState(false);

  // danger zone
  const [reseedOpen, setReseedOpen] = useState(false);
  const [reseeding, setReseeding] = useState(false);

  const loadWeights = useCallback(async () => {
    setWeightsLoading(true);
    try {
      const data: RiskWeightsOut = await settingsApi.getRiskWeights();
      const w = data.weights as unknown as Record<string, number>;
      setWeights({
        credential_exposure: w.credential_exposure ?? 20,
        infrastructure: w.infrastructure ?? 20,
        repository: w.repository ?? 20,
        account_exposure: w.account_exposure ?? 20,
        public_information: w.public_information ?? 20,
      });
      setWeightsVersion(data.methodology_version ?? '1.0');
    } catch {
      /* non-admins may get 403 — keep defaults */
    } finally {
      setWeightsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadWeights();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    setWsList(workspaces);
  }, [workspaces]);

  const sum = WEIGHT_KEYS.reduce((s, w) => s + weights[w.key], 0);

  const saveProfile = async () => {
    setProfileSaving(true);
    try {
      const body: { full_name?: string; password?: string } = {};
      if (fullName.trim() && fullName.trim() !== user?.full_name) body.full_name = fullName.trim();
      if (password) body.password = password;
      if (Object.keys(body).length === 0) {
        toast.info('Nothing to save', 'Change your name or enter a new password first.');
        return;
      }
      const updated = await settingsApi.updateMe(body);
      updateUser(updated);
      setPassword('');
      toast.success('Profile saved', 'Your account details were updated.');
    } catch (err) {
      toast.error('Save failed', errMessage(err));
    } finally {
      setProfileSaving(false);
    }
  };

  const saveWeights = async () => {
    setWeightsSaving(true);
    try {
      const normalized = normalize(weights);
      setWeights(normalized);
      await settingsApi.putRiskWeights(normalized);
      toast.success('Risk weights saved', 'Workspace risk scores will be recomputed.');
    } catch (err) {
      toast.error('Save failed', errMessage(err));
    } finally {
      setWeightsSaving(false);
    }
  };

  const createWorkspace = async () => {
    if (!wsName.trim()) return;
    setWsSubmitting(true);
    try {
      const created = await workspacesApi.create({ name: wsName.trim(), client_name: wsClient.trim() || undefined, description: wsDescription.trim() || undefined });
      setWsCreating(false);
      setWsName('');
      setWsClient('');
      setWsDescription('');
      await refresh();
      toast.success('Workspace created', `${created.name} is ready to use.`);
    } catch (err) {
      toast.error('Could not create workspace', errMessage(err));
    } finally {
      setWsSubmitting(false);
    }
  };

  const reseed = async () => {
    setReseeding(true);
    try {
      const out = await demoApi.seed();
      toast.success('Demo data reseeded', out.detail || 'Sample workspace data was refreshed.');
      setReseedOpen(false);
      await refresh();
    } catch (err) {
      toast.error('Reseed failed', errMessage(err));
    } finally {
      setReseeding(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl">
      <PageHeader title="Settings" subtitle="Profile, risk methodology and workspace administration." />

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Profile */}
        <Panel title="Profile" subtitle="Your personal account details">
          <div className="flex items-center gap-3 pb-4">
            <span className="flex h-12 w-12 items-center justify-center rounded-full border border-accent/40 bg-gradient-to-br from-accent2/30 to-accent/10 text-accent">
              <UserCircle2 className="h-6 w-6" />
            </span>
            <div>
              <p className="text-sm font-medium text-text-primary">{user?.email}</p>
              <p className="mt-0.5">
                <StatusBadge status={user?.role ?? ''} dot={false} />
              </p>
            </div>
          </div>

          <label className="block">
            <span className="tl-label">Full name</span>
            <input className="tl-input" value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Alex Morgan" />
          </label>
          <label className="mt-3 block">
            <span className="tl-label">New password (optional)</span>
            <div className="relative">
              <KeyRound className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted" />
              <input
                type="password"
                className="tl-input pl-9"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Leave blank to keep current"
                autoComplete="new-password"
              />
            </div>
          </label>
          <button type="button" onClick={() => void saveProfile()} disabled={profileSaving} className="tl-btn-primary mt-4">
            {profileSaving ? <Spinner size={14} /> : <Save className="h-4 w-4" />} Save profile
          </button>
        </Panel>

        {/* Risk weights */}
        <Panel
          title="Risk Weights"
          subtitle={`Methodology v${weightsVersion} — five category weights summing to 100%`}
        >
          {weightsLoading ? (
            <div className="flex justify-center py-8">
              <Spinner size={20} />
            </div>
          ) : (
            <>
              <ul className="flex flex-col gap-4">
                {WEIGHT_KEYS.map((w) => (
                  <li key={w.key}>
                    <div className="mb-1 flex items-center justify-between text-xs">
                      <span className="text-text-secondary">{w.label}</span>
                      <span className="font-mono text-text-primary">{weights[w.key]}%</span>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={100}
                      step={5}
                      value={weights[w.key]}
                      onChange={(e) => setWeights((prev) => ({ ...prev, [w.key]: Number(e.target.value) }))}
                      className="w-full accent-accent"
                      aria-label={w.label}
                    />
                  </li>
                ))}
              </ul>
              <div className="mt-4 flex items-center justify-between rounded-lg bg-bg-panel2 px-3.5 py-2.5">
                <span className="text-xs text-text-secondary">Sum</span>
                <span className={`font-mono text-sm ${sum === 100 ? 'text-success' : 'text-warning'}`}>{sum}%</span>
              </div>
              {sum !== 100 && <p className="mt-1.5 text-[11px] text-text-muted">Weights are normalized to 100% when saved.</p>}
              <button type="button" onClick={() => void saveWeights()} disabled={weightsSaving} className="tl-btn-primary mt-4">
                {weightsSaving ? <Spinner size={14} /> : <Save className="h-4 w-4" />} Save weights
              </button>
              <p className="mt-3 text-[11px] leading-relaxed text-text-muted">
                Risk methodology v{weightsVersion}: the exposure score is a weighted blend of category severities. Saving
                triggers a recompute across the workspace.
              </p>
            </>
          )}
        </Panel>

        {/* Workspaces */}
        <Panel title="Workspaces" subtitle="Tenant isolation — assessments belong to a workspace">
          <ul className="flex flex-col gap-2">
            {wsList.map((w) => (
              <li key={w.id} className={`flex items-center gap-3 rounded-lg border px-3.5 py-2.5 ${w.id === selectedId ? 'border-accent/50 bg-accent/[0.06]' : 'border-tline bg-bg-panel2'}`}>
                <span className={`h-2 w-2 rounded-full ${w.id === selectedId ? 'bg-accent' : 'bg-tline'}`} />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-text-primary">{w.name}</p>
                  {w.client_name && <p className="truncate text-[11px] text-text-muted">Client: {w.client_name}</p>}
                </div>
                {w.id === selectedId && <span className="text-[11px] font-medium text-accent">Active</span>}
              </li>
            ))}
            {wsList.length === 0 && <li className="text-xs text-text-muted">No workspaces yet.</li>}
          </ul>
          <button type="button" onClick={() => setWsCreating(true)} className="tl-btn-ghost mt-4">
            <Plus className="h-4 w-4" /> New workspace
          </button>
        </Panel>

        {/* Danger zone */}
        <Panel title="Danger zone" subtitle="Destructive or environment-affecting actions">
          <div className="flex items-start gap-3 rounded-lg border border-danger/40 bg-danger/[0.06] px-4 py-3">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-danger" />
            <div className="flex-1">
              <p className="text-sm font-medium text-text-primary">Reseed demo data</p>
              <p className="mt-0.5 text-xs leading-relaxed text-text-secondary">
                Re-runs the idempotent demo seeder. Existing demo records are refreshed; this does not delete user-created
                assessments.
              </p>
              <button type="button" onClick={() => setReseedOpen(true)} className="tl-btn-danger mt-3">
                <Trash2 className="h-4 w-4" /> Reseed demo data
              </button>
            </div>
          </div>
          <p className="mt-4 flex items-start gap-2 text-[11px] leading-relaxed text-text-muted">
            <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            Only administrators can change risk weights and trigger reseeding; the backend enforces RBAC.
          </p>
        </Panel>
      </div>

      {/* Create workspace modal */}
      <Modal
        open={wsCreating}
        onClose={() => setWsCreating(false)}
        title="New workspace"
        footer={
          <div className="flex justify-end gap-2">
            <button type="button" className="tl-btn-ghost" onClick={() => setWsCreating(false)}>
              Cancel
            </button>
            <button type="button" className="tl-btn-primary" disabled={wsSubmitting || !wsName.trim()} onClick={() => void createWorkspace()}>
              {wsSubmitting ? 'Creating…' : 'Create workspace'}
            </button>
          </div>
        }
      >
        <label className="block">
          <span className="tl-label">Name *</span>
          <input className="tl-input" value={wsName} onChange={(e) => setWsName(e.target.value)} placeholder="Acme Corp Audit" />
        </label>
        <label className="mt-3 block">
          <span className="tl-label">Client name</span>
          <input className="tl-input" value={wsClient} onChange={(e) => setWsClient(e.target.value)} placeholder="Acme Corporation" />
        </label>
        <label className="mt-3 block">
          <span className="tl-label">Description</span>
          <textarea className="tl-input min-h-[64px] resize-y" value={wsDescription} onChange={(e) => setWsDescription(e.target.value)} />
        </label>
      </Modal>

      {/* Reseed confirm modal */}
      <Modal
        open={reseedOpen}
        onClose={() => setReseedOpen(false)}
        title="Confirm demo reseed"
        footer={
          <div className="flex justify-end gap-2">
            <button type="button" className="tl-btn-ghost" onClick={() => setReseedOpen(false)}>
              Cancel
            </button>
            <button type="button" className="tl-btn-danger" disabled={reseeding} onClick={() => void reseed()}>
              {reseeding ? 'Reseeding…' : 'Reseed now'}
            </button>
          </div>
        }
      >
        <p className="text-sm leading-relaxed text-text-secondary">
          This calls <code className="font-mono text-accent">POST /demo/seed</code> and refreshes the clearly-labeled
          sample workspace. Continue?
        </p>
      </Modal>
    </div>
  );
}
