/**
 * Domain types for the TimeSeriesChart visualization.
 * Presentation-level types — not tied to the API contract.
 */

export type OverlayType = 'sma' | 'ema';

export interface OverlaySpec {
  type: OverlayType;
  window: number;
}

/** A single overlay series value aligned to dates */
export interface OverlayValue {
  trading_date: string;
  value: number | null;
}

export interface OverlaySeries {
  key: string;
  label: string;
  color: string;
  values: OverlayValue[];
}

export interface OhlcvBar {
  trading_date: string; // ISO YYYY-MM-DD
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  dividends?: number;
  stock_splits?: number;
}

export interface TimeSeriesChartProps {
  data: OhlcvBar[];
  width: number;
  height: number;
  /** Optional overlay series to render on the same axis */
  overlays?: OverlaySeries[];
}

export interface TooltipData {
  date: string;
  open?: number;
  high?: number;
  low?: number;
  close?: number;
  volume?: number;
  formattedPrice?: string;
  formattedVolume?: string;
  overlayValues?: string[];
}
