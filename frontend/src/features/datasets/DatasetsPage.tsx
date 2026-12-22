import React, { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Database, ExternalLink, FileSpreadsheet, Trash2, UploadCloud } from 'lucide-react';
import { nexoraApi } from '@/api/nexoraApi';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Modal,
  PageHeader,
  StatusBadge,
} from '@/components/ui/Primitives';
import { useAppContext } from '@/context/AppContext';
import type { Dataset } from '@/types/api';
import { formatBytes, formatDateShort } from '@/lib/utils';

const MAX_MB = 25;

export function DatasetsPage() {
  const { activeWorkspace } = useAppContext();
  const wsId = activeWorkspace?.id;
  const queryClient = useQueryClient();
  const fileRef = useRef<HTMLInputElement | null>(null);

  const [dragActive, setDragActive] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Dataset | null>(null);

  const datasetsQuery = useQuery({
    queryKey: ['datasets', wsId],
    queryFn: () => nexoraApi.listDatasets(wsId!),
    enabled: !!wsId,
  });

  const uploadMutation = useMutation({
    mutationFn: (file: File) => nexoraApi.uploadDataset(wsId!, file),
    onSuccess: () => {
      setUploadError(null);
      void queryClient.invalidateQueries({ queryKey: ['datasets', wsId] });
    },
    onError: (err) => {
      setUploadError(err instanceof Error ? err.message : 'Upload failed');
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => nexoraApi.deleteDataset(id),
    onSuccess: () => {
      setDeleteTarget(null);
      void queryClient.invalidateQueries({ queryKey: ['datasets', wsId] });
    },
  });

  const validateAndUpload = (file: File | undefined) => {
    if (!file || !wsId) return;
    const ext = file.name.toLowerCase().split('.').pop();
    if (!ext || !['csv', 'xlsx'].includes(ext)) {
      setUploadError('Only .csv and .xlsx files are supported in MVP.');
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      setUploadError(`File exceeds the ${MAX_MB} MB upload limit.`);
      return;
    }
    uploadMutation.mutate(file);
  };

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragActive(false);
    validateAndUpload(e.dataTransfer.files[0]);
  };

  return (
    <div>
      <PageHeader
        title="Datasets"
        subtitle="Upload CSV or Excel files (max 25 MB, 250,000 rows, 200 columns) for automated profiling & Parquet indexing."
      />

      {/* Dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={onDrop}
        className={`card-surface mb-6 flex flex-col items-center justify-center border-2 border-dashed px-6 py-10 text-center transition ${
          dragActive ? 'border-accentBlue bg-blue-500/10' : 'border-borderStrong'
        }`}
      >
        <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-elevated text-accentBlue">
          <UploadCloud className="h-6 w-6" />
        </div>
        <h2 className="mt-3 text-sm font-semibold text-textPrimary">Drag &amp; drop a CSV or XLSX dataset</h2>
        <p className="mt-1 text-xs text-textSecondary">
          Files are strictly validated, converted to typed Parquet sidecars, and never sent raw to LLM providers.
        </p>
        <input
          ref={fileRef}
          type="file"
          accept=".csv,.xlsx"
          className="hidden"
          onChange={(e) => validateAndUpload(e.target.files?.[0])}
        />
        <Button
          variant="secondary"
          size="sm"
          className="mt-4"
          loading={uploadMutation.isPending}
          onClick={() => fileRef.current?.click()}
        >
          Choose file
        </Button>
        {uploadError && <div className="mt-4 w-full max-w-lg text-left"><ErrorBanner message={uploadError} /></div>}
      </div>

      {datasetsQuery.isError && (
        <ErrorBanner
          message={datasetsQuery.error instanceof Error ? datasetsQuery.error.message : 'Failed to load datasets'}
          onRetry={() => void datasetsQuery.refetch()}
        />
      )}

      {(datasetsQuery.data ?? []).length === 0 && !datasetsQuery.isLoading ? (
        <EmptyState
          icon={Database}
          title="No datasets uploaded"
          description="Drop a sales, inventory, or customer CSV/XLSX above to start profiling."
        />
      ) : (
        <Card className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-borderSubtle bg-elevated/40 text-[11px] uppercase tracking-wider text-textMuted">
                <tr>
                  <th className="px-5 py-3">Dataset</th>
                  <th className="px-4 py-3">Format</th>
                  <th className="px-4 py-3">Rows × Cols</th>
                  <th className="px-4 py-3">Size</th>
                  <th className="px-4 py-3">Quality</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Uploaded</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-borderSubtle/60">
                {(datasetsQuery.data ?? []).map((ds) => (
                  <tr key={ds.id} className="hover:bg-elevated/40">
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-2.5">
                        <FileSpreadsheet className="h-4 w-4 shrink-0 text-accentBlue" />
                        <div>
                          <div className="font-medium text-textPrimary">{ds.name}</div>
                          <div className="font-mono text-[11px] text-textMuted">
                            {ds.original_filename} · v{ds.version_number}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3.5 uppercase">
                      <Badge tone="neutral">{ds.file_format}</Badge>
                    </td>
                    <td className="px-4 py-3.5 text-xs tabular-nums text-textSecondary">
                      {ds.row_count.toLocaleString()} × {ds.column_count}
                    </td>
                    <td className="px-4 py-3.5 text-xs text-textSecondary">{formatBytes(ds.file_size_bytes)}</td>
                    <td className="px-4 py-3.5">
                      {ds.quality_score != null ? (
                        <Badge tone={ds.quality_score >= 80 ? 'success' : ds.quality_score >= 60 ? 'warning' : 'danger'}>
                          {ds.quality_score.toFixed(1)} / 100
                        </Badge>
                      ) : (
                        <span className="text-xs text-textMuted">Pending</span>
                      )}
                    </td>
                    <td className="px-4 py-3.5"><StatusBadge status={ds.status} /></td>
                    <td className="px-4 py-3.5 text-xs text-textMuted">{formatDateShort(ds.created_at)}</td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center justify-end gap-2">
                        <Link to={`/datasets/${ds.id}/explorer`}>
                          <Button variant="secondary" size="sm">
                            <ExternalLink className="h-3.5 w-3.5" />
                            Explore
                          </Button>
                        </Link>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setDeleteTarget(ds)}
                          aria-label={`Delete ${ds.name}`}
                        >
                          <Trash2 className="h-3.5 w-3.5 text-red-400" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Modal
        open={!!deleteTarget}
        title="Delete dataset?"
        description="This removes the dataset metadata, Parquet sidecars, and raw stored files from the workspace."
        onClose={() => setDeleteTarget(null)}
      >
        <p className="text-sm text-textSecondary">
          Dataset: <strong className="text-textPrimary">{deleteTarget?.name}</strong>
        </p>
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setDeleteTarget(null)}>Cancel</Button>
          <Button
            variant="danger"
            loading={deleteMutation.isPending}
            onClick={() => deleteTarget && deleteMutation.mutate(deleteTarget.id)}
          >
            Confirm Delete
          </Button>
        </div>
      </Modal>
    </div>
  );
}
