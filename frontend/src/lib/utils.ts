export function cn(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(' ');
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatNumber(value: number, decimals = 0): string {
  return new Intl.NumberFormat('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(value);
}

export function formatCurrency(value: number, compact = false): string {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    notation: compact ? 'compact' : 'standard',
    maximumFractionDigits: compact ? 1 : 0,
  }).format(value);
}

export function formatRelativeTime(iso: string): string {
  const diffMs = Date.now() - new Date(iso).getTime();
  const absMins = Math.round(Math.abs(diffMs) / 60000);
  if (absMins < 1) return diffMs >= 0 ? 'just now' : 'in <1m';
  if (absMins < 60) return diffMs >= 0 ? `${absMins}m ago` : `in ${absMins}m`;
  const absHrs = Math.round(absMins / 60);
  if (absHrs < 24) return diffMs >= 0 ? `${absHrs}h ago` : `in ${absHrs}h`;
  const absDays = Math.round(absHrs / 24);
  return diffMs >= 0 ? `${absDays}d ago` : `in ${absDays}d`;
}

export function formatDateShort(iso: string): string {
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(new Date(iso));
}

export const AGENT_LABELS: Record<string, { label: string; short: string; description: string }> = {
  orchestrator: {
    label: 'Orchestrator Agent',
    short: 'Orchestrator',
    description: 'Decomposes business objectives, selects specialist agents, and enforces evidence checks.',
  },
  data_analyst: {
    label: 'Data Analyst Agent',
    short: 'Data Analyst',
    description: 'Interprets deterministic profiles, missingness, duplicates, outliers, and data readiness.',
  },
  bi_analyst: {
    label: 'BI Analyst Agent',
    short: 'BI Analyst',
    description: 'Builds validated QueryPlans to compute KPIs, period variance, and chart specifications.',
  },
  forecasting: {
    label: 'Forecasting Agent',
    short: 'Forecasting',
    description: 'Validates time series, benchmarks ARIMA/ETS against baselines, and computes intervals.',
  },
  business_research: {
    label: 'Business Research Agent',
    short: 'Research',
    description: 'Queries approved search adapters and separates verified cited sources from hypotheses.',
  },
  automation: {
    label: 'Automation Agent',
    short: 'Automation',
    description: 'Translates insights into allowlisted, risk-classified proposals awaiting human approval.',
  },
  reporting: {
    label: 'Reporting Agent',
    short: 'Reporting',
    description: 'Compiles management-ready PDF and Excel reports linked to exact evidence IDs.',
  },
};

export const ALLOWLISTED_ACTIONS = [
  {
    action_type: 'internal.create_notification',
    risk_floor: 'low' as const,
    description: 'Creates an in-app alert or executive notification inside the workspace.',
  },
  {
    action_type: 'internal.generate_report',
    risk_floor: 'low' as const,
    description: 'Compiles a reproducible PDF or Excel executive report from verified run artifacts.',
  },
  {
    action_type: 'internal.flag_dataset_issue',
    risk_floor: 'medium' as const,
    description: 'Attaches a structured data quality remediation flag to a dataset column/version.',
  },
];
