/**
 * Panel draft model: editable UI state for a `price_time_series` panel, plus
 * conversion to/from the backend's versioned visualization config.
 */

import type { VisualizationConfig, WorkspaceLayout } from '../../api/client';
import { generatePanelId, type DatePresetValue } from './utils';

export const DEFAULT_DATASET_ID = 'yfinance-eq-ohlcv';
export const MAX_OVERLAYS = 6;

export interface OverlayDraft {
  type: 'sma' | 'ema';
  window: number;
}

export interface PanelDraft {
  panel_id: string;
  /** Backend visualization config id; null until first save. */
  visualization_id: string | null;
  order: number;
  span: number;
  title: string;
  dataset_id: string;
  asset_id: string;
  preset: DatePresetValue;
  start_date: string | null;
  end_date: string | null;
  overlays: OverlayDraft[];
}

export function newPanelDraft(asset_id: string, order: number, dataset_id = DEFAULT_DATASET_ID): PanelDraft {
  return {
    panel_id: generatePanelId(),
    visualization_id: null,
    order,
    span: 1,
    title: asset_id.replace(/^[^:]+:/, ''),
    dataset_id,
    asset_id,
    preset: '1Y',
    start_date: null,
    end_date: null,
    overlays: [{ type: 'sma', window: 20 }],
  };
}

/** Backend `price_time_series` config body (schema_version 1). */
export function toVizConfig(p: PanelDraft): Record<string, unknown> {
  const hasExplicitDates = Boolean(p.start_date && p.end_date);
  return {
    schema_version: 1,
    kind: 'price_time_series',
    dataset_id: p.dataset_id,
    asset_id: p.asset_id,
    date_range: hasExplicitDates
      ? { preset: null, start_date: p.start_date, end_date: p.end_date }
      : { preset: p.preset, start_date: null, end_date: null },
    overlays: p.overlays.map((o) => ({ type: o.type, window: o.window })),
  };
}

/** Rebuild panel drafts from a loaded workspace layout + its viz configs. */
export function draftsFromWorkspace(
  layout: WorkspaceLayout,
  vizById: Record<string, VisualizationConfig>,
): PanelDraft[] {
  const drafts: PanelDraft[] = [];
  for (const panel of layout.panels) {
    const viz = vizById[panel.visualization_id];
    if (!viz || viz.kind !== 'price_time_series' || viz.config.kind !== 'price_time_series') {
      continue;
    }
    const cfg = viz.config;
    const explicitStart = cfg.date_range?.start_date ?? null;
    const explicitEnd = cfg.date_range?.end_date ?? null;
    drafts.push({
      panel_id: panel.panel_id,
      visualization_id: viz.id,
      order: panel.order,
      span: panel.span,
      title: viz.title,
      dataset_id: cfg.dataset_id ?? DEFAULT_DATASET_ID,
      asset_id: cfg.asset_id ?? '',
      preset: (cfg.date_range?.preset as DatePresetValue | null) ?? 'MAX',
      start_date: explicitStart,
      end_date: explicitEnd,
      overlays: (cfg.overlays ?? []).map((o) => ({ type: o.type, window: o.window })),
    });
  }
  return drafts;
}

/** Layout references only (ids), never market data. */
export function toLayout(drafts: PanelDraft[], columns: 1 | 2, vizIds: Record<string, string>): WorkspaceLayout {
  return {
    schema_version: 1,
    type: 'stack',
    columns,
    panels: drafts.map((p, i) => ({
      panel_id: p.panel_id,
      visualization_id: p.visualization_id ?? vizIds[p.panel_id],
      order: i,
      span: Math.min(p.span, columns),
    })),
  };
}
