import React from 'react';
import { AlertTriangle, CheckCircle2, Info, Inbox, Loader2, RefreshCw, XCircle } from 'lucide-react';
import { cn } from '@/lib/utils';

export function Button({
  variant = 'primary',
  size = 'md',
  loading = false,
  className,
  children,
  disabled,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'success';
  size?: 'sm' | 'md' | 'lg';
  loading?: boolean;
}) {
  const variants = {
    primary: 'accent-gradient text-white hover:opacity-95 shadow-sm',
    secondary: 'bg-elevated border border-borderStrong text-textPrimary hover:bg-[#1a243b]',
    ghost: 'text-textSecondary hover:text-textPrimary hover:bg-elevated/70',
    danger: 'bg-red-500/15 border border-red-500/40 text-red-300 hover:bg-red-500/25',
    success: 'bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 hover:bg-emerald-500/25',
  };
  const sizes = {
    sm: 'px-3 py-1.5 text-xs gap-1.5',
    md: 'px-4 py-2 text-sm gap-2',
    lg: 'px-5 py-2.5 text-sm gap-2',
  };
  return (
    <button
      disabled={disabled || loading}
      className={cn(
        'inline-flex items-center justify-center rounded-lg font-medium transition focus:outline-none focus:ring-2 focus:ring-blue-500/60 disabled:opacity-50 disabled:cursor-not-allowed',
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    >
      {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
      {children}
    </button>
  );
}

export function Badge({
  tone = 'neutral',
  className,
  children,
}: {
  tone?: 'neutral' | 'blue' | 'violet' | 'success' | 'warning' | 'danger' | 'info';
  className?: string;
  children: React.ReactNode;
}) {
  const tones = {
    neutral: 'bg-slate-800/80 text-slate-300 border-slate-700',
    blue: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
    violet: 'bg-violet-500/15 text-violet-300 border-violet-500/30',
    success: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    warning: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    danger: 'bg-red-500/15 text-red-300 border-red-500/30',
    info: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
  };
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide',
        tones[tone],
        className
      )}
    >
      {children}
    </span>
  );
}

export function RiskBadge({ risk }: { risk: 'low' | 'medium' | 'high' | 'critical' }) {
  const config = {
    low: { tone: 'success' as const, label: 'Low Risk', Icon: CheckCircle2 },
    medium: { tone: 'warning' as const, label: 'Medium Risk', Icon: AlertTriangle },
    high: { tone: 'danger' as const, label: 'High Risk', Icon: XCircle },
    critical: { tone: 'danger' as const, label: 'Critical Risk', Icon: XCircle },
  }[risk];
  return (
    <Badge tone={config.tone}>
      <config.Icon className="h-3 w-3" />
      {config.label}
    </Badge>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const normalized = status.toLowerCase();
  let tone: 'neutral' | 'blue' | 'violet' | 'success' | 'warning' | 'danger' | 'info' = 'neutral';
  if (['ready', 'completed', 'approved', 'executed', 'succeeded'].includes(normalized)) tone = 'success';
  else if (['pending_approval', 'awaiting_approval', 'warning', 'insufficient_data'].includes(normalized)) tone = 'warning';
  else if (['rejected', 'failed', 'error', 'expired', 'deleted'].includes(normalized)) tone = 'danger';
  else if (['running', 'executing', 'generating', 'uploading', 'queued'].includes(normalized)) tone = 'info';

  return <Badge tone={tone}>{status.replace(/_/g, ' ')}</Badge>;
}

export function Card({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cn('card-surface p-5', className)}>{children}</div>;
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-textPrimary">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-textSecondary">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function SkeletonCard({ className }: { className?: string }) {
  return (
    <div className={cn('card-surface animate-pulse p-5', className)}>
      <div className="h-3 w-24 rounded bg-elevated" />
      <div className="mt-4 h-7 w-32 rounded bg-elevated" />
      <div className="mt-3 h-3 w-40 rounded bg-elevated" />
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
  icon: Icon = Inbox,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
  icon?: React.ComponentType<{ className?: string }>;
}) {
  return (
    <div className="card-surface flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-borderSubtle bg-elevated text-accentBlue">
        <Icon className="h-6 w-6" />
      </div>
      <h3 className="mt-4 text-base font-semibold text-textPrimary">{title}</h3>
      <p className="mt-1.5 max-w-md text-sm text-textSecondary">{description}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ErrorBanner({
  message,
  requestId,
  onRetry,
}: {
  message: string;
  requestId?: string;
  onRetry?: () => void;
}) {
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-red-500/35 bg-red-500/10 p-4 text-sm text-red-200 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-start gap-2.5">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
        <div>
          <p className="font-medium">{message}</p>
          {requestId && requestId !== 'n/a' && (
            <p className="mt-0.5 font-mono text-xs text-red-300/80">Request ID: {requestId}</p>
          )}
        </div>
      </div>
      {onRetry && (
        <Button variant="danger" size="sm" onClick={onRetry}>
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </Button>
      )}
    </div>
  );
}

export function InfoBanner({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div
      className={cn(
        'flex items-start gap-2.5 rounded-xl border border-sky-500/30 bg-sky-500/10 px-4 py-3 text-xs text-sky-200',
        className
      )}
    >
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
      <div>{children}</div>
    </div>
  );
}

export function Modal({
  open,
  title,
  description,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  description?: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm" role="dialog" aria-modal="true">
      <div className="card-elevated w-full max-w-lg p-6 shadow-glow">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold text-textPrimary">{title}</h2>
            {description && <p className="mt-1 text-sm text-textSecondary">{description}</p>}
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1 text-textMuted hover:bg-surface hover:text-textPrimary"
            aria-label="Close modal"
          >
            <XCircle className="h-5 w-5" />
          </button>
        </div>
        <div className="mt-5">{children}</div>
      </div>
    </div>
  );
}
