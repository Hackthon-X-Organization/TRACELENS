import { useCallback, useEffect, useState } from 'react';
import { Download, FileText } from 'lucide-react';
import PageHeader from '@/components/PageHeader';
import Panel from '@/components/Panel';
import Spinner from '@/components/Spinner';
import EmptyState from '@/components/EmptyState';
import ErrorBanner from '@/components/ErrorBanner';
import SampleBadge from '@/components/SampleBadge';
import { useToast } from '@/context/ToastContext';
import { useWorkspace } from '@/hooks/useWorkspace';
import { assessmentsApi, downloadBlob, errMessage, reportsApi } from '@/services/api';
import type { AssessmentOut, ReportFormat, ReportOut } from '@/types';

const FORMATS: { value: ReportFormat; label: string; hint: string }[] = [
  { value: 'pdf', label: 'PDF', hint: 'Branded executive report' },
  { value: 'html', label: 'HTML', hint: 'Shareable web page' },
  { value: 'json', label: 'JSON', hint: 'Machine-readable export' },
];

export default function Reports() {
  const toast = useToast();
  const { selectedId } = useWorkspace();

  const [assessments, setAssessments] = useState<AssessmentOut[]>([]);
  const [assessmentId, setAssessmentId] = useState('');
  const [format, setFormat] = useState<ReportFormat>('pdf');
  const [title, setTitle] = useState('');
  const [reports, setReports] = useState<ReportOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);
  const [downloading, setDownloading] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [r, a] = await Promise.all([
        reportsApi.list({ workspace_id: selectedId ?? undefined }),
        assessmentsApi.list({ page_size: 50 }).catch(() => [] as AssessmentOut[]),
      ]);
      setReports(r);
      setAssessments(a);
      setAssessmentId((prev) => prev || a[0]?.id || '');
    } catch (err) {
      setError(errMessage(err, 'Reports could not be loaded.'));
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  useEffect(() => {
    void load();
  }, [load]);

  const generate = async () => {
    if (!assessmentId) {
      toast.error('No assessment selected', 'Choose an assessment to report on.');
      return;
    }
    setGenerating(true);
    try {
      const created = await reportsApi.generate({
        assessment_id: assessmentId,
        format,
        title: title.trim() || undefined,
      });
      setReports((prev) => [created, ...prev]);
      toast.success('Report generated', `${created.format.toUpperCase()} report is ready to download.`);
    } catch (err) {
      toast.error('Generation failed', errMessage(err));
    } finally {
      setGenerating(false);
    }
  };

  const download = async (report: ReportOut) => {
    setDownloading(report.id);
    try {
      const blob = await reportsApi.download(report.id);
      const fallback = `tracelens-report-${report.id.slice(0, 8)}.${report.format}`;
      downloadBlob(blob, fallback);
    } catch (err) {
      toast.error('Download failed', errMessage(err));
    } finally {
      setDownloading(null);
    }
  };

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader title="Reports" subtitle="Generate and download professional assessment reports." />

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Generate card */}
        <div className="tl-card px-5 py-5">
          <h3 className="text-sm font-semibold text-text-primary">Generate a report</h3>
          <p className="mt-1 text-xs text-text-secondary">Reports are generated synchronously and stored for download.</p>

          <label className="mt-4 block">
            <span className="tl-label">Assessment</span>
            <select className="tl-select" value={assessmentId} onChange={(e) => setAssessmentId(e.target.value)}>
              {assessments.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
              {assessments.length === 0 && <option value="">No assessments available</option>}
            </select>
          </label>

          <div className="mt-4">
            <span className="tl-label">Format</span>
            <div className="grid grid-cols-3 gap-2">
              {FORMATS.map((f) => (
                <button
                  key={f.value}
                  type="button"
                  onClick={() => setFormat(f.value)}
                  title={f.hint}
                  className={`rounded-lg border px-2 py-2.5 text-center transition-all duration-200 ${
                    format === f.value ? 'border-accent/60 bg-accent/10 text-accent' : 'border-tline bg-bg-panel2 text-text-secondary hover:border-tline-hover'
                  }`}
                >
                  <span className="block text-xs font-semibold uppercase">{f.label}</span>
                </button>
              ))}
            </div>
          </div>

          <label className="mt-4 block">
            <span className="tl-label">Title (optional)</span>
            <input
              className="tl-input"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Q2 External Exposure Review"
            />
          </label>

          <button type="button" onClick={() => void generate()} disabled={generating || !assessmentId} className="tl-btn-primary mt-4 w-full">
            {generating ? <Spinner size={14} /> : <FileText className="h-4 w-4" />}
            {generating ? 'Generating…' : 'Generate report'}
          </button>
        </div>

        {/* Table */}
        <div className="lg:col-span-2">
          <Panel title={`Generated reports (${reports.length})`} bodyClassName="!p-0">
            {error && <ErrorBanner message={error} onRetry={load} className="m-4" />}
            {loading ? (
              <div className="flex justify-center py-16">
                <Spinner size={24} label="Loading reports…" />
              </div>
            ) : reports.length === 0 ? (
              <div className="p-5">
                <EmptyState
                  icon={FileText}
                  title="No reports yet"
                  description="Generate your first report — pick an assessment and format, then press Generate."
                />
              </div>
            ) : (
              <div className="scrollbar-thin overflow-x-auto">
                <table className="w-full min-w-[640px] text-sm">
                  <thead>
                    <tr className="border-b border-tline/70">
                      <th className="tl-table-header px-5 py-3">Title</th>
                      <th className="tl-table-header px-4 py-3">Format</th>
                      <th className="tl-table-header px-4 py-3">Assessment</th>
                      <th className="tl-table-header px-4 py-3">Generated</th>
                      <th className="tl-table-header px-5 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {reports.map((r) => (
                      <tr key={r.id} className="tl-table-row-hover border-b border-tline/40 last:border-0">
                        <td className="max-w-[220px] truncate px-5 py-3 font-medium text-text-primary">{r.title}</td>
                        <td className="px-4 py-3">
                          <span className="rounded-full border border-accent/50 bg-accent/10 px-2.5 py-0.5 text-[11px] font-semibold uppercase text-accent">
                            {r.format}
                          </span>
                        </td>
                        <td className="max-w-[180px] truncate px-4 py-3 text-text-secondary">{r.assessment_name ?? r.assessment_id}</td>
                        <td className="px-4 py-3 font-mono text-xs text-text-secondary">
                          {new Date(r.created_at).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                        </td>
                        <td className="px-5 py-3 text-right">
                          <button
                            type="button"
                            onClick={() => void download(r)}
                            disabled={downloading === r.id}
                            className="tl-btn-ghost !px-2.5 !py-1 text-[11px]"
                          >
                            {downloading === r.id ? <Spinner size={12} /> : <Download className="h-3 w-3" />} Download
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
          <p className="mt-3 text-[11px] text-text-muted">
            Downloads use branded filenames (<span className="font-mono">tracelens-*.pdf/html/json</span>). Reports never
            contain unmasked secrets.
            {reports.some((r) => r.assessment_name?.toLowerCase().includes('demo')) && <SampleBadge className="ml-2 align-middle" />}
          </p>
        </div>
      </div>
    </div>
  );
}
