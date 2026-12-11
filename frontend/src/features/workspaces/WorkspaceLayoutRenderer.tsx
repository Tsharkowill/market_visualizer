/**
 * WorkspaceLayoutRenderer — renders panels in the workspace layout.
 *
 * Supports 1-column and 2-column stack layouts, rendering each panel with
 * its TimeSeriesChart component.
 */

import { useEffect } from 'react';
import { PanelEditor } from './PanelEditor';
import { TimeSeriesChartView } from '../../visualizations/TimeSeriesChart/TimeSeriesChartView';
import type { PanelState } from './WorkspaceEditor';

export type { PanelState } from './WorkspaceEditor';
import type { OverlayType } from '../../visualizations/TimeSeriesChart/types';

interface WorkspaceLayoutRendererProps {
  columns: number;
  panels: PanelState[];
  editingPanelId: string | null;
  onStartEdit: (panelId: string) => void;
  onFinishEdit: () => void;
  onRemovePanel: (panelId: string) => void;
  onMovePanel: (panelId: string, direction: 'up' | 'down') => void;
  onUpdatePanelConfig: (panelId: string, config: Partial<PanelState>) => void;
  onAddOverlay: (panelId: string, type: OverlayType, window: number) => void;
  onRemoveOverlay: (panelId: string, type: OverlayType, window: number) => void;
  onLoadPanelData: (panelState: PanelState) => void;
}

export function WorkspaceLayoutRenderer({
  columns,
  panels,
  editingPanelId,
  onStartEdit,
  onFinishEdit,
  onRemovePanel,
  onMovePanel,
  onUpdatePanelConfig,
  onAddOverlay,
  onRemoveOverlay,
  onLoadPanelData,
}: WorkspaceLayoutRendererProps) {
  // Load panel data when panel config changes
  useEffect(() => {
    for (const panelState of panels) {
      if (panelState.asset_id) {
        onLoadPanelData(panelState);
      }
    }
  }, [panels, onLoadPanelData]);

  // Build column layouts
  const columnsArray = buildColumns(columns, panels);

  return (
    <div
      style={{
        display: 'flex',
        gap: 20,
        height: '100%',
        overflow: 'auto',
      }}
    >
      {columnsArray.map((column, colIdx) => (
        <div
          key={colIdx}
          style={{
            flex: 1,
            minWidth: 0,
            display: 'flex',
            flexDirection: 'column',
            gap: 16,
          }}
        >
          {column.map((panelState) => (
            <PanelCard
              key={panelState.panel.panel_id}
              panelState={panelState}
              totalCols={columns}
              editingPanelId={editingPanelId}
              onStartEdit={onStartEdit}
              onFinishEdit={onFinishEdit}
              onRemove={onRemovePanel}
              onMoveUp={
                panelState.colIdxInCol > 0
                  ? () => onMovePanel(panelState.panel.panel_id, 'up')
                  : undefined
              }
              onMoveDown={
                panelState.colIdxInCol < column.length - 1
                  ? () => onMovePanel(panelState.panel.panel_id, 'down')
                  : undefined
              }
              onUpdateConfig={(config) => onUpdatePanelConfig(panelState.panel.panel_id, config)}
              onAddOverlay={(type, window) => onAddOverlay(panelState.panel.panel_id, type, window)}
              onRemoveOverlay={(type, window) =>
                onRemoveOverlay(panelState.panel.panel_id, type, window)
              }
              canMoveUp={panelState.colIdxInCol > 0}
              canMoveDown={panelState.colIdxInCol < column.length - 1}
            />
          ))}
        </div>
      ))}
    </div>
  );
}

// ── Column Builder ────────────────────────────────────────────────────────────

function buildColumns(columns: number, panels: PanelState[]) {
  if (columns === 1) {
    return [panels.map((p, i) => ({ ...p, colIdxInCol: i }))];
  }

  // 2-column: distribute panels alternately
  const col1: (PanelState & { colIdxInCol: number })[] = [];
  const col2: (PanelState & { colIdxInCol: number })[] = [];

  panels.forEach((p, i) => {
    const item = { ...p, colIdxInCol: 0 };
    if (i % 2 === 0) {
      item.colIdxInCol = col1.length;
      col1.push(item);
    } else {
      item.colIdxInCol = col2.length;
      col2.push(item);
    }
  });

  return [col1, col2];
}

// ── Panel Card ────────────────────────────────────────────────────────────────

interface PanelCardProps {
  panelState: PanelState & { colIdxInCol: number };
  totalCols: number;
  editingPanelId: string | null;
  onStartEdit: (panelId: string) => void;
  onFinishEdit: () => void;
  onRemove: (panelId: string) => void;
  onMoveUp: (() => void) | undefined;
  onMoveDown: (() => void) | undefined;
  onUpdateConfig: (config: Partial<PanelState>) => void;
  onAddOverlay: (type: OverlayType, window: number) => void;
  onRemoveOverlay: (type: OverlayType, window: number) => void;
  canMoveUp: boolean;
  canMoveDown: boolean;
}

function PanelCard({
  panelState,
  totalCols,
  editingPanelId,
  onStartEdit,
  onFinishEdit,
  onRemove,
  onMoveUp,
  onMoveDown,
  onUpdateConfig,
  onAddOverlay,
  onRemoveOverlay,
  canMoveUp,
  canMoveDown,
}: PanelCardProps) {
  const isEditing = editingPanelId === panelState.panel.panel_id;
  const isSingleColumn = totalCols === 1;

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: 0,
        height: isSingleColumn ? undefined : '100%',
        overflow: 'hidden',
      }}
    >
      {/* Editor (above or inline) */}
      {isEditing && (
        <PanelEditor
          panelId={panelState.panel.panel_id}
          title={panelState.title}
          assetId={panelState.asset_id}
          datasetId={panelState.dataset_id}
          datePreset={panelState.date_preset}
          startDate={panelState.start_date}
          endDate={panelState.end_date}
          overlays={panelState.overlays}
          isEditing={true}
          onStartEdit={() => onStartEdit(panelState.panel.panel_id)}
          onFinishEdit={onFinishEdit}
          onUpdateConfig={onUpdateConfig}
          onRemove={() => onRemove(panelState.panel.panel_id)}
          onMoveUp={onMoveUp}
          onMoveDown={onMoveDown}
          canMoveUp={canMoveUp ?? true}
          canMoveDown={canMoveDown ?? true}
          onAddOverlay={onAddOverlay}
          onRemoveOverlay={onRemoveOverlay}
        />
      )}

      {/* Chart */}
      <div style={{ flex: 1, minWidth: 0, minHeight: 200 }}>
        <TimeSeriesChartView
          data={panelState.chartData}
          isLoading={false}
          error={panelState.chartData.length === 0 && panelState.asset_id ? 'Failed to load data' : null}
          overlays={panelState.overlaySeries}
          height={isSingleColumn ? 350 : 300}
        />
      </div>
    </div>
  );
}
