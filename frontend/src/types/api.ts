export type WorkspaceRole = 'owner' | 'editor' | 'approver' | 'viewer';
export type LLMProviderName = 'openai' | 'gemini' | 'anthropic';
export type RiskLevel = 'low' | 'medium' | 'high' | 'critical';
export type AgentSlug =
  | 'orchestrator'
  | 'data_analyst'
  | 'bi_analyst'
  | 'forecasting'
  | 'business_research'
  | 'automation'
  | 'reporting';

export type ProposalStatus =
  | 'pending_approval'
  | 'approved'
  | 'rejected'
  | 'expired'
  | 'executing'
  | 'executed'
  | 'failed';

export type AgentRunStatus =
  | 'queued'
  | 'running'
  | 'awaiting_approval'
  | 'completed'
  | 'failed'
  | 'cancelled';

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
  };
  request_id: string;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

export interface AuthResponse {
  user: User;
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
}

export interface Workspace {
  id: string;
  name: string;
  slug: string;
  industry: string | null;
  description: string | null;
  role: WorkspaceRole;
  created_at: string;
  updated_at: string;
}

export interface WorkspaceMember {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: WorkspaceRole;
  created_at: string;
}

export interface LLMConfig {
  provider: LLMProviderName;
  model_name: string;
  key_hint: string | null;
  has_custom_key: boolean;
  temperature: number;
  max_tokens: number;
  timeout_seconds: number;
  available_providers: {
    provider: LLMProviderName;
    models: string[];
    server_key_configured: boolean;
  }[];
  updated_at: string;
}

export interface Dataset {
  id: string;
  workspace_id: string;
  name: string;
  description: string | null;
  status: 'uploading' | 'ready' | 'error' | 'deleted';
  current_version_id: string | null;
  version_number: number;
  original_filename: string;
  file_format: 'csv' | 'xlsx';
  file_size_bytes: number;
  row_count: number;
  column_count: number;
  quality_score: number | null;
  created_at: string;
  updated_at: string;
}

export interface ColumnProfile {
  name: string;
  inferred_type: 'numeric' | 'categorical' | 'datetime' | 'boolean' | 'text';
  missing_count: number;
  missing_pct: number;
  unique_count: number;
  outlier_count: number;
  mean?: number | null;
  median?: number | null;
  std?: number | null;
  min?: number | string | null;
  max?: number | string | null;
  p25?: number | null;
  p75?: number | null;
  top_values?: { value: string; count: number; pct: number }[];
}

export interface DatasetProfile {
  id: string;
  dataset_version_id: string;
  quality_score: number;
  row_count: number;
  column_count: number;
  duplicate_row_count: number;
  missing_cell_ratio: number;
  date_columns: { column: string; min: string; max: string; frequency: string }[];
  columns: ColumnProfile[];
  correlations: {
    columns: string[];
    matrix: number[][];
  };
  warnings: { severity: 'info' | 'warning' | 'critical'; column?: string; message: string }[];
  profile_duration_ms: number;
  created_at: string;
}

export interface DatasetPreview {
  columns: string[];
  rows: Record<string, string | number | boolean | null>[];
  total_rows: number;
  limit: number;
  offset: number;
}

export interface KpiMetric {
  id: string;
  label: string;
  value: string;
  numeric_value: number;
  delta_pct: number | null;
  delta_label: string;
  trend: 'up' | 'down' | 'neutral';
  sparkline: { label: string; value: number }[];
  analytical_query_id: string | null;
}

export interface ChartSpec {
  type: 'bar' | 'line' | 'area' | 'scatter' | 'forecast_interval';
  title: string;
  subtitle?: string;
  x_key: string;
  series: {
    key: string;
    label: string;
    color?: string;
    dashed?: boolean;
  }[];
  data: Record<string, string | number | null>[];
}

export interface QueryPlan {
  dataset_version_id: string;
  metrics: {
    column: string;
    agg: 'sum' | 'mean' | 'median' | 'min' | 'max' | 'count' | 'nunique' | 'std';
    alias: string;
  }[];
  group_by: string[];
  filters: {
    column: string;
    op: 'eq' | 'neq' | 'gt' | 'gte' | 'lt' | 'lte' | 'in' | 'contains' | 'is_null' | 'not_null';
    value?: string | number | null;
  }[];
  order_by: { field: string; direction: 'asc' | 'desc' }[];
  limit: number;
  chart_hint?: 'bar' | 'line' | 'area' | 'scatter';
}

export interface AnalyticalQuery {
  id: string;
  dataset_version_id: string;
  question: string | null;
  answer_summary?: string;
  query_plan: QueryPlan;
  rows: Record<string, string | number | null>[];
  chart_spec: ChartSpec | null;
  row_count_returned: number;
  execution_ms: number;
  created_at: string;
}

export interface ForecastRun {
  id: string;
  dataset_version_id: string;
  date_column: string;
  target_column: string;
  frequency: 'D' | 'W' | 'M' | 'Q' | 'Y';
  horizon: number;
  selected_model: 'naive' | 'seasonal_naive' | 'ets' | 'arima';
  status: 'completed' | 'insufficient_data' | 'failed';
  metrics: {
    mae: number | null;
    rmse: number | null;
    mape: number | null;
    baseline_mae?: number | null;
    baseline_rmse?: number | null;
    baseline_model?: string;
  };
  series: {
    date: string;
    actual?: number | null;
    forecast?: number | null;
    ci_80_low?: number | null;
    ci_80_high?: number | null;
    ci_95_low?: number | null;
    ci_95_high?: number | null;
  }[];
  assumptions: string[];
  limitations: string[];
  created_at: string;
}

export interface AgentStep {
  id: string;
  agent_run_id: string;
  agent_name: AgentSlug;
  step_order: number;
  status: 'running' | 'completed' | 'failed' | 'skipped';
  input_json: Record<string, unknown>;
  output_json: Record<string, unknown> | null;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number | null;
  error_detail: string | null;
  started_at: string;
  completed_at: string | null;
}

export interface AgentRun {
  id: string;
  workspace_id: string;
  dataset_version_id: string | null;
  objective: string;
  status: AgentRunStatus;
  provider_used: LLMProviderName | null;
  model_used: string | null;
  selected_agents: AgentSlug[];
  final_summary: string | null;
  key_findings: { text: string; evidence_id: string; evidence_type: 'query' | 'forecast' | 'research' }[];
  chart_spec: ChartSpec | null;
  total_input_tokens: number;
  total_output_tokens: number;
  estimated_cost_usd: number;
  steps: AgentStep[];
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface ApprovalDecision {
  id: string;
  reviewer_name: string;
  decision: 'approved' | 'rejected';
  rationale: string | null;
  decided_at: string;
}

export interface ActionExecution {
  id: string;
  idempotency_key: string;
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'skipped';
  attempt_count: number;
  max_attempts: number;
  result_json: Record<string, unknown> | null;
  error_message: string | null;
  completed_at: string | null;
}

export interface AutomationProposal {
  id: string;
  workspace_id: string;
  agent_run_id: string | null;
  title: string;
  action_type: 'internal.create_notification' | 'internal.generate_report' | 'internal.flag_dataset_issue';
  payload_json: Record<string, unknown>;
  business_reason: string;
  expected_outcome: string;
  required_permission: WorkspaceRole;
  risk_level: RiskLevel;
  status: ProposalStatus;
  expires_at: string;
  idempotency_key: string;
  decision: ApprovalDecision | null;
  executions: ActionExecution[];
  created_at: string;
}

export interface Report {
  id: string;
  workspace_id: string;
  dataset_version_id: string | null;
  agent_run_id: string | null;
  title: string;
  status: 'generating' | 'ready' | 'failed';
  executive_summary: string;
  sections: { heading: string; content: string; evidence_ids?: string[] }[];
  assumptions: string[];
  limitations: string[];
  formats_available: ('pdf' | 'xlsx')[];
  created_at: string;
}

export interface NotificationItem {
  id: string;
  severity: 'info' | 'warning' | 'critical';
  title: string;
  body: string;
  read_at: string | null;
  created_at: string;
}

export interface AuditLogEntry {
  id: string;
  actor_type: 'user' | 'agent' | 'system';
  actor_label: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  request_id: string | null;
  details_json: Record<string, unknown>;
  created_at: string;
}
