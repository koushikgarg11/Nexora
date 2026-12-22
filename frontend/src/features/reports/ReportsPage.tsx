import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Eye, FileSpreadsheet, FileText, Plus } from 'lucide-react';
import { USE_DEV_FIXTURES } from '@/api/client';
import { nexoraApi } from '@/api/nexoraApi';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  InfoBanner,
  Modal,
  PageHeader,
  StatusBadge,
} from '@/components/ui/Primitives';
import { useAppContext } from '@/context/AppContext';
import type { Report } from '@/types/api';
import { formatDateShort } from '@/lib/utils';

export function ReportsPage() {
  const { activeWorkspace } = useAppContext();
  const wsId = activeWorkspace?.id;
  const queryClient = useQueryClient();

  const [title, setTitle] = useState('');
  const [selectedReport, setSelectedReport] = useState<Report | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const reportsQuery = useQuery({
    queryKey: ['reports', wsId],
    queryFn: () => nexoraApi.listReports(wsId!),
    enabled: !!wsId,
  });

  const createMutation = useMutation({
    mutationFn: () => nexoraApi.generateReport(wsId!, title.trim(), null),
    onSuccess: () => {
      setTitle('');
      void queryClient.invalidateQueries({ queryKey: ['reports', wsId] });
    },
  });

  const handleDownload = (report: Report, format: 'pdf' | 'xlsx') => {
    if (USE_DEV_FIXTURES) {
      setNotice(`Binary ${format.toUpperCase()} download (${report.id}) activates with the Phase 9 ReportLab / openpyxl backend.`);
      return;
    }
    const base = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/+$/, '');
    window.open(`${base}/reports/${report.id}/download?format=${format}`, '_blank', 'noopener,noreferrer');
  };

  return (
    <div>
      <PageHeader
        title="Executive Reports"
        subtitle="Management-ready PDF (ReportLab) and Excel (openpyxl) exports grounded in exact dataset & agent run IDs."
      />

      <Card className="mb-6">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!title.trim()) return;
            createMutation.mutate();
          }}
          className="flex flex-col gap-3 sm:flex-row"
        >
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Report title (e.g., Q1 2027 Executive Outlook)"
            className="flex-1 rounded-lg border border-borderSubtle bg-elevated px-3.5 py-2 text-sm text-textPrimary placeholder:text-textMuted focus:border-accentBlue focus:outline-none"
          />
          <Button type="submit" loading={createMutation.isPending} disabled={!title.trim()}>
            <Plus className="h-4 w-4" />
            Generate Report
          </Button>
        </form>
        {notice && <InfoBanner className="mt-3">{notice}</InfoBanner>}
      </Card>

      {(reportsQuery.data ?? []).length === 0 ? (
        <EmptyState
          icon={FileText}
          title="No reports generated yet"
          description="Generate an executive summary from any dataset profile or multi-agent run above."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {(reportsQuery.data ?? []).map((rpt) => (
            <Card key={rpt.id} className="flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <StatusBadge status={rpt.status} />
                  <span className="font-mono text-[11px] text-textMuted">{formatDateShort(rpt.created_at)}</span>
                </div>
                <h2 className="mt-3 text-base font-semibold text-textPrimary">{rpt.title}</h2>
                <p className="mt-1.5 text-xs leading-relaxed text-textSecondary">{rpt.executive_summary}</p>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {rpt.dataset_version_id && <Badge tone="blue" className="font-mono">{rpt.dataset_version_id}</Badge>}
                  {rpt.agent_run_id && <Badge tone="violet" className="font-mono">{rpt.agent_run_id}</Badge>}
                </div>
              </div>

              <div className="mt-5 flex flex-wrap gap-2 border-t border-borderSubtle pt-4">
                <Button variant="secondary" size="sm" onClick={() => setSelectedReport(rpt)}>
                  <Eye className="h-3.5 w-3.5" />
                  Preview
                </Button>
                <Button variant="secondary" size="sm" onClick={() => handleDownload(rpt, 'pdf')}>
                  <Download className="h-3.5 w-3.5" />
                  PDF
                </Button>
                <Button variant="secondary" size="sm" onClick={() => handleDownload(rpt, 'xlsx')}>
                  <FileSpreadsheet className="h-3.5 w-3.5" />
                  Excel
                </Button>
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal
        open={!!selectedReport}
        title={selectedReport?.title ?? ''}
        description={selectedReport ? `Report ID: ${selectedReport.id}` : undefined}
        onClose={() => setSelectedReport(null)}
      >
        {selectedReport && (
          <div className="max-h-[60vh] space-y-4 overflow-y-auto pr-1 text-xs">
            <div className="rounded-lg border border-blue-500/25 bg-blue-500/5 p-3 text-textPrimary">
              {selectedReport.executive_summary}
            </div>
            {selectedReport.sections.map((sec) => (
              <div key={sec.heading}>
                <h4 className="font-semibold text-textPrimary">{sec.heading}</h4>
                <p className="mt-1 text-textSecondary">{sec.content}</p>
              </div>
            ))}
            <div>
              <h4 className="font-semibold text-textPrimary">Assumptions</h4>
              <ul className="mt-1 list-disc pl-4 text-textSecondary">
                {selectedReport.assumptions.map((a, i) => <li key={i}>{a}</li>)}
              </ul>
            </div>
            <div>
              <h4 className="font-semibold text-textPrimary">Limitations</h4>
              <ul className="mt-1 list-disc pl-4 text-textSecondary">
                {selectedReport.limitations.map((l, i) => <li key={i}>{l}</li>)}
              </ul>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
