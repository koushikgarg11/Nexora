import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { BarChart3, Code2, Search } from 'lucide-react';
import { USE_DEV_FIXTURES } from '@/api/client';
import { nexoraApi } from '@/api/nexoraApi';
import { DynamicChartRenderer } from '@/components/charts/DynamicChartRenderer';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  InfoBanner,
  PageHeader,
} from '@/components/ui/Primitives';
import { useAppContext } from '@/context/AppContext';

export function AnalyticsPage() {
  const { activeWorkspace } = useAppContext();
  const wsId = activeWorkspace?.id;
  const [question, setQuestion] = useState('');
  const [showPlan, setShowPlan] = useState(false);
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);

  const queriesQuery = useQuery({
    queryKey: ['queries', wsId],
    queryFn: () => nexoraApi.listQueries(wsId!),
    enabled: !!wsId,
  });

  const queries = queriesQuery.data ?? [];
  const activeQuery = queries[selectedIdx] ?? queries[0] ?? null;

  const onAsk = (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    if (USE_DEV_FIXTURES) {
      setNotice(
        'Natural-language QueryPlan execution runs against the live FastAPI + Parquet analytics engine (Phase 7). Showing labeled fixture queries below.'
      );
      return;
    }
    setNotice('Connect a dataset version to execute live QueryPlan analytics.');
  };

  return (
    <div>
      <PageHeader
        title="Analytics & Conversational BI"
        subtitle="Validated, parameterized QueryPlan analytics — zero arbitrary SQL or fabricated numbers."
        actions={
          <Button variant="secondary" size="sm" onClick={() => setShowPlan((v) => !v)}>
            <Code2 className="h-3.5 w-3.5" />
            {showPlan ? 'Hide QueryPlan JSON' : 'Inspect QueryPlan JSON'}
          </Button>
        }
      />

      <Card className="mb-6">
        <form onSubmit={onAsk} className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-textMuted" />
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask a metric question (e.g., Which products generate the highest gross margin?)"
              className="w-full rounded-lg border border-borderSubtle bg-elevated py-2.5 pl-10 pr-4 text-sm text-textPrimary placeholder:text-textMuted focus:border-accentBlue focus:outline-none"
            />
          </div>
          <Button type="submit">Run Safe Query</Button>
        </form>
        {notice && <InfoBanner className="mt-3">{notice}</InfoBanner>}
      </Card>

      {!activeQuery ? (
        <EmptyState
          icon={BarChart3}
          title="No analytical queries yet"
          description="Upload a dataset and submit a business question to inspect validated QueryPlans and interactive charts."
        />
      ) : (
        <div className="grid gap-6 xl:grid-cols-3">
          {/* Saved query list */}
          <Card className="space-y-2.5">
            <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-textMuted">Saved Analytical Queries</h2>
            {queries.map((q, idx) => (
              <button
                key={q.id}
                onClick={() => setSelectedIdx(idx)}
                className={`w-full rounded-xl border p-3 text-left transition ${
                  idx === selectedIdx
                    ? 'border-accentBlue/50 bg-blue-500/10'
                    : 'border-borderSubtle bg-surface hover:border-borderStrong'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[10px] text-accentBlue">{q.id}</span>
                  <span className="text-[10px] text-textMuted tabular-nums">{q.execution_ms} ms</span>
                </div>
                <p className="mt-1.5 text-xs font-medium text-textPrimary">{q.question ?? 'Direct QueryPlan'}</p>
              </button>
            ))}
          </Card>

          {/* Visualization + Evidence */}
          <div className="space-y-6 xl:col-span-2">
            {activeQuery.answer_summary && (
              <Card>
                <div className="flex items-center gap-2">
                  <Badge tone="blue" className="font-mono">{activeQuery.id}</Badge>
                  <span className="text-xs text-textMuted">{activeQuery.row_count_returned} rows · {activeQuery.execution_ms} ms</span>
                </div>
                <p className="mt-3 text-sm leading-relaxed text-textPrimary">{activeQuery.answer_summary}</p>
              </Card>
            )}

            {activeQuery.chart_spec && <DynamicChartRenderer spec={activeQuery.chart_spec} height={280} />}

            {showPlan && (
              <Card>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-textMuted">
                  Validated QueryPlan AST
                </h3>
                <pre className="overflow-x-auto rounded-lg border border-borderSubtle bg-canvas p-4 font-mono text-xs text-sky-200">
                  {JSON.stringify(activeQuery.query_plan, null, 2)}
                </pre>
              </Card>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
