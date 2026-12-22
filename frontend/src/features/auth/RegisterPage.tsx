import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Activity, UserPlus } from 'lucide-react';
import { nexoraApi } from '@/api/nexoraApi';
import { Button, ErrorBanner } from '@/components/ui/Primitives';
import { useAppContext } from '@/context/AppContext';

export function RegisterPage() {
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { setSessionUser } = useAppContext();
  const navigate = useNavigate();

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (password.length < 10) {
      setError('Password must be at least 10 characters long.');
      return;
    }
    setLoading(true);
    try {
      const res = await nexoraApi.register(fullName.trim(), email.trim(), password);
      setSessionUser(res.user);
      navigate('/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to register account');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas p-6">
      <div className="card-surface w-full max-w-md p-8">
        <div className="mb-6 flex items-center gap-2.5">
          <div className="accent-gradient flex h-9 w-9 items-center justify-center rounded-xl text-white">
            <Activity className="h-4 w-4" />
          </div>
          <div>
            <div className="text-base font-bold text-textPrimary">Nexora AI</div>
            <div className="text-[11px] text-textMuted">Create your workspace account</div>
          </div>
        </div>

        <h1 className="text-2xl font-semibold text-textPrimary">Create account</h1>
        <p className="mt-1 text-sm text-textSecondary">Start analyzing your business data with verifiable AI.</p>

        {error && <div className="mt-4"><ErrorBanner message={error} /></div>}

        <form onSubmit={(e) => void onSubmit(e)} className="mt-5 space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-textSecondary" htmlFor="reg-name">
              Full Name
            </label>
            <input
              id="reg-name"
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Alex Morgan"
              className="w-full rounded-lg border border-borderSubtle bg-elevated px-3.5 py-2.5 text-sm text-textPrimary placeholder:text-textMuted focus:border-accentBlue focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-textSecondary" htmlFor="reg-email">
              Work Email
            </label>
            <input
              id="reg-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@company.com"
              className="w-full rounded-lg border border-borderSubtle bg-elevated px-3.5 py-2.5 text-sm text-textPrimary placeholder:text-textMuted focus:border-accentBlue focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-textSecondary" htmlFor="reg-password">
              Password (min. 10 characters)
            </label>
            <input
              id="reg-password"
              type="password"
              required
              minLength={10}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Create a strong password"
              className="w-full rounded-lg border border-borderSubtle bg-elevated px-3.5 py-2.5 text-sm text-textPrimary placeholder:text-textMuted focus:border-accentBlue focus:outline-none"
            />
            <p className="mt-1 text-[11px] text-textMuted">Hashed with Argon2id on the FastAPI backend. Never stored in plaintext.</p>
          </div>

          <Button type="submit" loading={loading} className="w-full py-2.5">
            <UserPlus className="h-4 w-4" />
            Create account
          </Button>
        </form>

        <p className="mt-6 text-center text-sm text-textSecondary">
          Already have an account?{' '}
          <Link to="/login" className="font-medium text-accentBlue hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
