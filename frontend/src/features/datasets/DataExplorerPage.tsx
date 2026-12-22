import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, ArrowLeft, Calendar, CheckCircle2, Sparkles } from 'lucide-react';
import { nexoraApi } from '@/api/nexoraApi';
import { Badge, Button, Card, ErrorBanner, PageHeader, SkeletonCard } from '@/components/ui/Primitives';

export function DataExplorerPage() {
  const { datasetId = '' } = useParams();
  const [tab, setTab] = useState<'profile' | 'correlations' | 'preview'>('profile');

  const profileQuery = useQuery({
    queryKey: ['datasetProfile', datasetId],
    queryFn: () => nexoraApi.getDatasetProfile(datasetId),
    enabled: !!datasetId,
  });

  const previewQuery = useQuery({
    queryKey: ['datasetPreview', datasetId],
    queryFn: () => nexoraApi.getDatasetPreview(datasetId, 20, 0),
    enabled: !!datasetId && tab === 'preview',
  });

  const profile = profileQuery.data;

  const corrColor = (val: number) => {
    const abs = Math.abs(val);
    if (val >= 0) return `rgba(59, 130, 246, ${0.15 + abs * 0.7})`;
    return `rgba(139, 92, 246, ${0.15 + abs * 0.7})`;
  };

  return (
    <div>
      <PageHeader
        title="Data Explorer"
        subtitle={`Automated quality profiling & statistical diagnostics · ${datasetId}`}
        actions={
          <>
            <Link to="/datasets">
              <Button variant="secondary" size="sm">
                <ArrowLeft className="h-3.5 w-3.5" />
                Back to Datasets
              </Button>
            </Link>
            <Link to="/ai-workspace">
              <Button size="sm">
                <Sparkles className="h-3.5 w-3.5" />
                Analyze with Agents
              </Button>
            </Link>
          </>
        }
      />

      {profileQuery.isError && (
        <ErrorBanner
          message={profileQuery.error instanceof Error ? profileQuery.error.message : 'Unable to load profile'}
          onRetry={() => void profileQuery.refetch()}
        />
      )}

      {profileQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => <SkeletonCard key={i} />)}
        </div>
      ) : profile ? (
        <>
          {/* Summary Stats */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <p className="text-xs uppercase tracking-wider text-textMuted">Data Quality Score</p>
              <div className="mt-2 flex items-baseline gap-2">
                <span className="text-3xl font-bold text-textPrimary tabular-nums">{profile.quality_score.toFixed(1)}</span>
                <span className="text-xs text-textMuted">/ 100</span>
              </div>
              <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-elevated">
                <div
                  className="h-full rounded-full accent-gradient"
                  style={{ width: `${Math.min(100, Math.max(0, profile.quality_score))}%` }}
                />
              </div>
            </Card>
            <Card>
              <p className="text-xs uppercase tracking-wider text-textMuted">Shape</p>
              <p className="mt-2 text-2xl font-bold text-textPrimary tabular-nums">
                {profile.row_count.toLocaleString()} × {profile.column_count}
              </p>
              <p className="mt-1 text-xs text-textSecondary">Profiled in {profile.profile_duration_ms} ms</p>
            </Card>
            <Card>
              <p className="text-xs uppercase tracking-wider text-textMuted">Missing Cells</p>
              <p className="mt-2 text-2xl font-bold text-textPrimary tabular-nums">
                {(profile.missing_cell_ratio * 100).toFixed(2)}%
              </p>
              <p className="mt-1 text-xs text-textSecondary">Duplicates: {profile.duplicate_row_count.toLocaleString()} rows</p>
            </Card>
            <Card>
              <p className="text-xs uppercase tracking-wider text-textMuted">Detected Time Series</p>
              {profile.date_columns.length > 0 ? (
                <>
                  <div className="mt-2 flex items-center gap-1.5 text-sm font-semibold text-textPrimary">
                    <Calendar className="h-4 w-4 text-accentBlue" />
                    <span className="font-mono">{profile.date_columns[0].column}</span>
                  </div>
                  <p className="mt-1 text-xs text-textSecondary">
                    {profile.date_columns[0].min} → {profile.date_columns[0].max} ({profile.date_columns[0].frequency})
                  </p>
                </>
              ) : (
                <p className="mt-2 text-xs text-textMuted">No date column detected</p>
              )}
            </Card>
          </div>

          {/* Warnings */}
          {profile.warnings.length > 0 && (
            <div className="mt-6 space-y-2">
              {profile.warnings.map((w, idx) => (
                <div
                  key={idx}
                  className={`flex items-start gap-2.5 rounded-xl border px-4 py-2.5 text-xs ${
                    w.severity === 'critical'
                      ? 'border-red-500/35 bg-red-500/10 text-red-200'
                      : w.severity === 'warning'
                      ? 'border-amber-500/35 bg-amber-500/10 text-amber-200'
                      : 'border-sky-500/30 bg-sky-500/10 text-sky-200'
                  }`}
                >
                  {w.severity === 'info' ? (
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  ) : (
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  )}
                  <span>
                    {w.column && <strong className="mr-1.5 font-mono">[{w.column}]</strong>}
                    {w.message}
                  </span>
                </div>
              ))}
            </div>
          )}

          {/* Tabs */}
          <div className="mt-6 flex gap-2 border-b border-borderSubtle">
            {[
              { id: 'profile', label: 'Column Profiles' },
              { id: 'correlations', label: 'Correlation Matrix' },
              { id: 'preview', label: 'Data Preview' },
            ].map((item) => (
              <button
                key={item.id}
                onClick={() => setTab(item.id as 'profile' | 'correlations' | 'preview')}
                className={`border-b-2 px-4 py-2.5 text-sm font-medium transition ${
                  tab === item.id
                    ? 'border-accentBlue text-textPrimary'
                    : 'border-transparent text-textSecondary hover:text-textPrimary'
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>

          {tab === 'profile' && (
            <div className="mt-5 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {profile.columns.map((col) => (
                <Card key={col.name}>
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-mono text-sm font-semibold text-textPrimary">{col.name}</span>
                    <Badge tone={col.inferred_type === 'numeric' ? 'blue' : col.inferred_type === 'datetime' ? 'violet' : 'neutral'}>
                      {col.inferred_type}
                    </Badge>
                  </div>
                  <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
                    <div className="rounded-lg bg-elevated/70 p-2">
                      <div className="text-[10px] text-textMuted">Missing</div>
                      <div className="font-semibold tabular-nums text-textPrimary">{col.missing_pct.toFixed(2)}%</div>
                    </div>
                    <div className="rounded-lg bg-elevated/70 p-2">
                      <div className="text-[10px] text-textMuted">Unique</div>
                      <div className="font-semibold tabular-nums text-textPrimary">{col.unique_count.toLocaleString()}</div>
                    </div>
                    <div className="rounded-lg bg-elevated/70 p-2">
                      <div className="text-[10px] text-textMuted">Outliers</div>
                      <div className="font-semibold tabular-nums text-textPrimary">{col.outlier_count}</div>
                    </div>
                  </div>
                  {col.inferred_type === 'numeric' && (
                    <div className="mt-3 space-y-1 text-[11px] text-textSecondary tabular-nums">
                      <div className="flex justify-between"><span>Mean / Median</span><span>{col.mean?.toFixed(2)} / {col.median?.toFixed(2)}</span></div>
                      <div className="flex justify-between"><span>Min / Max</span><span>{col.min} / {col.max}</span></div>
                      <div className="flex justify-between"><span>IQR (P25–P75)</span><span>{col.p25} – {col.p75}</span></div>
                    </div>
                  )}
                  {col.top_values && col.top_values.length > 0 && (
                    <div className="mt-3 space-y-1.5">
                      {col.top_values.slice(0, 3).map((tv) => (
                        <div key={tv.value} className="text-[11px]">
                          <div className="flex justify-between text-textSecondary">
                            <span className="truncate">{tv.value}</span>
                            <span className="tabular-nums">{tv.pct.toFixed(1)}%</span>
                          </div>
                          <div className="mt-0.5 h-1.5 rounded-full bg-elevated">
                            <div className="h-full rounded-full bg-accentBlue" style={{ width: `${Math.min(100, tv.pct)}%` }} />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </Card>
              ))}
            </div>
          )}

          {tab === 'correlations' && (
            <Card className="mt-5 overflow-x-auto">
              <h3 className="mb-4 text-sm font-semibold text-textPrimary">Pearson Correlation Matrix (Numeric Columns)</h3>
              <table className="w-full min-w-[420px] border-separate border-spacing-1 text-center text-xs">
                <thead>
                  <tr>
                    <th className="p-2" />
                    {profile.correlations.columns.map((c) => (
                      <th key={c} className="p-2 font-mono text-textSecondary">{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {profile.correlations.matrix.map((row, ri) => (
                    <tr key={ri}>
                      <td className="p-2 text-left font-mono text-textSecondary">{profile.correlations.columns[ri]}</td>
                      {row.map((val, ci) => (
                        <td
                          key={ci}
                          className="rounded-lg p-3 font-mono font-semibold text-white tabular-nums"
                          style={{ backgroundColor: corrColor(val) }}
                        >
                          {val.toFixed(2)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}

          {tab === 'preview' && (
            <Card className="mt-5 p-0">
              {previewQuery.isLoading ? (
                <div className="p-8 text-center text-xs text-textMuted">Loading rows…</div>
              ) : previewQuery.data ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-borderSubtle bg-elevated/50 font-mono text-[11px] text-textMuted">
                      <tr>
                        {previewQuery.data.columns.map((c) => (
                          <th key={c} className="whitespace-nowrap px-4 py-2.5">{c}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-borderSubtle/50">
                      {previewQuery.data.rows.map((row, idx) => (
                        <tr key={idx} className="hover:bg-elevated/30">
                          {previewQuery.data!.columns.map((c) => (
                            <td key={c} className="whitespace-nowrap px-4 py-2 font-mono text-textSecondary tabular-nums">
                              {row[c] === null ? <span className="italic text-textMuted">null</span> : String(row[c])}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : null}
            </Card>
          )}
        </>
      ) : null}
    </div>
  );
}
