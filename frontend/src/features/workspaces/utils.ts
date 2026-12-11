/**
 * Shared utilities for the workspace feature.
 */

import type { OverlaySeries } from '../../visualizations/TimeSeriesChart/types';

export type DatePresetValue = '1M' | '3M' | '6M' | '1Y' | '5Y' | 'MAX';
export const DATE_PRESETS: DatePresetValue[] = ['1M', '3M', '6M', '1Y', '5Y', 'MAX'];

/** Generate a unique panel ID. */
export function generatePanelId(): string {
  return `panel-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

/** Default colors for overlay types. */
export const DEFAULT_PANEL_COLORS: Record<string, string> = {
  sma: '#f59e0b', // amber
  ema: '#8b5cf6', // violet
};

const OVERLAY_PALETTE = [
  '#f59e0b', // amber
  '#8b5cf6', // violet
  '#10b981', // emerald
  '#ec4899', // pink
  '#06b6d4', // cyan
  '#ef4444', // red
];

/** Format a Date as ISO YYYY-MM-DD (UTC). */
export function formatDate(date: Date): string {
  return date.toISOString().slice(0, 10);
}

/** Convert a date preset into a start date (null = unbounded / MAX). */
export function presetStartDate(preset: DatePresetValue, today: Date = new Date()): string | null {
  if (preset === 'MAX') return null;
  const d = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate()));
  const months = { '1M': 1, '3M': 3, '6M': 6, '1Y': 12, '5Y': 60 }[preset];
  d.setUTCMonth(d.getUTCMonth() - months);
  return formatDate(d);
}

/** Build chart overlay series from the backend's `overlays` map (keys like `sma_20`). */
export function buildOverlaySeries(
  tradingDates: string[],
  overlays: Record<string, Array<number | null>> | undefined,
): OverlaySeries[] {
  if (!overlays) return [];
  const usedColors = new Set<string>();
  return Object.entries(overlays).map(([key, values], index) => {
    const [type, window] = key.split('_');
    const preferred = DEFAULT_PANEL_COLORS[type];
    let color: string;
    if (preferred && !usedColors.has(preferred)) {
      color = preferred;
    } else {
      color =
        OVERLAY_PALETTE.find((c) => !usedColors.has(c)) ??
        OVERLAY_PALETTE[index % OVERLAY_PALETTE.length];
    }
    usedColors.add(color);
    return {
      key,
      label: `${type.toUpperCase()}(${window})`,
      color,
      values: tradingDates.map((trading_date, i) => ({
        trading_date,
        value: values[i] ?? null,
      })),
    };
  });
}
