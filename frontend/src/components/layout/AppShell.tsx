import { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  CheckSquare,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Database,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings,
  Sparkles,
  TrendingUp,
  Workflow,
  X,
  AlertTriangle,
} from 'lucide-react';
import { USE_DEV_FIXTURES } from '@/api/client';
import { nexoraApi } from '@/api/nexoraApi';
import { useAppContext } from '@/context/AppContext';
import { cn, formatRelativeTime } from '@/lib/utils';

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/ai-workspace', label: 'AI Workspace', icon: Sparkles },
  { to: '/datasets', label: 'Datasets', icon: Database },
  { to: '/analytics', label: 'Analytics & BI', icon: BarChart3 },
  { to: '/forecasting', label: 'Forecasting', icon: TrendingUp },
  { to: '/agents', label: 'AI Agents', icon: Bot },
  { to: '/automation', label: 'Automation', icon: Workflow },
  { to: '/approvals', label: 'Approvals', icon: CheckSquare, badgeKey: 'approvals' as const },
  { to: '/reports', label: 'Reports', icon: FileText },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function AppShell() {
  const { user, workspaces, activeWorkspace, llmConfig, setActiveWorkspaceId, signOut } = useAppContext();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const navigate = useNavigate();

  const { data: proposals = [] } = useQuery({
    queryKey: ['proposals', activeWorkspace?.id],
    queryFn: () => nexoraApi.listProposals(activeWorkspace!.id),
    enabled: !!activeWorkspace,
  });

  const { data: notifications = [] } = useQuery({
    queryKey: ['notifications', activeWorkspace?.id],
    queryFn: () => nexoraApi.listNotifications(activeWorkspace!.id),
    enabled: !!activeWorkspace,
  });

  const pendingApprovals = proposals.filter((p) => p.status === 'pending_approval').length;
  const unreadNotifs = notifications.filter((n) => !n.read_at).length;

  const handleLogout = async () => {
    await signOut();
    navigate('/login');
  };

  const SidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex h-[60px] items-center justify-between border-b border-borderSubtle px-4">
        <NavLink to="/dashboard" className="flex items-center gap-2.5 overflow-hidden">
          <div className="accent-gradient flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-white shadow-sm">
            <Activity className="h-4 w-4" />
          </div>
          {!collapsed && (
            <div className="truncate">
              <div className="text-sm font-bold tracking-tight text-textPrimary">Nexora AI</div>
              <div className="text-[10px] font-medium uppercase tracking-widest text-accentViolet">BI &amp; Automation</div>
            </div>
          )}
        </NavLink>
        <button
          onClick={() => setMobileOpen(false)}
          className="rounded-lg p-1 text-textMuted hover:bg-elevated lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const badge = item.badgeKey === 'approvals' ? pendingApprovals : 0;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                cn(
                  'group flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition',
                  isActive
                    ? 'bg-blue-500/15 text-blue-300 ring-1 ring-blue-500/30'
                    : 'text-textSecondary hover:bg-elevated hover:text-textPrimary'
                )
              }
              title={collapsed ? item.label : undefined}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!collapsed && <span className="flex-1 truncate">{item.label}</span>}
              {!collapsed && badge > 0 && (
                <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-[10px] font-bold text-amber-300">
                  {badge}
                </span>
              )}
            </NavLink>
          );
        })}
      </nav>

      <div className="border-t border-borderSubtle p-3">
        <button
          onClick={() => setCollapsed((v) => !v)}
          className="hidden w-full items-center justify-center gap-2 rounded-lg px-2 py-1.5 text-xs text-textMuted transition hover:bg-elevated hover:text-textPrimary lg:flex"
          aria-label="Toggle sidebar"
        >
          {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          {!collapsed && <span>Collapse</span>}
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-canvas text-textPrimary">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          'hidden shrink-0 border-r border-borderSubtle bg-surface transition-all duration-200 lg:block',
          collapsed ? 'w-[68px]' : 'w-[240px]'
        )}
      >
        <div className="sticky top-0 h-screen">{SidebarContent}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/70" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-[250px] border-r border-borderSubtle bg-surface">{SidebarContent}</aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {USE_DEV_FIXTURES && (
          <div className="flex items-center justify-center gap-2 border-b border-amber-500/30 bg-amber-500/10 px-4 py-1.5 text-[11px] font-medium text-amber-200">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-400" />
            <span>DEV FIXTURE DATA — Not connected to live FastAPI backend (set VITE_USE_DEV_FIXTURES=false for production)</span>
          </div>
        )}

        {/* Header */}
        <header className="sticky top-0 z-30 flex h-[60px] items-center justify-between gap-3 border-b border-borderSubtle bg-surface/95 px-4 backdrop-blur lg:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="rounded-lg p-2 text-textSecondary hover:bg-elevated lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>

            <div className="relative">
              <select
                value={activeWorkspace?.id ?? ''}
                onChange={(e) => setActiveWorkspaceId(e.target.value)}
                aria-label="Select workspace"
                className="appearance-none rounded-lg border border-borderSubtle bg-elevated py-1.5 pl-3 pr-8 text-xs font-medium text-textPrimary focus:border-accentBlue focus:outline-none"
              >
                {workspaces.length === 0 && <option value="">No workspaces</option>}
                {workspaces.map((ws) => (
                  <option key={ws.id} value={ws.id}>
                    {ws.name}
                  </option>
                ))}
              </select>
              <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-textMuted" />
            </div>

            {llmConfig && (
              <div className="hidden items-center gap-1.5 rounded-full border border-violet-500/30 bg-violet-500/10 px-2.5 py-1 text-[11px] font-medium text-violet-200 sm:inline-flex">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                <span className="capitalize">{llmConfig.provider}</span>
                <span className="text-violet-300/70">·</span>
                <span className="font-mono text-[10px]">{llmConfig.model_name}</span>
              </div>
            )}
          </div>

          <div className="flex items-center gap-2">
            <NavLink
              to="/approvals"
              className="hidden items-center gap-1.5 rounded-lg border border-borderSubtle bg-elevated px-2.5 py-1.5 text-xs text-textSecondary hover:text-textPrimary md:inline-flex"
            >
              <CheckSquare className="h-3.5 w-3.5 text-amber-400" />
              <span>{pendingApprovals} pending</span>
            </NavLink>

            <div className="relative">
              <button
                onClick={() => setNotifOpen((v) => !v)}
                className="relative rounded-lg p-2 text-textSecondary hover:bg-elevated hover:text-textPrimary"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadNotifs > 0 && (
                  <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-accentBlue" />
                )}
              </button>
              {notifOpen && (
                <div className="card-elevated absolute right-0 mt-2 w-80 p-3 shadow-glow">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-semibold text-textPrimary">Notifications</span>
                    <button onClick={() => setNotifOpen(false)} className="text-[11px] text-textMuted hover:text-textPrimary">
                      Close
                    </button>
                  </div>
                  <div className="space-y-2">
                    {notifications.length === 0 ? (
                      <p className="py-4 text-center text-xs text-textMuted">No notifications yet.</p>
                    ) : (
                      notifications.map((n) => (
                        <div key={n.id} className="rounded-lg border border-borderSubtle bg-surface p-2.5 text-xs">
                          <div className="font-medium text-textPrimary">{n.title}</div>
                          <p className="mt-0.5 text-textSecondary">{n.body}</p>
                          <div className="mt-1 text-[10px] text-textMuted">{formatRelativeTime(n.created_at)}</div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            <div className="hidden h-6 w-px bg-borderSubtle sm:block" />

            <div className="hidden items-center gap-2 sm:flex">
              <div className="accent-gradient flex h-7 w-7 items-center justify-center rounded-full text-xs font-bold text-white">
                {user?.full_name?.slice(0, 1).toUpperCase() ?? 'N'}
              </div>
              <div className="max-w-[140px] truncate text-xs font-medium text-textPrimary">{user?.full_name ?? 'User'}</div>
            </div>

            <button
              onClick={() => void handleLogout()}
              className="rounded-lg p-2 text-textSecondary hover:bg-elevated hover:text-red-300"
              aria-label="Sign out"
              title="Sign out"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </header>

        {/* Main Content */}
        <main className="mx-auto w-full max-w-[1440px] flex-1 p-4 lg:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
