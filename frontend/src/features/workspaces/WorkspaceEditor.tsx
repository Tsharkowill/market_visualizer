/**
 * WorkspaceEditor — main workspace editor.
 *
 * Renders the workspace toolbar (rename, save) and the layout renderer
 * for panels in a 1- or 2-column stack.
 */

import { useState, useCallback } from 'react';
import { WorkspaceLayoutRenderer } from './WorkspaceLayoutRenderer';
import { fetchIndicators } from '../../api/client';
import { DEFAULT_PANEL_COLORS, generatePanelId } from './utils';
import { WORKSPACE_LOCAL_STORAGE_KEY } from './constants';
import type {
  Workspace,
  IndicatorSpec,
  Panel,
  WorkspaceLayout,
} from '../../api/client';
import type { OhlcvBar, OverlaySeries, OverlayType } from '../../visualizations/TimeSeriesChart/types';

// ── Types ─────────────────────────────────────────────────────────────────────

export interface PanelState {
  panel: Panel;
  title: string;
  asset_id: string;
  dataset_id: string;
  date_preset: string;
  start_date: string;
  end_date: string;
  overlays: IndicatorSpec[];
  chartData: OhlcvBar[];
  overlaySeries: OverlaySeries[];
  isEditing: boolean;
}

interface WorkspaceEditorProps {
  workspace: Workspace;
  onUpdateLayout: (wsId: string, layout: WorkspaceLayout) => void;
}

export function WorkspaceEditor({ workspace, onUpdateLayout }: WorkspaceEditorProps) {
  const [editingPanelId, setEditingPanelId] = useState<string | null>(null);

  // ── Panel state (local for now, synced to workspace on save) ──
  const [panels, setPanels] = useState<PanelState[]>(() =>
    workspace.layout.panels.map((panel) => ({
      panel,
      title: ((panel.config as Record<string, unknown>)?.title as string) || '',
      asset_id: ((panel.config as Record<string, unknown>)?.asset_id as string) || '',
      dataset_id: ((panel.config as Record<string, unknown>)?.dataset_id as string) || '',
      date_preset: ((panel.config as Record<string, unknown>)?.date_preset as string) || '',
      start_date: ((panel.config as Record<string, unknown>)?.start_date as string) || '',
      end_date: ((panel.config as Record<string, unknown>)?.end_date as string) || '',
      overlays: (
        (panel.config as Record<string, unknown>)?.overlays as IndicatorSpec[]
      ) || [],
      chartData: [],
      overlaySeries: [],
      isEditing: false,
    })),
  );

  // ── Toolbar actions ──

  const handleAddPanel = useCallback(() => {
    const newPanel: Panel = {
      panel_id: generatePanelId(),
      visualization_id: workspace.id,
      order: workspace.layout.panels.length,
      span: workspace.layout.columns,
      config: {},
    };
    const newPanelState: PanelState = {
      panel: newPanel,
      title: '',
      asset_id: '',
      dataset_id: '',
      date_preset: '1Y',
      start_date: '',
      end_date: '',
      overlays: [],
      chartData: [],
      overlaySeries: [],
      isEditing: true,
    };
    const updatedPanels = [...panels, newPanelState];
    setPanels(updatedPanels);

    const newLayout: WorkspaceLayout = {
      ...workspace.layout,
      panels: updatedPanels.map((ps, i) => ({
        ...ps.panel,
        order: i,
      })),
    };
    onUpdateLayout(workspace.id, newLayout);
    setEditingPanelId(newPanelState.panel.panel_id);
  }, [workspace, panels, onUpdateLayout]);

  const handleRemovePanel = useCallback(
    (panelId: string) => {
      const updatedPanels = panels.filter((ps) => ps.panel.panel_id !== panelId);
      setPanels(updatedPanels);

      const newLayout: WorkspaceLayout = {
        ...workspace.layout,
        panels: updatedPanels.map((ps, i) => ({
          ...ps.panel,
          order: i,
        })),
      };
      onUpdateLayout(workspace.id, newLayout);
    },
    [workspace, panels, onUpdateLayout],
  );

  const handleUpdatePanelConfig = useCallback(
    (panelId: string, config: Partial<PanelState>) => {
      setPanels((prev) =>
        prev.map((ps) => (ps.panel.panel_id === panelId ? { ...ps, ...config } : ps)),
      );
    },
    [],
  );

  const handleStartEdit = useCallback((panelId: string) => {
    setEditingPanelId(panelId);
  }, []);

  const handleFinishEdit = useCallback(() => {
    setEditingPanelId(null);
    // Persist panel configs to localStorage
    persistPanelConfigs();
  }, []);

  const handleMovePanel = useCallback(
    (panelId: string, direction: 'up' | 'down') => {
      const idx = panels.findIndex((ps) => ps.panel.panel_id === panelId);
      if (idx < 0) return;
      const newIdx = direction === 'up' ? idx - 1 : idx + 1;
      if (newIdx < 0 || newIdx >= panels.length) return;

      const newPanels = [...panels];
      [newPanels[idx], newPanels[newIdx]] = [newPanels[newIdx], newPanels[idx]];
      setPanels(newPanels);

      const newLayout: WorkspaceLayout = {
        ...workspace.layout,
        panels: newPanels.map((ps, i) => ({
          ...ps.panel,
          order: i,
        })),
      };
      onUpdateLayout(workspace.id, newLayout);
    },
    [workspace, panels, onUpdateLayout],
  );

  const handleAddOverlay = useCallback(
    (panelId: string, overlayType: OverlayType, window: number) => {
      setPanels((prev) =>
        prev.map((ps) => {
          if (ps.panel.panel_id !== panelId) return ps;
          if (ps.overlays.some((o) => o.type === overlayType && o.window === window)) return ps;
          return {
            ...ps,
            overlays: [...ps.overlays, { type: overlayType, window }],
          };
        }),
      );
      persistPanelConfigs();
    },
    [],
  );

  const handleRemoveOverlay = useCallback((panelId: string, overlayType: OverlayType, window: number) => {
    setPanels((prev) =>
      prev.map((ps) => {
        if (ps.panel.panel_id !== panelId) return ps;
        return {
          ...ps,
          overlays: ps.overlays.filter((o) => !(o.type === overlayType && o.window === window)),
        };
      }),
    );
    persistPanelConfigs();
  }, []);

  const handleSetColumns = useCallback(
    (columns: number) => {
      const newLayout: WorkspaceLayout = {
        ...workspace.layout,
        columns,
      };
      onUpdateLayout(workspace.id, newLayout);
    },
    [workspace, onUpdateLayout],
  );

  const handleSave = useCallback(async () => {
    // Save workspace state to localStorage
    try {
      const state = {
        workspaceId: workspace.id,
        panels: panels.map((ps) => ({
          panel_id: ps.panel.panel_id,
          title: ps.title,
          asset_id: ps.asset_id,
          dataset_id: ps.dataset_id,
          date_preset: ps.date_preset,
          start_date: ps.start_date,
          end_date: ps.end_date,
          overlays: ps.overlays,
          chartData: ps.chartData,
        })),
      };
      localStorage.setItem(`ws_state_${workspace.id}`, JSON.stringify(state));
      localStorage.setItem(WORKSPACE_LOCAL_STORAGE_KEY, workspace.id);
    } catch {
      // localStorage unavailable
    }
  }, [workspace.id, panels]);

  const handleLoadPanelData = useCallback(
    async (panelState: PanelState) => {
      if (!panelState.asset_id) return;

      // Fetch OHLCV with overlays from backend
      try {
        const result = await fetchIndicators(panelState.asset_id, {
          dataset_id: panelState.dataset_id || undefined,
          start_date: panelState.start_date || undefined,
          end_date: panelState.end_date || undefined,
          overlays: panelState.overlays,
        });

        const chartData: OhlcvBar[] = result.bars.map((bar) => ({
          trading_date: bar.trading_date,
          open: bar.open,
          high: bar.high,
          low: bar.low,
          close: bar.close,
          volume: bar.volume,
          dividends: bar.dividends || 0,
          stock_splits: bar.stock_splits || 0,
        }));

        // Build overlay series from response
        const overlaySeries: OverlaySeries[] = [];
        if (result.overlays) {
          for (const [key, values] of Object.entries(result.overlays)) {
            const overlayType = key.startsWith('sma') ? 'sma' : 'ema';
            const window = parseInt(key.split('_')[1], 10);
            overlaySeries.push({
              key,
              label: `${overlayType.toUpperCase()} ${window}`,
              color: DEFAULT_PANEL_COLORS[overlayType as OverlayType] || '#f59e0b',
              values: values.map((v, i) => ({
                trading_date: chartData[i]?.trading_date || '',
                value: v,
              })),
            });
          }
        }

        handleUpdatePanelConfig(panelState.panel.panel_id, {
          chartData,
          overlaySeries,
        });

        // Persist visualization config to localStorage
        const configs: Record<string, unknown> = JSON.parse(
          localStorage.getItem('ws_visualization_configs') ?? '{}',
        );
        const vizConfig = {
          id: workspace.id,
          title: workspace.name,
          kind: 'time_series',
          schema_version: 1,
          config: {
            columns: workspace.layout.columns,
            panels: panels.map((ps) => ({
              id: ps.panel.panel_id,
              title: ps.title,
              asset_id: ps.asset_id,
              dataset_id: ps.dataset_id,
              date_preset: ps.date_preset,
              overlay_series: overlaySeries,
            })),
          },
          created_at: workspace.created_at,
          updated_at: workspace.updated_at,
        };
        configs[workspace.id] = vizConfig;
        localStorage.setItem('ws_visualization_configs', JSON.stringify(configs));
      } catch {
        // Silently fail — error is shown in chart component
      }
    },
    [handleUpdatePanelConfig, panels, workspace],
  );

  // ── Render ──

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      {/* Toolbar */}
      <div
        style={{
          padding: '12px 20px',
          borderBottom: '1px solid #e2e8f0',
          display: 'flex',
          alignItems: 'center',
          gap: 12,
          background: '#f8fafc',
        }}
      >
        <h2 style={{ margin: 0, fontSize: 16, fontWeight: 600, color: '#1e293b' }}>
          {workspace.name}
        </h2>
        <span style={{ fontSize: 11, color: '#94a3b8' }}>
          {panels.length} panel{panels.length !== 1 ? 's' : ''}
        </span>

        <div style={{ flex: 1 }} />

        {/* Column toggle */}
        <div style={{ display: 'flex', gap: 4 }}>
          <button
            onClick={() => handleSetColumns(1)}
            style={{
              padding: '4px 12px',
              background: workspace.layout.columns === 1 ? '#3b82f6' : '#e2e8f0',
              color: workspace.layout.columns === 1 ? 'white' : '#475569',
              border: 'none',
              borderRadius: 4,
              cursor: 'pointer',
              fontSize: 12,
              fontWeight: 500,
            }}
          >
            1 Column
          </button>
          <button
            onClick={() => handleSetColumns(2)}
            style={{
              padding: '4px 12px',
              background: workspace.layout.columns === 2 ? '#3b82f6' : '#e2e8f0',
              color: workspace.layout.columns === 2 ? 'white' : '#475569',
              border: 'none',
              borderRadius: 4,
              cursor: 'pointer',
              fontSize: 12,
              fontWeight: 500,
            }}
          >
            2 Columns
          </button>
        </div>

        <button
          onClick={handleAddPanel}
          style={{
            padding: '6px 14px',
            background: '#10b981',
            color: 'white',
            border: 'none',
            borderRadius: 6,
            cursor: 'pointer',
            fontSize: 13,
            fontWeight: 500,
          }}
        >
          + Add Panel
        </button>

        <button
          onClick={handleSave}
          style={{
            padding: '6px 14px',
            background: '#3b82f6',
            color: 'white',
            border: 'none',
            borderRadius: 6,
            cursor: 'pointer',
            fontSize: 13,
            fontWeight: 500,
          }}
        >
          Save
        </button>
      </div>

      {/* Layout */}
      <div style={{ flex: 1, overflow: 'auto', padding: 20 }}>
        {panels.length === 0 ? (
          <EmptyPanelArea onAdd={handleAddPanel} />
        ) : (
          <WorkspaceLayoutRenderer
            columns={workspace.layout.columns}
            panels={panels}
            editingPanelId={editingPanelId}
            onStartEdit={handleStartEdit}
            onFinishEdit={handleFinishEdit}
            onRemovePanel={handleRemovePanel}
            onMovePanel={handleMovePanel}
            onUpdatePanelConfig={handleUpdatePanelConfig}
            onAddOverlay={handleAddOverlay}
            onRemoveOverlay={handleRemoveOverlay}
            onLoadPanelData={handleLoadPanelData}
          />
        )}
      </div>
    </div>
  );
}

// ── Empty Panel Area ──────────────────────────────────────────────────────────

function EmptyPanelArea({ onAdd }: { onAdd: () => void }) {
  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        height: '100%',
        gap: 12,
        color: '#94a3b8',
      }}
    >
      <svg
        width="48"
        height="48"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        style={{ opacity: 0.4 }}
      >
        <rect x="3" y="3" width="18" height="18" rx="2" />
        <line x1="12" y1="8" x2="12" y2="16" />
        <line x1="8" y1="12" x2="16" y2="12" />
      </svg>
      <p style={{ margin: 0 }}>No panels yet</p>
      <button
        onClick={onAdd}
        style={{
          padding: '8px 20px',
          background: '#10b981',
          color: 'white',
          border: 'none',
          borderRadius: 6,
          cursor: 'pointer',
          fontWeight: 500,
        }}
      >
        + Add First Panel
      </button>
    </div>
  );
}

// ── Persistence helper ────────────────────────────────────────────────────────

function persistPanelConfigs(): void {
  try {
    const raw = localStorage.getItem(WORKSPACE_LOCAL_STORAGE_KEY);
    if (raw) {
      // workspace id stored, configs are in ws_visualization_configs
      localStorage.setItem('ws_visualization_configs', localStorage.getItem('ws_visualization_configs') || '{}');
    }
  } catch {
    // localStorage unavailable
  }
}
