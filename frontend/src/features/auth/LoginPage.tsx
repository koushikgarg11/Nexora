import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Activity, Bot, Lock, ShieldCheck, TrendingUp } from 'lucide-react';
import { USE_DEV_FIXTURES } from '@/api/client';
import { nexoraApi } from '@/api/nexoraApi';
import { Button, ErrorBanner, InfoBanner } from '@/components/ui/Primitives';
import { useAppContext } from '@/context/AppContext';

export function LoginPage() {
  const [email, setEmail] = useState(USE_DEV_FIXTURES ? 'alex.morgan@nexora-demo.local' : '');
  const [password, setPassword] = useState(USE_DEV_FIXTURES ? 'dev-preview-only' : '');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { setSessionUser } = useAppContext();
  const navigate = useNavigate();

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await nexoraApi.login(email.trim(), password);
      setSessionUser(res.user);
      navigate('/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid min-h-screen bg-canvas lg:grid-cols-2">
      <div className="hidden flex-col justify-between border-r border-borderSubtle bg-surface p-12 lg:flex">
        <div className="flex items-center gap-3">
          <div className="accent-gradient flex h-10 w-10 items-center justify-center rounded-xl text-white">
            <Activity className="h-5 w-5" />
          </div>
          <div>
            <div className="text-lg font-bold tracking-tight text-textPrimary">Nexora AI</div>
            <div className="text-xs font-medium uppercase tracking-widest text-accentViolet">Enterprise Command Center</div>
          </div>
        </div>

        <div className="max-w-md space-y-6">
          <h1 className="text-3xl font-semibold leading-tight text-textPrimary">
            Autonomous business intelligence with human-approved control.
          </h1>
          <p className="text-sm leading-relaxed text-textSecondary">
            Upload real CSV or Excel datasets, run deterministic profiling and forecasting, coordinate 7 specialist LangGraph agents, and approve every action before execution.
          </p>
          <div className="space-y-3 pt-2">
            {[
              { icon: Bot, text: '7 specialist agents with strict JSON outputs & citations' },
              { icon: TrendingUp, text: 'Validated ARIMA/ETS forecasting & safe QueryPlans' },
              { icon: ShieldCheck, text: 'Mandatory human approval & immutable audit logs' },
            ].map(({ icon: Icon, text }) => (
              <div key={text} className="flex items-center gap-3 text-sm text-textSecondary">
                <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-borderSubtle bg-elevated text-accentBlue">
                  <Icon className="h-3.5 w-3.5" />
                </span>
                <span>{text}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="text-xs text-textMuted">Nexora AI · Phase 2 Enterprise Frontend</div>
      </div>

      <div className="flex items-center justify-center p-6 lg:p-12">
        <div className="card-surface w-full max-w-md p-8">
          <div className="mb-6">
            <div className="mb-4 flex items-center gap-2 lg:hidden">
              <div className="accent-gradient flex h-8 w-8 items-center justify-center rounded-lg text-white">
                <Activity className="h-4 w-4" />
              </div>
              <span className="text-base font-bold text-textPrimary">Nexora AI</span>
            </div>
            <h2 className="text-2xl font-semibold text-textPrimary">Sign in</h2>
            <p className="mt-1 text-sm text-textSecondary">Access your isolated business intelligence workspace.</p>
          </div>

          {USE_DEV_FIXTURES && (
            <InfoBanner className="mb-4">
              Dev-fixture mode is active. Sign in previews the UI shell with labeled sample fixtures (no live backend auth yet).
            </InfoBanner>
          )}

          {error && <div className="mb-4"><ErrorBanner message={error} /></div>}

          <form onSubmit={(e) => void onSubmit(e)} className="space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-textSecondary" htmlFor="login-email">
                Work Email
              </label>
              <input
                id="login-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                className="w-full rounded-lg border border-borderSubtle bg-elevated px-3.5 py-2.5 text-sm text-textPrimary placeholder:text-textMuted focus:border-accentBlue focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-textSecondary" htmlFor="login-password">
                Password
              </label>
              <input
                id="login-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••"
                className="w-full rounded-lg border border-borderSubtle bg-elevated px-3.5 py-2.5 text-sm text-textPrimary placeholder:text-textMuted focus:border-accentBlue focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              />
            </div>

            <Button type="submit" loading={loading} className="w-full py-2.5">
              <Lock className="h-4 w-4" />
              Sign in to Workspace
            </Button>
          </form>

          <p className="mt-6 text-center text-sm text-textSecondary">
            New to Nexora AI?{' '}
            <Link to="/register" className="font-medium text-accentBlue hover:underline">
              Create an account
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
