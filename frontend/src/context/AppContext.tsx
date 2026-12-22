import React, { createContext, useContext, useEffect, useState } from 'react';
import { USE_DEV_FIXTURES } from '@/api/client';
import { nexoraApi } from '@/api/nexoraApi';
import type { LLMConfig, User, Workspace } from '@/types/api';

interface AppContextValue {
  user: User | null;
  workspaces: Workspace[];
  activeWorkspace: Workspace | null;
  llmConfig: LLMConfig | null;
  authLoading: boolean;
  setActiveWorkspaceId: (id: string) => void;
  setSessionUser: (user: User | null) => void;
  refreshWorkspaceContext: () => Promise<void>;
  signOut: () => Promise<void>;
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string>('');
  const [llmConfig, setLlmConfig] = useState<LLMConfig | null>(null);
  const [authLoading, setAuthLoading] = useState<boolean>(true);

  const loadWorkspaces = async () => {
    const wsList = await nexoraApi.listWorkspaces();
    setWorkspaces(wsList);
    const chosen = wsList.find((w) => w.id === activeWorkspaceId) ?? wsList[0] ?? null;
    if (chosen) {
      setActiveWorkspaceId(chosen.id);
      try {
        const cfg = await nexoraApi.getLlmConfig(chosen.id);
        setLlmConfig(cfg);
      } catch {
        setLlmConfig(null);
      }
    }
  };

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        if (USE_DEV_FIXTURES) {
          const me = await nexoraApi.me();
          if (!active) return;
          setUser(me);
          await loadWorkspaces();
        }
      } catch {
        if (active) setUser(null);
      } finally {
        if (active) setAuthLoading(false);
      }
    })();
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const activeWorkspace = workspaces.find((w) => w.id === activeWorkspaceId) ?? workspaces[0] ?? null;

  useEffect(() => {
    if (!user || !activeWorkspace) return;
    nexoraApi
      .getLlmConfig(activeWorkspace.id)
      .then(setLlmConfig)
      .catch(() => setLlmConfig(null));
  }, [user, activeWorkspace?.id]);

  const signOut = async () => {
    await nexoraApi.logout().catch(() => undefined);
    setUser(null);
    setWorkspaces([]);
    setActiveWorkspaceId('');
    setLlmConfig(null);
  };

  return (
    <AppContext.Provider
      value={{
        user,
        workspaces,
        activeWorkspace,
        llmConfig,
        authLoading,
        setActiveWorkspaceId,
        setSessionUser: (nextUser) => {
          setUser(nextUser);
          if (nextUser) {
            void loadWorkspaces().catch(() => undefined);
          }
        },
        refreshWorkspaceContext: loadWorkspaces,
        signOut,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useAppContext(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useAppContext must be used inside AppProvider');
  return ctx;
}
