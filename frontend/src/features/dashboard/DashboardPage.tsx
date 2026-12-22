import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  ArrowDownRight,
  ArrowUpRight,
  CheckSquare,
  Database,
  Sparkles,
  Upload,
} from 'lucide-react';
import { USE_DEV_FIXTURES } from '@/api/client';
import { nexoraApi } from '@/api/nexoraApi';
import { DynamicChartRenderer, Sparkline } from '@/components/charts/DynamicChartRenderer';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  PageHeader,
  RiskBadge,
  SkeletonCard,
  StatusBadge,
} from '@/components/ui/Primitives';
import { useAppContext } from '@/context/AppContext';
import { DEV_REVENUE_SERIES } from '@/fixtures/devFixtures';
import { cn, formatRelativeTime } from '@/lib/utils';

export function DashboardPage() {
  const { activeWorkspace } = useAppContext();
  const wsId = activeWorkspace?.id;

  const kpisQuery = useQuery({
    queryKey: ['kpis', wsId],
    queryFn: () => nexoraApi.getKpis(wsId!),
    enabled: !!wsId,
  });

  const runsQuery = useQuery({
    queryKey: ['agentRuns', wsId],
    queryFn: () => nexoraApi.listAgentRuns(wsId!),
    enabled: !!wsId,
  });

  const proposalsQuery = useQuery({
    queryKey: ['proposals', wsId],
    queryFn: () => nexoraApi.listProposals(wsId!),
    enabled: !!wsId,
  });

  const datasetsQuery = useQuery({
    queryKey: ['datasets', wsId],
    queryFn: () => nexoraApi.listDatasets(wsId!),
    enabled: !!wsId,
  });

  const pendingProposals = (proposalsQuery.data ?? []).filter((p) => p.status === 'pending_approval');

  return (
    <div>
      <PageHeader
        title="Executive Dashboard"
        subtitle={
          activeWorkspace
            ? `${activeWorkspace.name} · Evidence-backed KPIs, agent activity & approvals`
            : 'Select or create a workspace to begin'
        }
        actions={
          <>
            <Link to="/datasets">
              <Button variant="secondary">
                <Upload className="h-4 w-4" />
                Upload Dataset
              </Button>
            </Link>
            <Link to="/ai-workspace">
              <Button>
                <Sparkles className="h-4 w-4" />
                Ask Nexora AI
              </Button>
            </Link>
          </>
        }
      />

      {kpisQuery.isError && (
        <div className="mb-6">
          <ErrorBanner
            message={kpisQuery.error instanceof Error ? kpisQuery.error.message : 'Failed to load KPIs'}
            onRetry={() => void kpisQuery.refetch()}
          />
        </div>
      )}

      {/* KPI Row */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {kpisQuery.isLoading ? (
          Array.from({ length: 4 }).map((_, i) => <SkeletonCard key={i} />)
        ) : (kpisQuery.data ?? []).length === 0 ? (
          <div className="sm:col-span-2 xl:col-span-4">
            <EmptyState
              icon={Database}
              title="No dataset metrics yet"
              description="Upload a CSV or Excel business dataset to unlock automated data profiling, real KPI calculations, and AI forecasting."
              action={
                <Link to="/datasets">
                  <Button>Upload your first dataset</Button>
                </Link>
              }
            />
          </div>
        ) : (
          (kpisQuery.data ?? []).map((kpi) => (
            <Card key={kpi.id} className="flex flex-col justify-between gap-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider text-textMuted">{kpi.label}</p>
                  <p className="mt-2 text-[28px] font-bold leading-none text-textPrimary tabular-nums">{kpi.value}</p>
                </div>
                <Sparkline
                  data={kpi.sparkline}
                  color={kpi.trend === 'down' ? '#EF4444' : kpi.trend === 'neutral' ? '#F59E0B' : '#3B82F6'}
                />
              </div>
              <div className="flex items-center justify-between text-xs">
                <div
                  className={cn(
                    'flex items-center gap-1 font-medium',
                    kpi.trend === 'up' && 'text-emerald-400',
                    kpi.trend === 'down' && 'text-red-400',
                    kpi.trend === 'neutral' && 'text-amber-300'
                  )}
                >
                  {kpi.trend === 'up' && <ArrowUpRight className="h-3.5 w-3.5" />}
                  {kpi.trend === 'down' && <ArrowDownRight className="h-3.5 w-3.5" />}
                  <span>
                    {kpi.delta_pct !== null ? `${kpi.delta_pct > 0 ? '+' : ''}${kpi.delta_pct}% ` : ''}
                    {kpi.delta_label}
                  </span>
                </div>
                {kpi.analytical_query_id && (
                  <span className="font-mono text-[10px] text-textMuted">{kpi.analytical_query_id}</span>
                )}
              </div>
            </Card>
          ))
        )}
      </div>

      {/* Main Grid */}
      <div className="mt-6 grid gap-6 xl:grid-cols-3">
        <div className="xl:col-span-2">
          {USE_DEV_FIXTURES ? (
            <DynamicChartRenderer
              height={300}
              spec={{
                type: 'area',
                title: 'Revenue vs. Gross Profit (12-Month Trend)',
                subtitle: 'Dev fixture preview · Live data streams from QueryPlan engine in Phase 7',
                x_key: 'month',
                series: [
                  { key: 'revenue', label: 'Revenue (USD)', color: '#3B82F6' },
                  { key: 'profit', label: 'Gross Profit (USD)', color: '#8B5CF6' },
                ],
                data: DEV_REVENUE_SERIES,
              }}
            />
          ) : (
            <EmptyState
              icon={Sparkles}
              title="Run a BI query to visualize trends"
              description="Once datasets are uploaded, real time-series revenue and margin trends appear here."
              action={<Link to="/analytics"><Button variant="secondary">Open Analytics</Button></Link>}
            />
          )}
        </div>

        {/* Pending Approvals Card */}
        <Card className="flex flex-col">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <CheckSquare className="h-4 w-4 text-amber-400" />
              <h2 className="text-sm font-semibold text-textPrimary">Approvals Queue</h2>
            </div>
            <Link to="/approvals" className="text-xs font-medium text-accentBlue hover:underline">
              Review all
            </Link>
          </div>
          <div className="flex-1 space-y-3">
            {pendingProposals.length === 0 ? (
              <p className="py-8 text-center text-xs text-textMuted">No automation proposals awaiting review.</p>
            ) : (
              pendingProposals.map((prop) => (
                <Link
                  key={prop.id}
                  to="/approvals"
                  className="block rounded-xl border border-borderSubtle bg-elevated/60 p-3.5 transition hover:border-borderStrong"
                >
                  <div className="flex items-center justify-between gap-2">
                    <RiskBadge risk={prop.risk_level} />
                    <span className="font-mono text-[10px] text-textMuted">{prop.action_type}</span>
                  </div>
                  <p className="mt-2 text-sm font-medium text-textPrimary">{prop.title}</p>
                  <p className="mt-1 line-clamp-2 text-xs text-textSecondary">{prop.business_reason}</p>
                </Link>
              ))
            )}
          </div>
        </Card>
      </div>

      {/* Bottom Row: Recent Agent Runs & Datasets */}
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card>
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-textPrimary">Recent Multi-Agent Runs</h2>
            <Link to="/agents" className="text-xs font-medium text-accentBlue hover:underline">
              View history
            </Link>
          </div>
          {(runsQuery.data ?? []).length === 0 ? (
            <p className="py-6 text-center text-xs text-textMuted">No agent runs executed yet.</p>
          ) : (
            <div className="space-y-3">
              {(runsQuery.data ?? []).slice(0, 4).map((run) => (
                <div key={run.id} className="rounded-xl border border-borderSubtle bg-surface p-3.5">
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-sm font-medium text-textPrimary">{run.objective}</p>
                    <StatusBadge status={run.status} />
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-textMuted">
                    <Badge tone="violet">{run.selected_agents.length} agents</Badge>
                    <span>{run.model_used ?? 'default'}</span>
                    <span>·</span>
                    <span>{formatRelativeTime(run.created_at)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card>
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-textPrimary">Active Datasets</h2>
            <Link to="/datasets" className="text-xs font-medium text-accentBlue hover:underline">
              Manage datasets
            </Link>
          </div>
          {(datasetsQuery.data ?? []).length === 0 ? (
            <p className="py-6 text-center text-xs text-textMuted">No datasets uploaded yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-borderSubtle text-[11px] uppercase tracking-wider text-textMuted">
                  <tr>
                    <th className="pb-2">Name</th>
                    <th className="pb-2">Rows</th>
                    <th className="pb-2">Quality</th>
                    <th className="pb-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-borderSubtle/60">
                  {(datasetsQuery.data ?? []).slice(0, 5).map((ds) => (
                    <tr key={ds.id} className="hover:bg-elevated/40">
                      <td className="py-2.5 pr-3 font-medium text-textPrimary">{ds.name}</td>
                      <td className="py-2.5 pr-3 tabular-nums text-textSecondary">{ds.row_count.toLocaleString()}</td>
                      <td className="py-2.5 pr-3">
                        {ds.quality_score != null ? (
                          <Badge tone={ds.quality_score >= 80 ? 'success' : ds.quality_score >= 60 ? 'warning' : 'danger'}>
                            {ds.quality_score.toFixed(1)}
                          </Badge>
                        ) : (
                          <span className="text-textMuted">—</span>
                        )}
                      </td>
                      <td className="py-2.5 text-right">
                        <Link to={`/datasets/${ds.id}/explorer`} className="font-medium text-accentBlue hover:underline">
                          Explore
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
