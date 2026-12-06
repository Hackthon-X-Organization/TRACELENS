import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import ReactFlow, { Background, BackgroundVariant, Controls, Handle, Position, type Edge, type Node } from 'reactflow';
import 'reactflow/dist/style.css';
import { toPng } from 'html-to-image';
import {
  Award,
  Building2,
  Cpu,
  Download,
  ExternalLink,
  Github,
  Globe,
  Info,
  Mail,
  Server,
  Table2,
  User,
  X,
} from 'lucide-react';
import AssessmentPicker from '@/components/AssessmentPicker';
import SeverityBadge from '@/components/SeverityBadge';
import SampleBadge from '@/components/SampleBadge';
import SearchInput from '@/components/SearchInput';
import Panel from '@/components/Panel';
import PageHeader from '@/components/PageHeader';
import Spinner from '@/components/Spinner';
import EmptyState from '@/components/EmptyState';
import ErrorBanner from '@/components/ErrorBanner';
import { graphApi } from '@/services/api';
import type { AssessmentOut, GraphEdge, GraphNode, GraphOut } from '@/types';

/* ------------------------------ visual config ----------------------------- */

const TYPE_STYLE: Record<string, { color: string; icon: typeof Globe; caption: string }> = {
  organization: { color: '#2563EB', icon: Building2, caption: 'Organization' },
  domain: { color: '#22D3EE', icon: Globe, caption: 'Domain' },
  subdomain: { color: '#14B8A6', icon: Server, caption: 'Subdomain' },
  email: { color: '#22C55E', icon: Mail, caption: 'Email' },
  username: { color: '#E6EDF7', icon: User, caption: 'Username' },
  repository: { color: '#A855F7', icon: Github, caption: 'Repository' },
  certificate: { color: '#F59E0B', icon: Award, caption: 'Certificate' },
  technology: { color: '#8CA3C3', icon: Cpu, caption: 'Technology' },
};

const SEVERITY_RING: Record<string, string> = {
  critical: '#EF4444',
  high: '#F97316',
  medium: '#F59E0B',
  low: '#22C55E',
  info: '#64748B',
  none: '#22D3EE',
};

const LEGEND: { label: string; color: string }[] = [
  { label: 'Organization', color: '#2563EB' },
  { label: 'Domain', color: '#22D3EE' },
  { label: 'Repository', color: '#A855F7' },
  { label: 'Email', color: '#22C55E' },
  { label: 'Subdomain', color: '#14B8A6' },
];

/* --------------------------- custom asset node ---------------------------- */

interface AssetNodeData {
  label: string;
  assetType: string;
  severity: string;
  dimmed: boolean;
  selected: boolean;
  isDemo: boolean;
}

function AssetNode({ data }: { data: AssetNodeData }) {
  const type = TYPE_STYLE[data.assetType] ?? { color: '#8CA3C3', icon: Cpu, caption: data.assetType };
  const ring = SEVERITY_RING[data.severity] ?? SEVERITY_RING.none;
  const Icon = type.icon;
  return (
    <div
      className="flex flex-col items-center transition-opacity duration-300"
      style={{ opacity: data.dimmed ? 0.14 : 1 }}
    >
      <div
        className={`relative flex h-[72px] w-[72px] items-center justify-center rounded-full border-2 bg-bg-panel2 ${
          data.selected ? 'scale-105' : ''
        }`}
        style={{
          borderColor: ring,
          boxShadow: `0 0 ${data.selected ? 22 : 14}px ${ring}66, inset 0 0 14px ${type.color}22`,
          transition: 'all 200ms ease',
        }}
      >
        <Icon className="h-7 w-7" style={{ color: type.color }} />
        <Handle type="target" position={Position.Top} className="!opacity-0" isConnectable={false} />
        <Handle type="source" position={Position.Top} className="!opacity-0" isConnectable={false} />
      </div>
      <div className="mt-2 max-w-[150px] text-center">
        <p className="truncate text-xs font-semibold text-text-primary">{data.label}</p>
        <p className="text-[10px]" style={{ color: type.color }}>
          ({type.caption}){data.isDemo ? ' · sample' : ''}
        </p>
      </div>
    </div>
  );
}

const nodeTypes = { asset: AssetNode };

/* ------------------------------- radial layout ----------------------------- */

function computeLayout(nodes: GraphNode[], edges: GraphEdge[]): Record<string, { x: number; y: number }> {
  const adjacency = new Map<string, string[]>();
  for (const n of nodes) adjacency.set(n.id, []);
  for (const e of edges) {
    adjacency.get(e.source)?.push(e.target);
    adjacency.get(e.target)?.push(e.source);
  }
  const center =
    nodes.find((n) => n.asset_type === 'organization') ??
    [...nodes].sort((a, b) => (adjacency.get(b.id)?.length ?? 0) - (adjacency.get(a.id)?.length ?? 0))[0] ??
    nodes[0];
  const positions: Record<string, { x: number; y: number }> = {};
  if (!center) return positions;

  // BFS ring assignment
  const depth = new Map<string, number>([[center.id, 0]]);
  const queue = [center.id];
  while (queue.length > 0) {
    const cur = queue.shift() as string;
    for (const nb of adjacency.get(cur) ?? []) {
      if (!depth.has(nb)) {
        depth.set(nb, (depth.get(cur) ?? 0) + 1);
        queue.push(nb);
      }
    }
  }

  const rings = new Map<number, string[]>();
  for (const n of nodes) {
    const d = depth.get(n.id) ?? 1;
    if (!rings.has(d)) rings.set(d, []);
    rings.get(d)?.push(n.id);
  }

  positions[center.id] = { x: 0, y: 0 };
  for (const [d, ids] of rings) {
    if (d === 0) continue;
    const sorted = [...ids].sort((a, b) => a.localeCompare(b)); // deterministic
    const radius = 190 * d;
    const offset = (d % 2) * (Math.PI / sorted.length);
    sorted.forEach((id, i) => {
      const angle = (2 * Math.PI * i) / sorted.length - Math.PI / 2 + offset;
      positions[id] = { x: Math.cos(angle) * radius, y: Math.sin(angle) * radius };
    });
  }
  return positions;
}

/* ---------------------------------- page ----------------------------------- */

export default function AttackSurfaceGraph() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [assessment, setAssessment] = useState<AssessmentOut | null>(null);
  const [assessmentId, setAssessmentId] = useState<string | null>(params.get('assessment'));
  const [graph, setGraph] = useState<GraphOut | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<'graph' | 'table'>('graph');
  const [query, setQuery] = useState('');
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const wrapperRef = useRef<HTMLDivElement>(null);

  const load = useCallback(async (id: string | null) => {
    setLoading(true);
    setError(null);
    setSelectedNodeId(null);
    try {
      const data = await graphApi.get(id ?? undefined);
      setGraph(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load the graph.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(assessmentId);
  }, [load, assessmentId]);

  const { nodes, edges } = useMemo(() => {
    if (!graph) return { nodes: [] as Node<AssetNodeData>[], edges: [] as Edge[] };
    const positions = computeLayout(graph.nodes, graph.edges);
    const q = query.trim().toLowerCase();
    const flowNodes: Node<AssetNodeData>[] = graph.nodes.map((n) => ({
      id: n.id,
      type: 'asset',
      position: positions[n.id] ?? { x: 0, y: 0 },
      data: {
        label: n.label,
        assetType: n.asset_type,
        severity: n.severity,
        dimmed: q.length > 0 && !n.label.toLowerCase().includes(q),
        selected: n.id === selectedNodeId,
        isDemo: n.is_demo,
      },
    }));
    const flowEdges: Edge[] = graph.edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      type: 'straight',
      label: e.label || undefined,
      animated: false,
      style: {
        stroke: e.confidence === 'confirmed' ? '#22D3EE' : '#64748B',
        strokeWidth: e.confidence === 'confirmed' ? 1.8 : 1.2,
        strokeDasharray: e.confidence === 'confirmed' ? undefined : '6 5',
        filter: e.confidence === 'confirmed' ? 'drop-shadow(0 0 3px rgba(34,211,238,.45))' : undefined,
        opacity: 0.85,
      },
      labelStyle: { fill: '#8CA3C3', fontSize: 10 },
      labelBgStyle: { fill: '#0D1B2E', fillOpacity: 0.9 },
      labelBgPadding: [6, 3],
      labelBgBorderRadius: 4,
    }));
    return { nodes: flowNodes, edges: flowEdges };
  }, [graph, query, selectedNodeId]);

  const selected = useMemo(() => graph?.nodes.find((n) => n.id === selectedNodeId) ?? null, [graph, selectedNodeId]);

  const exportPng = useCallback(async () => {
    if (!wrapperRef.current) return;
    setExporting(true);
    try {
      const dataUrl = await toPng(wrapperRef.current, { backgroundColor: '#030B18', pixelRatio: 2 });
      const a = document.createElement('a');
      a.href = dataUrl;
      a.download = `tracelens-attack-surface${assessment?.name ? `-${assessment.name.replace(/\s+/g, '-').toLowerCase()}` : ''}.png`;
      a.click();
    } catch {
      setError('Export failed — try again with the graph fully visible.');
    } finally {
      setExporting(false);
    }
  }, [assessment]);

  const hasGraph = nodes.length > 0;

  return (
    <div className="mx-auto max-w-7xl">
      <PageHeader
        title="Attack Surface Graph"
        subtitle="Visualize the relationships between your digital assets."
        right={
          <>
            <button type="button" onClick={() => void exportPng()} disabled={exporting || !hasGraph} className="tl-btn-ghost">
              <Download className="h-4 w-4" />
              {exporting ? 'Exporting…' : 'Export'}
            </button>
            <div className="flex overflow-hidden rounded-lg border border-tline">
              <button
                type="button"
                onClick={() => setView('graph')}
                className={`flex items-center gap-1.5 px-3 py-2 text-xs font-medium transition-colors ${
                  view === 'graph' ? 'bg-accent2 text-white' : 'text-text-secondary hover:text-text-primary'
                }`}
              >
                <ExternalLink className="h-3.5 w-3.5 rotate-45" /> Graph
              </button>
              <button
                type="button"
                onClick={() => setView('table')}
                className={`flex items-center gap-1.5 px-3 py-2 text-xs font-medium transition-colors ${
                  view === 'table' ? 'bg-accent2 text-white' : 'text-text-secondary hover:text-text-primary'
                }`}
              >
                <Table2 className="h-3.5 w-3.5" /> Table
              </button>
            </div>
          </>
        }
      />

      <div className="mb-4 flex flex-wrap items-end gap-4">
        <div className="w-72">
          <span className="tl-label">Assessment</span>
          <AssessmentPicker
            value={assessmentId}
            onChange={(a, id) => {
              setAssessment(a);
              setAssessmentId(id);
            }}
          />
        </div>
        <div className="w-64">
          <span className="tl-label">Search nodes</span>
          <SearchInput value={query} onChange={setQuery} placeholder="Filter by label…" />
        </div>
        {graph?.nodes.some((n) => n.is_demo) && <SampleBadge className="mt-6" />}
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void load(assessmentId)} className="mb-4" />}

      {loading ? (
        <div className="flex justify-center py-24">
          <Spinner size={26} label="Building the graph…" />
        </div>
      ) : !hasGraph ? (
        <EmptyState
          icon={Info}
          title="No graph data yet"
          description="Run an assessment to populate assets and relationships, then the attack surface will render here."
          className="!py-20"
        />
      ) : view === 'graph' ? (
        <div className="relative grid grid-cols-1 gap-4 xl:grid-cols-[1fr_300px]">
          <div className="tl-card relative overflow-hidden" ref={wrapperRef} style={{ height: 560 }}>
            <ReactFlow
              nodes={nodes}
              edges={edges}
              nodeTypes={nodeTypes}
              fitView
              fitViewOptions={{ padding: 0.35 }}
              minZoom={0.2}
              proOptions={{ hideAttribution: true }}
              onNodeClick={(_, node) => setSelectedNodeId(node.id)}
              onPaneClick={() => setSelectedNodeId(null)}
              nodesDraggable={false}
              nodesConnectable={false}
              className="bg-bg-base"
            >
              <Background variant={BackgroundVariant.Dots} gap={16} size={1.4} color="#1E3A5C" />
              <Controls showInteractive={false} className="!border !border-tline !bg-bg-panel !rounded-lg [&>button]:!border-tline [&>button]:!bg-bg-panel [&>button]:!fill-text-secondary" />
            </ReactFlow>

            {/* Legend card */}
            <div className="absolute bottom-4 right-4 z-10 rounded-xl border border-tline bg-bg-panel/95 px-4 py-3 shadow-panel">
              <p className="mb-2 text-[10px] font-semibold uppercase tracking-widest text-text-muted">Legend</p>
              <ul className="flex flex-col gap-1.5">
                {LEGEND.map((l) => (
                  <li key={l.label} className="flex items-center gap-2 text-xs text-text-secondary">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: l.color }} />
                    {l.label}
                  </li>
                ))}
              </ul>
              <p className="mt-2 border-t border-tline/60 pt-2 text-[10px] text-text-muted">Solid = confirmed · Dashed = inferred</p>
            </div>
          </div>

          {/* Node details panel */}
          <aside className="tl-card h-fit px-5 py-4 xl:sticky xl:top-20">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-text-primary">Node Details</h3>
              {selected && (
                <button type="button" onClick={() => setSelectedNodeId(null)} aria-label="Clear selection" className="text-text-muted hover:text-text-primary">
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>

            {selected ? (
              <>
                <div className="mt-4 flex items-center gap-3">
                  <span
                    className="flex h-10 w-10 items-center justify-center rounded-full border-2"
                    style={{
                      borderColor: SEVERITY_RING[selected.severity] ?? '#22D3EE',
                      color: TYPE_STYLE[selected.asset_type]?.color ?? '#8CA3C3',
                    }}
                  >
                    {(() => {
                      const Icon = TYPE_STYLE[selected.asset_type]?.icon ?? Cpu;
                      return <Icon className="h-5 w-5" />;
                    })()}
                  </span>
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-text-primary">{selected.label}</p>
                    <p className="text-xs capitalize text-text-secondary">{TYPE_STYLE[selected.asset_type]?.caption ?? selected.asset_type}</p>
                  </div>
                </div>

                <div className="mt-3">
                  <SeverityBadge severity={selected.severity === 'none' ? 'info' : selected.severity} />
                  {selected.is_demo && <SampleBadge className="ml-2" />}
                </div>

                {Object.keys(selected.meta ?? {}).length > 0 && (
                  <ul className="mt-4 flex flex-col">
                    {Object.entries(selected.meta)
                      .slice(0, 6)
                      .map(([k, v]) => (
                        <li key={k} className="flex items-center justify-between gap-3 border-b border-tline/40 py-1.5 last:border-0">
                          <span className="text-xs capitalize text-text-muted">{k.replace(/_/g, ' ')}</span>
                          <span className="max-w-[150px] truncate font-mono text-xs text-text-primary">{String(v)}</span>
                        </li>
                      ))}
                  </ul>
                )}

                <div className="mt-4 flex items-baseline gap-1">
                  <span className="font-mono text-2xl font-semibold text-accent">{selected.risk_score}</span>
                  <span className="font-mono text-xs text-text-muted">/ 100 risk</span>
                </div>

                <button
                  type="button"
                  onClick={() => navigate(`/findings?assessment=${assessmentId ?? ''}&search=${encodeURIComponent(selected.label)}`)}
                  className="tl-btn-ghost mt-4 w-full justify-between"
                >
                  View Details <ExternalLink className="h-3.5 w-3.5" />
                </button>
              </>
            ) : (
              <p className="mt-8 text-center text-xs leading-relaxed text-text-muted">
                Select a node to inspect its type, key facts and risk score. Solid cyan edges are confirmed
                relationships; dashed slate edges are inferred.
              </p>
            )}
          </aside>
        </div>
      ) : (
        <Panel title={`Assets (${graph?.nodes.length ?? 0})`} bodyClassName="!p-0">
          <div className="scrollbar-thin overflow-x-auto">
            <table className="w-full min-w-[560px] text-sm">
              <thead>
                <tr className="border-b border-tline/70">
                  <th className="tl-table-header px-5 py-3">Asset</th>
                  <th className="tl-table-header px-4 py-3">Type</th>
                  <th className="tl-table-header px-4 py-3">Severity</th>
                  <th className="tl-table-header px-5 py-3 text-right">Risk</th>
                </tr>
              </thead>
              <tbody>
                {graph?.nodes.map((n) => {
                  const t = TYPE_STYLE[n.asset_type];
                  return (
                    <tr key={n.id} className="tl-table-row-hover cursor-pointer border-b border-tline/40 last:border-0" onClick={() => setView('graph')}>
                      <td className="px-5 py-3 text-text-primary">
                        <span className="flex items-center gap-2">
                          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: t?.color ?? '#8CA3C3' }} />
                          {n.label}
                          {n.is_demo && <SampleBadge />}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-text-secondary">{t?.caption ?? n.asset_type}</td>
                      <td className="px-4 py-3">
                        <SeverityBadge severity={n.severity === 'none' ? 'info' : n.severity} />
                      </td>
                      <td className="px-5 py-3 text-right font-mono text-text-secondary">{n.risk_score}/100</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </div>
  );
}
