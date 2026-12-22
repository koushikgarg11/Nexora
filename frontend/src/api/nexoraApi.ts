import { apiRequest, setAccessToken, USE_DEV_FIXTURES } from '@/api/client';
import {
  DEV_AGENT_RUNS,
  DEV_AUDIT_LOGS,
  DEV_DATASETS,
  DEV_FORECAST,
  DEV_KPIS,
  DEV_LLM_CONFIG,
  DEV_MEMBERS,
  DEV_NOTIFICATIONS,
  DEV_PREVIEW,
  DEV_PROFILES,
  DEV_PROPOSALS,
  DEV_QUERIES,
  DEV_REPORTS,
  DEV_USER,
  DEV_WORKSPACES,
} from '@/fixtures/devFixtures';
import type {
  AgentRun,
  AnalyticalQuery,
  AuditLogEntry,
  AuthResponse,
  AutomationProposal,
  Dataset,
  DatasetPreview,
  DatasetProfile,
  ForecastRun,
  KpiMetric,
  LLMConfig,
  LLMProviderName,
  NotificationItem,
  PaginatedResponse,
  QueryPlan,
  Report,
  User,
  Workspace,
  WorkspaceMember,
} from '@/types/api';

// Mutable in-memory state ONLY for explicit dev-fixture preview sessions.
let fixtureProposals = [...DEV_PROPOSALS];
let fixtureDatasets = [...DEV_DATASETS];
let fixtureLlmConfig: LLMConfig = { ...DEV_LLM_CONFIG };
let fixtureAuditLogs = [...DEV_AUDIT_LOGS];
let fixtureReports = [...DEV_REPORTS];
let fixtureNotifications = [...DEV_NOTIFICATIONS];

const delay = (ms = 140) => new Promise((resolve) => setTimeout(resolve, ms));

export const nexoraApi = {
  // Auth
  async login(email: string, password: string): Promise<AuthResponse> {
    if (USE_DEV_FIXTURES) {
      await delay();
      return {
        user: { ...DEV_USER, email: email || DEV_USER.email },
        access_token: 'dev-fixture-token',
        token_type: 'bearer',
        expires_in: 900,
      };
    }
    const res = await apiRequest<AuthResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    setAccessToken(res.access_token);
    return res;
  },

  async register(full_name: string, email: string, password: string): Promise<AuthResponse> {
    if (USE_DEV_FIXTURES) {
      await delay();
      return {
        user: { ...DEV_USER, full_name, email },
        access_token: 'dev-fixture-token',
        token_type: 'bearer',
        expires_in: 900,
      };
    }
    const res = await apiRequest<AuthResponse>('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ full_name, email, password }),
    });
    setAccessToken(res.access_token);
    return res;
  },

  async logout(): Promise<void> {
    setAccessToken(null);
    if (USE_DEV_FIXTURES) return;
    await apiRequest<void>('/auth/logout', { method: 'POST' });
  },

  async me(): Promise<User> {
    if (USE_DEV_FIXTURES) return DEV_USER;
    return apiRequest<User>('/auth/me');
  },

  // Workspaces
  async listWorkspaces(): Promise<Workspace[]> {
    if (USE_DEV_FIXTURES) return DEV_WORKSPACES;
    const res = await apiRequest<PaginatedResponse<Workspace>>('/workspaces');
    return res.items;
  },

  async listMembers(workspaceId: string): Promise<WorkspaceMember[]> {
    if (USE_DEV_FIXTURES) return DEV_MEMBERS;
    const res = await apiRequest<PaginatedResponse<WorkspaceMember>>(`/workspaces/${workspaceId}/members`);
    return res.items;
  },

  // KPIs
  async getKpis(workspaceId: string): Promise<KpiMetric[]> {
    if (USE_DEV_FIXTURES) {
      const pending = fixtureProposals.filter((p) => p.status === 'pending_approval').length;
      return DEV_KPIS.map((k) => (k.id === 'kpi-approvals' ? { ...k, value: String(pending), numeric_value: pending } : k));
    }
    return apiRequest<KpiMetric[]>(`/workspaces/${workspaceId}/kpis`);
  },

  // Datasets
  async listDatasets(workspaceId: string): Promise<Dataset[]> {
    if (USE_DEV_FIXTURES) return fixtureDatasets;
    const res = await apiRequest<PaginatedResponse<Dataset>>(`/workspaces/${workspaceId}/datasets`);
    return res.items;
  },

  async getDatasetProfile(datasetId: string): Promise<DatasetProfile> {
    if (USE_DEV_FIXTURES) {
      await delay();
      return DEV_PROFILES[datasetId] ?? DEV_PROFILES['ds-sales-001'];
    }
    return apiRequest<DatasetProfile>(`/datasets/${datasetId}/profile`);
  },

  async getDatasetPreview(datasetId: string, limit = 50, offset = 0): Promise<DatasetPreview> {
    if (USE_DEV_FIXTURES) {
      await delay();
      return { ...DEV_PREVIEW, limit, offset };
    }
    return apiRequest<DatasetPreview>(`/datasets/${datasetId}/preview?limit=${limit}&offset=${offset}`);
  },

  async uploadDataset(workspaceId: string, file: File, name?: string): Promise<Dataset> {
    if (USE_DEV_FIXTURES) {
      await delay(300);
      const isXlsx = file.name.toLowerCase().endsWith('.xlsx');
      const created: Dataset = {
        id: `ds-local-${Date.now()}`,
        workspace_id: workspaceId,
        name: name?.trim() || file.name.replace(/\.(csv|xlsx)$/i, ''),
        description: 'Uploaded in dev-fixture mode (not persisted to backend yet).',
        status: 'ready',
        current_version_id: `dsv-local-${Date.now()}`,
        version_number: 1,
        original_filename: file.name,
        file_format: isXlsx ? 'xlsx' : 'csv',
        file_size_bytes: file.size,
        row_count: 0,
        column_count: 0,
        quality_score: null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      fixtureDatasets = [created, ...fixtureDatasets];
      return created;
    }
    const form = new FormData();
    form.append('file', file);
    if (name) form.append('name', name);
    return apiRequest<Dataset>(`/workspaces/${workspaceId}/datasets/upload`, {
      method: 'POST',
      body: form,
    });
  },

  async deleteDataset(datasetId: string): Promise<void> {
    if (USE_DEV_FIXTURES) {
      fixtureDatasets = fixtureDatasets.filter((d) => d.id !== datasetId);
      return;
    }
    await apiRequest<void>(`/datasets/${datasetId}`, { method: 'DELETE' });
  },

  // BI & Queries
  async listQueries(workspaceId: string): Promise<AnalyticalQuery[]> {
    if (USE_DEV_FIXTURES) return DEV_QUERIES;
    const res = await apiRequest<PaginatedResponse<AnalyticalQuery>>(`/workspaces/${workspaceId}/queries`);
    return res.items;
  },

  async executeQueryPlan(datasetId: string, plan: QueryPlan): Promise<AnalyticalQuery> {
    return apiRequest<AnalyticalQuery>(`/datasets/${datasetId}/query-plan`, {
      method: 'POST',
      body: JSON.stringify(plan),
    });
  },

  async askBiQuestion(workspaceId: string, datasetId: string, question: string): Promise<AnalyticalQuery> {
    return apiRequest<AnalyticalQuery>(`/workspaces/${workspaceId}/bi/ask`, {
      method: 'POST',
      body: JSON.stringify({ dataset_id: datasetId, question }),
    });
  },

  // Forecasting
  async listForecasts(workspaceId: string): Promise<ForecastRun[]> {
    if (USE_DEV_FIXTURES) return [DEV_FORECAST];
    const res = await apiRequest<PaginatedResponse<ForecastRun>>(`/workspaces/${workspaceId}/forecasts`);
    return res.items;
  },

  async runForecast(
    datasetId: string,
    payload: { date_column: string; target_column: string; frequency: string; horizon: number }
  ): Promise<ForecastRun> {
    return apiRequest<ForecastRun>(`/datasets/${datasetId}/forecasts`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  // Agents
  async listAgentRuns(workspaceId: string): Promise<AgentRun[]> {
    if (USE_DEV_FIXTURES) return DEV_AGENT_RUNS;
    const res = await apiRequest<PaginatedResponse<AgentRun>>(`/workspaces/${workspaceId}/runs`);
    return res.items;
  },

  async startAgentRun(workspaceId: string, objective: string, datasetId: string | null): Promise<AgentRun> {
    return apiRequest<AgentRun>(`/workspaces/${workspaceId}/runs`, {
      method: 'POST',
      body: JSON.stringify({ objective, dataset_id: datasetId }),
    });
  },

  // Automation & Approvals
  async listProposals(workspaceId: string): Promise<AutomationProposal[]> {
    if (USE_DEV_FIXTURES) return fixtureProposals;
    const res = await apiRequest<PaginatedResponse<AutomationProposal>>(`/workspaces/${workspaceId}/proposals`);
    return res.items;
  },

  async approveProposal(proposalId: string, rationale: string): Promise<AutomationProposal> {
    if (USE_DEV_FIXTURES) {
      await delay(200);
      const nowIso = new Date().toISOString();
      fixtureProposals = fixtureProposals.map((p) => {
        if (p.id !== proposalId) return p;
        return {
          ...p,
          status: 'executed',
          decision: {
            id: `dec-${Date.now()}`,
            reviewer_name: DEV_USER.full_name,
            decision: 'approved',
            rationale: rationale || null,
            decided_at: nowIso,
          },
          executions: [
            {
              id: `exec-${Date.now()}`,
              idempotency_key: p.idempotency_key,
              status: 'succeeded',
              attempt_count: 1,
              max_attempts: 3,
              result_json: { fixture_preview: true, action_type: p.action_type },
              error_message: null,
              completed_at: nowIso,
            },
          ],
        };
      });
      fixtureAuditLogs = [
        {
          id: `aud-${Date.now()}`,
          actor_type: 'user',
          actor_label: DEV_USER.full_name,
          action: 'proposal.approved',
          resource_type: 'automation_proposal',
          resource_id: proposalId,
          request_id: `req_dev_${Date.now()}`,
          details_json: { decision: 'approved', rationale: rationale || null, fixture_mode: true },
          created_at: nowIso,
        },
        ...fixtureAuditLogs,
      ];
      return fixtureProposals.find((p) => p.id === proposalId)!;
    }
    return apiRequest<AutomationProposal>(`/proposals/${proposalId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ rationale }),
    });
  },

  async rejectProposal(proposalId: string, rationale: string): Promise<AutomationProposal> {
    if (USE_DEV_FIXTURES) {
      await delay(200);
      const nowIso = new Date().toISOString();
      fixtureProposals = fixtureProposals.map((p) => {
        if (p.id !== proposalId) return p;
        return {
          ...p,
          status: 'rejected',
          decision: {
            id: `dec-${Date.now()}`,
            reviewer_name: DEV_USER.full_name,
            decision: 'rejected',
            rationale,
            decided_at: nowIso,
          },
        };
      });
      fixtureAuditLogs = [
        {
          id: `aud-${Date.now()}`,
          actor_type: 'user',
          actor_label: DEV_USER.full_name,
          action: 'proposal.rejected',
          resource_type: 'automation_proposal',
          resource_id: proposalId,
          request_id: `req_dev_${Date.now()}`,
          details_json: { decision: 'rejected', rationale, fixture_mode: true },
          created_at: nowIso,
        },
        ...fixtureAuditLogs,
      ];
      return fixtureProposals.find((p) => p.id === proposalId)!;
    }
    return apiRequest<AutomationProposal>(`/proposals/${proposalId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ rationale }),
    });
  },

  // Reports
  async listReports(workspaceId: string): Promise<Report[]> {
    if (USE_DEV_FIXTURES) return fixtureReports;
    const res = await apiRequest<PaginatedResponse<Report>>(`/workspaces/${workspaceId}/reports`);
    return res.items;
  },

  async generateReport(workspaceId: string, title: string, datasetId: string | null): Promise<Report> {
    if (USE_DEV_FIXTURES) {
      await delay(250);
      const created: Report = {
        id: `rpt-local-${Date.now()}`,
        workspace_id: workspaceId,
        dataset_version_id: datasetId,
        agent_run_id: null,
        title,
        status: 'ready',
        executive_summary: 'Preview placeholder generated in dev-fixture mode. Real PDF/Excel export compiles on Phase 9 backend.',
        sections: [{ heading: 'Status', content: 'Connect FastAPI backend to compile live evidence-backed sections.' }],
        assumptions: ['Dev fixture preview only.'],
        limitations: ['Downloadable binary export requires Phase 9 backend.'],
        formats_available: [],
        created_at: new Date().toISOString(),
      };
      fixtureReports = [created, ...fixtureReports];
      return created;
    }
    return apiRequest<Report>(`/workspaces/${workspaceId}/reports`, {
      method: 'POST',
      body: JSON.stringify({ title, dataset_version_id: datasetId }),
    });
  },

  // Settings, Notifications & Audit
  async getLlmConfig(workspaceId: string): Promise<LLMConfig> {
    if (USE_DEV_FIXTURES) return fixtureLlmConfig;
    return apiRequest<LLMConfig>(`/workspaces/${workspaceId}/llm-config`);
  },

  async updateLlmConfig(
    workspaceId: string,
    payload: { provider: LLMProviderName; model_name: string; api_key?: string; temperature: number }
  ): Promise<LLMConfig> {
    if (USE_DEV_FIXTURES) {
      await delay(180);
      fixtureLlmConfig = {
        ...fixtureLlmConfig,
        provider: payload.provider,
        model_name: payload.model_name,
        temperature: payload.temperature,
        has_custom_key: payload.api_key ? true : fixtureLlmConfig.has_custom_key,
        key_hint: payload.api_key ? `...${payload.api_key.slice(-4)}` : fixtureLlmConfig.key_hint,
        updated_at: new Date().toISOString(),
      };
      return fixtureLlmConfig;
    }
    return apiRequest<LLMConfig>(`/workspaces/${workspaceId}/llm-config`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },

  async testLlmConfig(workspaceId: string): Promise<{ ok: boolean; latency_ms: number; message: string }> {
    return apiRequest<{ ok: boolean; latency_ms: number; message: string }>(`/workspaces/${workspaceId}/llm-config/test`, {
      method: 'POST',
    });
  },

  async listNotifications(workspaceId: string): Promise<NotificationItem[]> {
    if (USE_DEV_FIXTURES) return fixtureNotifications;
    const res = await apiRequest<PaginatedResponse<NotificationItem>>(`/workspaces/${workspaceId}/notifications`);
    return res.items;
  },

  async markNotificationRead(notificationId: string): Promise<void> {
    if (USE_DEV_FIXTURES) {
      fixtureNotifications = fixtureNotifications.map((n) =>
        n.id === notificationId ? { ...n, read_at: new Date().toISOString() } : n
      );
      return;
    }
    await apiRequest<void>(`/notifications/${notificationId}/read`, { method: 'POST' });
  },

  async listAuditLogs(workspaceId: string): Promise<AuditLogEntry[]> {
    if (USE_DEV_FIXTURES) return fixtureAuditLogs;
    const res = await apiRequest<PaginatedResponse<AuditLogEntry>>(`/workspaces/${workspaceId}/audit-logs`);
    return res.items;
  },
};
