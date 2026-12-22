import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Bot, CheckCircle2, Clock, Link2, Send, Sparkles } from 'lucide-react';
import { USE_DEV_FIXTURES } from '@/api/client';
import { nexoraApi } from '@/api/nexoraApi';
import { DynamicChartRenderer } from '@/components/charts/DynamicChartRenderer';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  InfoBanner,
  PageHeader,
  StatusBadge,
} from '@/components/ui/Primitives';
import { useAppContext } from '@/context/AppContext';
import { AGENT_LABELS } from '@/lib/utils';

export function AiWorkspacePage() {
  const { activeWorkspace } = useAppContext();
  const wsId = activeWorkspace?.id;
  const [objective, setObjective] = useState('');
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>('');
  const [notice, setNotice] = useState<string | null>(null);

  const datasetsQuery = useQuery({
    queryKey: ['datasets', wsId],
    queryFn: () => nexoraApi.listDatasets(wsId!),
    enabled: !!wsId,
  });

  const runsQuery = useQuery({
    queryKey: ['agentRuns', wsId],
    queryFn: () => nexoraApi.listAgentRuns(wsId!),
    enabled: !!wsId,
  });

  const startMutation = useMutation({
    mutationFn: () =>
      nexoraApi.startAgentRun(wsId!, objective.trim(), selectedDatasetId || null),
    onSuccess: () => {
      setObjective('');
      setNotice('Agent run queued. Streaming progress will appear below.');
      void runsQuery.refetch();
    },
  });

  const latestRun = runsQuery.data?.[0] ?? null;

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!objective.trim() || !wsId) return;
    if (USE_DEV_FIXTURES) {
      setNotice(
        'Live multi-agent execution is disabled in dev-fixture mode (no fake AI responses). Connect the Phase 5/6 FastAPI + LangGraph backend to execute real runs.'
      );
      return;
    }
    startMutation.mutate();
  };

  return (
    <div>
      <PageHeader
        title="AI Workspace"
        subtitle="Coordinate Nexora AI's 7 specialist agents with grounded evidence attribution & live execution trace."
        actions={
          <Link to="/agents">
            <Button variant="secondary" size="sm">
              <Bot className="h-3.5 w-3.5" />
              Inspect All Agents
            </Button>
          </Link>
        }
      />

      {/* Command composer */}
      <Card className="mb-6">
        <form onSubmit={(e) => void onSubmit(e)} className="space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-2 text-xs font-medium text-accentViolet">
              <Sparkles className="h-4 w-4" />
              <span>Multi-Agent Objective</span>
            </div>
            <select
              value={selectedDatasetId}
              onChange={(e) => setSelectedDatasetId(e.target.value)}
              aria-label="Target dataset"
              className="rounded-lg border border-borderSubtle bg-elevated px-3 py-1.5 text-xs text-textPrimary focus:border-accentBlue focus:outline-none"
            >
              <option value="">All / No dataset bound</option>
              {(datasetsQuery.data ?? []).map((ds) => (
                <option key={ds.id} value={ds.id}>
                  {ds.name} ({ds.row_count.toLocaleString()} rows)
                </option>
              ))}
            </select>
          </div>

          <textarea
            rows={3}
            value={objective}
            onChange={(e) => setObjective(e.target.value)}
            placeholder="Describe a business problem (e.g., Why did Q3 revenue decline, forecast Q1 2027, and draft safe follow-up notifications?)"
            className="w-full rounded-xl border border-borderSubtle bg-elevated p-3.5 text-sm text-textPrimary placeholder:text-textMuted focus:border-accentBlue focus:outline-none focus:ring-2 focus:ring-blue-500/25"
          />

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-1.5">
              {[
                'Diagnose Q3 revenue decline',
                'Top margin products & outliers',
                'Forecast next quarter demand',
              ].map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => setObjective(prompt)}
                  className="rounded-full border border-borderSubtle bg-surface px-3 py-1 text-[11px] text-textSecondary transition hover:border-borderStrong hover:text-textPrimary"
                >
                  {prompt}
                </button>
              ))}
            </div>
            <Button type="submit" loading={startMutation.isPending} disabled={!objective.trim()}>
              <Send className="h-3.5 w-3.5" />
              Run Orchestrator
            </Button>
          </div>
        </form>

        {notice && <InfoBanner className="mt-4">{notice}</InfoBanner>}
        {startMutation.isError && (
          <div className="mt-4">
            <ErrorBanner message={startMutation.error instanceof Error ? startMutation.error.message : 'Run failed'} />
          </div>
        )}
      </Card>

      {/* Active/Latest Run Breakdown */}
      {!latestRun ? (
        <EmptyState
          icon={Sparkles}
          title="No agent runs yet"
          description="Submit a business objective above to watch Orchestrator coordinate Data Analyst, BI Analyst, Forecasting, Research, Automation, and Reporting agents."
        />
      ) : (
        <div className="grid gap-6 xl:grid-cols-3">
          {/* Evidence-Backed Summary */}
          <div className="space-y-6 xl:col-span-2">
            <Card>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[11px] text-textMuted">{latestRun.id}</span>
                    <StatusBadge status={latestRun.status} />
                  </div>
                  <h2 className="mt-2 text-lg font-semibold text-textPrimary">{latestRun.objective}</h2>
                </div>
                <div className="text-right text-[11px] text-textMuted">
                  <div>{latestRun.provider_used ?? '—'} · {latestRun.model_used ?? '—'}</div>
                  <div className="tabular-nums">
                    {(latestRun.total_input_tokens + latestRun.total_output_tokens).toLocaleString()} tokens · ${latestRun.estimated_cost_usd.toFixed(4)}
                  </div>
                </div>
              </div>

              {latestRun.final_summary && (
                <div className="mt-4 rounded-xl border border-blue-500/25 bg-blue-500/5 p-4 text-sm leading-relaxed text-textPrimary">
                  {latestRun.final_summary}
                </div>
              )}

              {latestRun.key_findings.length > 0 && (
                <div className="mt-5">
                  <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-textMuted">
                    Evidence-Backed Findings
                  </h3>
                  <div className="space-y-2.5">
                    {latestRun.key_findings.map((f, idx) => (
                      <div key={idx} className="flex flex-col gap-2 rounded-xl border border-borderSubtle bg-surface p-3.5 sm:flex-row sm:items-center sm:justify-between">
                        <div className="flex items-start gap-2.5 text-sm text-textPrimary">
                          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                          <span>{f.text}</span>
                        </div>
                        <Badge tone="blue" className="shrink-0 font-mono">
                          <Link2 className="h-3 w-3" />
                          {f.evidence_type}: {f.evidence_id}
                        </Badge>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </Card>

            {latestRun.chart_spec && <DynamicChartRenderer spec={latestRun.chart_spec} height={260} />}
          </div>

          {/* Step Execution Timeline */}
          <Card>
            <h3 className="mb-4 text-sm font-semibold text-textPrimary">Agent Execution Timeline</h3>
            <ol className="relative space-y-4 border-l border-borderSubtle pl-5">
              {latestRun.steps.map((step) => {
                const meta = AGENT_LABELS[step.agent_name];
                return (
                  <li key={step.id} className="relative">
                    <span className="absolute -left-[25px] top-1 flex h-3 w-3 rounded-full border border-blue-400 bg-surface" />
                    <div className="rounded-xl border border-borderSubtle bg-surface p-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-textPrimary">{meta?.short ?? step.agent_name}</span>
                        <StatusBadge status={step.status} />
                      </div>
                      <div className="mt-1.5 flex items-center gap-3 text-[11px] text-textMuted tabular-nums">
                        <span className="inline-flex items-center gap-1">
                          <Clock className="h-3 w-3" />
                          {step.latency_ms ?? 0} ms
                        </span>
                        <span>{(step.input_tokens + step.output_tokens).toLocaleString()} tok</span>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>

            {latestRun.status === 'awaiting_approval' && (
              <Link to="/approvals" className="mt-5 block">
                <Button variant="secondary" className="w-full">
                  Review Drafted Proposals
                </Button>
              </Link>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
