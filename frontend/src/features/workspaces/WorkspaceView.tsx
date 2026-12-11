/**
 * WorkspaceView — main workspace management view.
 *
 * Renders the workspace sidebar (list of workspaces with CRUD)
 * and the main workspace editor area.
 */

import { useEffect, useState, useCallback } from 'react';
import { WorkspaceSidebar } from './WorkspaceSidebar';
import { WorkspaceEditor } from './WorkspaceEditor';
import {
  fetchWorkspaces,
  fetchWorkspace,
  createWorkspace,
  updateWorkspace,
  deleteWorkspace,
} from '../../api/client';
import type {
  Workspace,
  WorkspaceLayout,
  VisualizationConfig,
  Panel,
} from '../../api/client';
import type { OverlaySeries } from '../../visualizations/TimeSeriesChart/types';
import { DEFAULT_PANEL_COLORS } from './utils';
import { WORKSPACE_LOCAL_STORAGE_KEY } from './constants';

// ── Types ─────────────────────────────────────────────────────────────────────

interface WorkspaceState {
  workspace: Workspace | null;
  isEditing: boolean;
}

// ── Helpers ──

function getStoredWorkspaceId(): string | null {
  try {
    const raw = localStorage.getItem(WORKSPACE_LOCAL_STORAGE_KEY);
    return raw ?? null;
  } catch {
    return null;
  }
}

function storeWorkspaceId(wsId: string): void {
  try {
    localStorage.setItem(WORKSPACE_LOCAL_STORAGE_KEY, wsId);
  } catch {
    // localStorage unavailable
  }
}

// ── Component ──────────────────────────────────────────────────────────────────

export function WorkspaceView() {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [current, setCurrent] = useState<WorkspaceState>({
    workspace: null,
    isEditing: false,
  });
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // ── Load workspaces ──
  const loadWorkspaces = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const resp = await fetchWorkspaces({ limit: 1000 });
      setWorkspaces(resp.workspaces);

      // Restore previously active workspace from local storage
      const storedId = getStoredWorkspaceId();
      if (storedId && resp.workspaces.some((w) => w.id === storedId)) {
        // Will be loaded by useEffect below
      } else if (resp.workspaces.length > 0) {
        // Select first workspace if none was stored
        storeWorkspaceId(resp.workspaces[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load workspaces');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadWorkspaces();
  }, [loadWorkspaces]);

  // ── Load active workspace ──
  useEffect(() => {
    const storedId = getStoredWorkspaceId();
    if (storedId && workspaces.length > 0) {
      const ws = workspaces.find((w) => w.id === storedId);
      if (ws) {
        setCurrent({ workspace: ws, isEditing: true });
      }
    }
  }, [workspaces]);

  // ── CRUD handlers ──

  const handleCreate = useCallback(async () => {
    const layout: WorkspaceLayout = {
      schema_version: 1,
      type: 'stack',
      columns: 1,
      panels: [],
    };
    const newWs = await createWorkspace('Untitled Workspace', layout);
    setWorkspaces((prev) => [...prev, newWs]);
    storeWorkspaceId(newWs.id);
    setCurrent({ workspace: newWs, isEditing: true });
    // Persist to backend
    await persistToLocalStorage(newWs);
  }, []);

  const handleSelect = useCallback(async (ws: Workspace) => {
    // Fetch full workspace data from backend
    const fullWs = await fetchWorkspace(ws.id);
    setCurrent({ workspace: fullWs, isEditing: true });
    storeWorkspaceId(fullWs.id);
  }, []);

  const handleRename = useCallback(async (wsId: string, name: string) => {
    const updated = await updateWorkspace(wsId, { name });
    setWorkspaces((prev) =>
      prev.map((w) => (w.id === wsId ? { ...w, ...updated } : w)),
    );
    if (current.workspace?.id === wsId) {
      setCurrent((prev) => ({ ...prev, workspace: updated }));
    }
    await persistToLocalStorage(updated);
  }, [current.workspace]);

  const handleDelete = useCallback(
    async (wsId: string) => {
      await deleteWorkspace(wsId);
      setWorkspaces((prev) => prev.filter((w) => w.id !== wsId));
      if (current.workspace?.id === wsId) {
        setCurrent({ workspace: null, isEditing: false });
        storeWorkspaceId('');
      }
      // Also remove from localStorage
      try {
        localStorage.removeItem(WORKSPACE_LOCAL_STORAGE_KEY);
      } catch {
        /* noop */
      }
    },
    [current.workspace],
  );

  const handleUpdateLayout = useCallback(
    async (wsId: string, layout: WorkspaceLayout) => {
      const updated = await updateWorkspace(wsId, { layout });
      setWorkspaces((prev) =>
        prev.map((w) => (w.id === wsId ? { ...w, ...updated } : w)),
      );
      setCurrent((prev) => ({ ...prev, workspace: updated }));
      await persistToLocalStorage(updated);
    },
    [],
  );

  // ── Render ──

  return (
    <div
      style={{
        display: 'flex',
        height: '100%',
        width: '100%',
        overflow: 'hidden',
      }}
    >
      {/* Sidebar */}
      <div
        style={{
          width: 260,
          minWidth: 260,
          borderRight: '1px solid #e2e8f0',
          display: 'flex',
          flexDirection: 'column',
          background: '#f8fafc',
        }}
      >
        <WorkspaceSidebar
          workspaces={workspaces}
          isLoading={isLoading}
          error={error}
          currentId={current.workspace?.id ?? null}
          onCreate={handleCreate}
          onSelect={handleSelect}
          onRename={handleRename}
          onDelete={handleDelete}
        />
      </div>

      {/* Main editor area */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'auto' }}>
        {current.workspace ? (
          <WorkspaceEditor
            workspace={current.workspace}
            onUpdateLayout={handleUpdateLayout}
          />
        ) : (
          <EmptyState onCreate={handleCreate} workspaces={workspaces} />
        )}
      </div>
    </div>
  );
}

// ── Empty State ────────────────────────────────────────────────────────────────

function EmptyState({
  onCreate,
  workspaces,
}: {
  onCreate: () => void;
  workspaces: Workspace[];
}) {
  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        height: '100%',
        gap: 16,
        color: '#64748b',
      }}
    >
      <svg
        width="64"
        height="64"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        style={{ opacity: 0.4 }}
      >
        <rect x="3" y="3" width="18" height="18" rx="2" />
        <line x1="3" y1="9" x2="21" y2="9" />
        <line x1="9" y1="21" x2="9" y2="9" />
      </svg>
      {workspaces.length === 0 ? (
        <>
          <h2 style={{ color: '#334155', margin: 0 }}>No workspaces yet</h2>
          <p>Create your first workspace to start managing price charts.</p>
        </>
      ) : (
        <p>No workspace selected. Choose one from the sidebar or create a new one.</p>
      )}
      <button
        onClick={onCreate}
        style={{
          padding: '8px 20px',
          background: '#3b82f6',
          color: 'white',
          border: 'none',
          borderRadius: 6,
          cursor: 'pointer',
          fontWeight: 500,
        }}
      >
        + New Workspace
      </button>
    </div>
  );
}

// ── Local Storage Persistence ─────────────────────────────────────────────────

async function persistToLocalStorage(ws: Workspace): Promise<void> {
  try {
    const configs: Record<string, VisualizationConfig> =
      JSON.parse(localStorage.getItem('ws_visualization_configs') ?? '{}');
    if (ws.layout && ws.layout.panels.length > 0) {
      // Build a viz config from workspace panels
      const vizConfig: VisualizationConfig = {
        id: ws.id,
        title: ws.name,
        kind: 'time_series',
        schema_version: 1,
        config: {
          columns: ws.layout.columns,
          panels: ws.layout.panels.map((panel: Panel) => {
            const config =
              (panel.config as Record<string, unknown>) ?? {};
            const overlaySpecs = config.overlays as
              | { type: string; window: number }[]
              | undefined;
            const overlaySeries: OverlaySeries[] = [];
            if (overlaySpecs) {
              for (const spec of overlaySpecs) {
                const color = DEFAULT_PANEL_COLORS[spec.type] || '#f59e0b';
                overlaySeries.push({
                  key: `${spec.type}_${spec.window}`,
                  label: `${spec.type.toUpperCase()} ${spec.window}`,
                  color,
                  values: [], // populated by chart when data loads
                });
              }
            }
            return {
              id: panel.panel_id,
              title: config.title || '',
              asset_id: config.asset_id || '',
              dataset_id: config.dataset_id || '',
              date_preset: (config.date_preset as string) || '',
              start_date: (config.start_date as string) || '',
              end_date: (config.end_date as string) || '',
              overlay_series: overlaySeries,
            };
          }),
        },
        created_at: ws.created_at,
        updated_at: ws.updated_at,
      };
      configs[ws.id] = vizConfig;
      localStorage.setItem('ws_visualization_configs', JSON.stringify(configs));
    }
  } catch {
    // localStorage unavailable or error
  }
}
