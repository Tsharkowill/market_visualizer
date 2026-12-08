/**
 * Domain types for the TimeSeriesChart visualization.
 * Presentation-level types — not tied to the API contract.
 */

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
}
