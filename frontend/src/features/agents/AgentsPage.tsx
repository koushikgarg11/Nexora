import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Bot, Clock, Cpu, Eye } from 'lucide-react';
import { nexoraApi } from '@/api/nexoraApi';
import { Badge, Button, Card, Modal, PageHeader, StatusBadge } from '@/components/ui/Primitives';
import { useAppContext } from '@/context/AppContext';
import { AGENT_LABELS, formatRelativeTime } from '@/lib/utils';
import type { AgentStep } from '@/types/api';

const CANONICAL_AGENTS = Object.keys(AGENT_LABELS);

export function AgentsPage() {
  const { activeWorkspace } = useAppContext();
  const wsId = activeWorkspace?.id;
  const [selectedStep, setSelectedStep] = useState<AgentStep | null>(null);

  const runsQuery = useQuery({
    queryKey: ['agentRuns', wsId],
    queryFn: () => nexoraApi.listAgentRuns(wsId!),
    enabled: !!wsId,
  });

  const runs = runsQuery.data ?? [];
  const allSteps = runs.flatMap((r) => r.steps);

  return (
    <div>
      <PageHeader
        title="AI Agents"
        subtitle="Registry, status, and execution telemetry for all 7 LangGraph specialist agents."
      />

      {/* 7-Agent Registry */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {CANONICAL_AGENTS.map((slug) => {
          const meta = AGENT_LABELS[slug];
          const invocations = allSteps.filter((s) => s.agent_name === slug).length;
          return (
            <Card key={slug} className="flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-violet-500/30 bg-violet-500/10 text-violet-300">
                    <Bot className="h-4 w-4" />
                  </span>
                  <Badge tone={invocations > 0 ? 'success' : 'neutral'}>
                    {invocations > 0 ? `${invocations} run${invocations > 1 ? 's' : ''}` : 'idle'}
                  </Badge>
                </div>
                <h2 className="mt-3 text-sm font-semibold text-textPrimary">{meta.label}</h2>
                <p className="mt-1 text-xs leading-relaxed text-textSecondary">{meta.description}</p>
              </div>
              <div className="mt-4 font-mono text-[10px] text-textMuted">slug: {slug}</div>
            </Card>
          );
        })}
      </div>

      {/* Run History & Step Inspector */}
      <Card className="mt-6 p-0">
        <div className="border-b border-borderSubtle px-5 py-4">
          <h2 className="text-sm font-semibold text-textPrimary">Execution Step History</h2>
        </div>
        {allSteps.length === 0 ? (
          <div className="p-8 text-center text-xs text-textMuted">No agent execution steps recorded yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-borderSubtle bg-elevated/40 text-[11px] uppercase tracking-wider text-textMuted">
                <tr>
                  <th className="px-5 py-3">Agent</th>
                  <th className="px-4 py-3">Run ID</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Tokens</th>
                  <th className="px-4 py-3">Latency</th>
                  <th className="px-4 py-3">Started</th>
                  <th className="px-5 py-3 text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-borderSubtle/60">
                {allSteps.map((step) => (
                  <tr key={step.id} className="hover:bg-elevated/30">
                    <td className="px-5 py-3 font-mono font-medium text-textPrimary">{step.agent_name}</td>
                    <td className="px-4 py-3 font-mono text-textMuted">{step.agent_run_id}</td>
                    <td className="px-4 py-3"><StatusBadge status={step.status} /></td>
                    <td className="px-4 py-3 tabular-nums text-textSecondary">
                      <span className="inline-flex items-center gap-1">
                        <Cpu className="h-3 w-3 text-accentViolet" />
                        {(step.input_tokens + step.output_tokens).toLocaleString()}
                      </span>
                    </td>
                    <td className="px-4 py-3 tabular-nums text-textSecondary">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3 text-textMuted" />
                        {step.latency_ms ?? 0} ms
                      </span>
                    </td>
                    <td className="px-4 py-3 text-textMuted">{formatRelativeTime(step.started_at)}</td>
                    <td className="px-5 py-3 text-right">
                      <Button variant="secondary" size="sm" onClick={() => setSelectedStep(step)}>
                        <Eye className="h-3.5 w-3.5" />
                        JSON
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Modal
        open={!!selectedStep}
        title={selectedStep ? `${selectedStep.agent_name} · step #${selectedStep.step_order}` : ''}
        description={selectedStep ? `Run ${selectedStep.agent_run_id} · ${selectedStep.latency_ms ?? 0} ms` : undefined}
        onClose={() => setSelectedStep(null)}
      >
        {selectedStep && (
          <div className="space-y-4">
            <div>
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wider text-textMuted">Input Payload</h4>
              <pre className="max-h-40 overflow-auto rounded-lg border border-borderSubtle bg-canvas p-3 font-mono text-[11px] text-slate-200">
                {JSON.stringify(selectedStep.input_json, null, 2)}
              </pre>
            </div>
            <div>
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wider text-textMuted">Structured Output</h4>
              <pre className="max-h-48 overflow-auto rounded-lg border border-borderSubtle bg-canvas p-3 font-mono text-[11px] text-emerald-200">
                {JSON.stringify(selectedStep.output_json, null, 2)}
              </pre>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
