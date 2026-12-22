import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, Clock, ShieldAlert, XCircle } from 'lucide-react';
import { nexoraApi } from '@/api/nexoraApi';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Modal,
  PageHeader,
  RiskBadge,
  StatusBadge,
} from '@/components/ui/Primitives';
import { useAppContext } from '@/context/AppContext';
import type { AutomationProposal } from '@/types/api';
import { formatDateShort, formatRelativeTime } from '@/lib/utils';

export function ApprovalsPage() {
  const { activeWorkspace } = useAppContext();
  const wsId = activeWorkspace?.id;
  const queryClient = useQueryClient();

  const [reviewTarget, setReviewTarget] = useState<{ proposal: AutomationProposal; mode: 'approve' | 'reject' } | null>(null);
  const [rationale, setRationale] = useState('');
  const [error, setError] = useState<string | null>(null);

  const proposalsQuery = useQuery({
    queryKey: ['proposals', wsId],
    queryFn: () => nexoraApi.listProposals(wsId!),
    enabled: !!wsId,
  });

  const decisionMutation = useMutation({
    mutationFn: async () => {
      if (!reviewTarget) return;
      if (reviewTarget.mode === 'approve') {
        return nexoraApi.approveProposal(reviewTarget.proposal.id, rationale.trim());
      }
      return nexoraApi.rejectProposal(reviewTarget.proposal.id, rationale.trim());
    },
    onSuccess: () => {
      setReviewTarget(null);
      setRationale('');
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ['proposals', wsId] });
      void queryClient.invalidateQueries({ queryKey: ['kpis', wsId] });
      void queryClient.invalidateQueries({ queryKey: ['auditLogs', wsId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : 'Decision failed'),
  });

  const proposals = proposalsQuery.data ?? [];
  const pending = proposals.filter((p) => p.status === 'pending_approval');
  const reviewed = proposals.filter((p) => p.status !== 'pending_approval');

  const submitDecision = () => {
    if (!reviewTarget) return;
    if (reviewTarget.mode === 'reject' && !rationale.trim()) {
      setError('Rejection rationale is required for the immutable audit log.');
      return;
    }
    decisionMutation.mutate();
  };

  return (
    <div>
      <PageHeader
        title="Approvals Center"
        subtitle="Human-in-the-loop gate. Zero automation executes without an authenticated, DB-recorded approval."
      />

      {/* Pending Queue */}
      <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-amber-300">
        Pending Human Review ({pending.length})
      </h2>

      {pending.length === 0 ? (
        <EmptyState
          icon={CheckCircle2}
          title="All caught up"
          description="No automation proposals are currently awaiting your approval."
        />
      ) : (
        <div className="space-y-4">
          {pending.map((prop) => (
            <Card key={prop.id} className="border-amber-500/25">
              <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                <div className="flex-1 space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <RiskBadge risk={prop.risk_level} />
                    <StatusBadge status={prop.status} />
                    <Badge tone="blue" className="font-mono">{prop.action_type}</Badge>
                    <span className="inline-flex items-center gap-1 text-[11px] text-textMuted">
                      <Clock className="h-3 w-3" />
                      Expires {formatDateShort(prop.expires_at)}
                    </span>
                  </div>

                  <h3 className="text-base font-semibold text-textPrimary">{prop.title}</h3>
                  <p className="text-sm text-textSecondary">{prop.business_reason}</p>
                  <p className="text-xs text-textMuted">
                    <strong className="text-textSecondary">Expected outcome:</strong> {prop.expected_outcome}
                  </p>

                  <pre className="mt-3 overflow-x-auto rounded-lg border border-borderSubtle bg-canvas p-3 font-mono text-[11px] text-slate-300">
                    {JSON.stringify(prop.payload_json, null, 2)}
                  </pre>
                </div>

                <div className="flex shrink-0 gap-2 lg:flex-col">
                  <Button
                    variant="success"
                    onClick={() => {
                      setError(null);
                      setRationale('');
                      setReviewTarget({ proposal: prop, mode: 'approve' });
                    }}
                  >
                    <CheckCircle2 className="h-4 w-4" />
                    Approve &amp; Execute
                  </Button>
                  <Button
                    variant="danger"
                    onClick={() => {
                      setError(null);
                      setRationale('');
                      setReviewTarget({ proposal: prop, mode: 'reject' });
                    }}
                  >
                    <XCircle className="h-4 w-4" />
                    Reject
                  </Button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Decision History */}
      <h2 className="mb-3 mt-8 text-xs font-semibold uppercase tracking-wider text-textMuted">
        Decision &amp; Execution History ({reviewed.length})
      </h2>
      <div className="space-y-3">
        {reviewed.map((prop) => (
          <Card key={prop.id} className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge status={prop.status} />
                <span className="text-sm font-medium text-textPrimary">{prop.title}</span>
              </div>
              <div className="mt-1 text-xs text-textSecondary">
                {prop.decision ? (
                  <>
                    Reviewed by <strong>{prop.decision.reviewer_name}</strong> ({formatRelativeTime(prop.decision.decided_at)})
                    {prop.decision.rationale && ` — "${prop.decision.rationale}"`}
                  </>
                ) : (
                  'No decision recorded.'
                )}
              </div>
            </div>
            <div className="font-mono text-[11px] text-textMuted">
              {prop.executions[0] ? `exec: ${prop.executions[0].status} (attempt ${prop.executions[0].attempt_count})` : 'not executed'}
            </div>
          </Card>
        ))}
      </div>

      {/* Confirmation Modal */}
      <Modal
        open={!!reviewTarget}
        title={
          reviewTarget?.mode === 'approve'
            ? 'Approve & Execute Action'
            : 'Reject Automation Proposal'
        }
        description={reviewTarget?.proposal.title}
        onClose={() => setReviewTarget(null)}
      >
        <div className="space-y-4">
          <div className="flex items-start gap-2 rounded-lg border border-borderSubtle bg-surface p-3 text-xs text-textSecondary">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <span>
              Your decision is recorded permanently in the append-only audit log with idempotency key{' '}
              <code className="font-mono text-textPrimary">{reviewTarget?.proposal.idempotency_key}</code>.
            </span>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-textSecondary">
              Reviewer Rationale {reviewTarget?.mode === 'reject' ? '(required)' : '(optional)'}
            </label>
            <textarea
              rows={3}
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
              placeholder={
                reviewTarget?.mode === 'approve'
                  ? 'e.g., Confirmed KPI numbers match internal ledger.'
                  : 'e.g., Stock threshold changed manually this morning.'
              }
              className="w-full rounded-lg border border-borderSubtle bg-canvas p-3 text-sm text-textPrimary placeholder:text-textMuted focus:border-accentBlue focus:outline-none"
            />
          </div>

          {error && <ErrorBanner message={error} />}

          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setReviewTarget(null)}>Cancel</Button>
            <Button
              variant={reviewTarget?.mode === 'approve' ? 'success' : 'danger'}
              loading={decisionMutation.isPending}
              onClick={submitDecision}
            >
              {reviewTarget?.mode === 'approve' ? 'Confirm Approval' : 'Confirm Rejection'}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
