import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { KeyRound, Shield, Users, CheckCircle2 } from 'lucide-react';
import { nexoraApi } from '@/api/nexoraApi';
import {
  Badge,
  Button,
  Card,
  InfoBanner,
  PageHeader,
} from '@/components/ui/Primitives';
import { useAppContext } from '@/context/AppContext';
import type { LLMProviderName } from '@/types/api';
import { formatRelativeTime } from '@/lib/utils';

export function SettingsPage() {
  const { user, activeWorkspace, refreshWorkspaceContext } = useAppContext();
  const wsId = activeWorkspace?.id;
  const queryClient = useQueryClient();

  const [tab, setTab] = useState<'llm' | 'members' | 'audit' | 'account'>('llm');
  const [provider, setProvider] = useState<LLMProviderName>('gemini');
  const [modelName, setModelName] = useState('gemini-2.5-flash');
  const [apiKey, setApiKey] = useState('');
  const [temperature, setTemperature] = useState(0.1);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);

  const llmQuery = useQuery({
    queryKey: ['llmConfig', wsId],
    queryFn: () => nexoraApi.getLlmConfig(wsId!),
    enabled: !!wsId,
  });

  const membersQuery = useQuery({
    queryKey: ['members', wsId],
    queryFn: () => nexoraApi.listMembers(wsId!),
    enabled: !!wsId && tab === 'members',
  });

  const auditQuery = useQuery({
    queryKey: ['auditLogs', wsId],
    queryFn: () => nexoraApi.listAuditLogs(wsId!),
    enabled: !!wsId && tab === 'audit',
  });

  useEffect(() => {
    if (llmQuery.data) {
      setProvider(llmQuery.data.provider);
      setModelName(llmQuery.data.model_name);
      setTemperature(llmQuery.data.temperature);
    }
  }, [llmQuery.data]);

  const saveMutation = useMutation({
    mutationFn: () =>
      nexoraApi.updateLlmConfig(wsId!, {
        provider,
        model_name: modelName,
        api_key: apiKey.trim() || undefined,
        temperature,
      }),
    onSuccess: () => {
      setApiKey('');
      setSaveMessage('LLM provider configuration updated (API keys masked & Fernet-encrypted server-side).');
      void queryClient.invalidateQueries({ queryKey: ['llmConfig', wsId] });
      void refreshWorkspaceContext();
    },
  });

  const providerOptions = llmQuery.data?.available_providers ?? [
    { provider: 'gemini' as const, models: ['gemini-2.5-flash', 'gemini-2.5-pro'], server_key_configured: false },
    { provider: 'openai' as const, models: ['gpt-4.1-mini', 'gpt-4.1'], server_key_configured: false },
    { provider: 'anthropic' as const, models: ['claude-sonnet-4-5', 'claude-3-7-sonnet'], server_key_configured: false },
  ];

  const activeProviderMeta = providerOptions.find((p) => p.provider === provider) ?? providerOptions[0];

  return (
    <div>
      <PageHeader
        title="Settings"
        subtitle="Manage LLM providers, workspace RBAC members, account details, and immutable audit logs."
      />

      <div className="mb-6 flex flex-wrap gap-2 border-b border-borderSubtle">
        {[
          { id: 'llm', label: 'AI Providers', icon: KeyRound },
          { id: 'members', label: 'Members & RBAC', icon: Users },
          { id: 'audit', label: 'Audit Logs', icon: Shield },
          { id: 'account', label: 'Account', icon: CheckCircle2 },
        ].map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            onClick={() => setTab(id as 'llm' | 'members' | 'audit' | 'account')}
            className={`inline-flex items-center gap-1.5 border-b-2 px-4 py-2.5 text-sm font-medium transition ${
              tab === id
                ? 'border-accentBlue text-textPrimary'
                : 'border-transparent text-textSecondary hover:text-textPrimary'
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            {label}
          </button>
        ))}
      </div>

      {tab === 'llm' && (
        <Card className="max-w-2xl space-y-5">
          <div>
            <h2 className="text-base font-semibold text-textPrimary">Workspace LLM Provider</h2>
            <p className="mt-1 text-xs text-textSecondary">
              Switch providers without altering agent business logic. Custom BYOK keys are encrypted with Fernet and never returned in plaintext.
            </p>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            {providerOptions.map((opt) => (
              <button
                key={opt.provider}
                type="button"
                onClick={() => {
                  setProvider(opt.provider);
                  setModelName(opt.models[0]);
                }}
                className={`rounded-xl border p-3.5 text-left transition ${
                  provider === opt.provider
                    ? 'border-accentBlue bg-blue-500/10'
                    : 'border-borderSubtle bg-surface hover:border-borderStrong'
                }`}
              >
                <div className="text-sm font-semibold capitalize text-textPrimary">{opt.provider}</div>
                <div className="mt-1">
                  <Badge tone={opt.server_key_configured ? 'success' : 'neutral'}>
                    {opt.server_key_configured ? 'Server key ready' : 'BYOK optional'}
                  </Badge>
                </div>
              </button>
            ))}
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs text-textSecondary">Model</label>
              <select
                value={modelName}
                onChange={(e) => setModelName(e.target.value)}
                className="w-full rounded-lg border border-borderSubtle bg-elevated px-3 py-2 font-mono text-xs text-textPrimary"
              >
                {activeProviderMeta.models.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs text-textSecondary">Temperature ({temperature})</label>
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={temperature}
                onChange={(e) => setTemperature(Number(e.target.value))}
                className="mt-2 w-full accent-blue-500"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs text-textSecondary">
              Custom API Key (BYOK) {llmQuery.data?.key_hint && <span className="font-mono text-textMuted">· Saved: {llmQuery.data.key_hint}</span>}
            </label>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="Leave blank to keep existing key or server default"
              className="w-full rounded-lg border border-borderSubtle bg-elevated px-3.5 py-2 font-mono text-xs text-textPrimary placeholder:text-textMuted"
            />
          </div>

          {saveMessage && <InfoBanner>{saveMessage}</InfoBanner>}

          <Button loading={saveMutation.isPending} onClick={() => saveMutation.mutate()}>
            Save Provider Settings
          </Button>
        </Card>
      )}

      {tab === 'members' && (
        <Card className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-borderSubtle bg-elevated/40 text-[11px] uppercase tracking-wider text-textMuted">
                <tr>
                  <th className="px-5 py-3">Member</th>
                  <th className="px-4 py-3">Email</th>
                  <th className="px-5 py-3">Role</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-borderSubtle/60">
                {(membersQuery.data ?? []).map((m) => (
                  <tr key={m.id}>
                    <td className="px-5 py-3.5 font-medium text-textPrimary">{m.full_name}</td>
                    <td className="px-4 py-3.5 text-textSecondary">{m.email}</td>
                    <td className="px-5 py-3.5">
                      <Badge tone={m.role === 'owner' ? 'violet' : m.role === 'approver' ? 'warning' : 'blue'}>
                        {m.role}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {tab === 'audit' && (
        <Card className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-borderSubtle bg-elevated/40 text-[11px] uppercase tracking-wider text-textMuted">
                <tr>
                  <th className="px-5 py-3">Timestamp</th>
                  <th className="px-4 py-3">Actor</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Resource</th>
                  <th className="px-5 py-3">Request ID</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-borderSubtle/60">
                {(auditQuery.data ?? []).map((log) => (
                  <tr key={log.id} className="hover:bg-elevated/30">
                    <td className="whitespace-nowrap px-5 py-3 text-textMuted">{formatRelativeTime(log.created_at)}</td>
                    <td className="px-4 py-3">
                      <Badge tone={log.actor_type === 'user' ? 'blue' : log.actor_type === 'agent' ? 'violet' : 'neutral'}>
                        {log.actor_label}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 font-mono font-medium text-textPrimary">{log.action}</td>
                    <td className="px-4 py-3 font-mono text-textSecondary">
                      {log.resource_type}{log.resource_id ? `:${log.resource_id}` : ''}
                    </td>
                    <td className="px-5 py-3 font-mono text-textMuted">{log.request_id ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {tab === 'account' && (
        <Card className="max-w-lg space-y-3 text-sm">
          <h2 className="text-base font-semibold text-textPrimary">Account Profile</h2>
          <div className="flex justify-between border-b border-borderSubtle py-2">
            <span className="text-textMuted">Full Name</span>
            <span className="text-textPrimary">{user?.full_name ?? '—'}</span>
          </div>
          <div className="flex justify-between border-b border-borderSubtle py-2">
            <span className="text-textMuted">Email</span>
            <span className="text-textPrimary">{user?.email ?? '—'}</span>
          </div>
          <div className="flex justify-between py-2">
            <span className="text-textMuted">Workspace Role</span>
            <Badge tone="violet">{activeWorkspace?.role ?? '—'}</Badge>
          </div>
        </Card>
      )}
    </div>
  );
}
