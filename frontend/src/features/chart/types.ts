/**
 * Feature-specific types for the ChartView component.
 * These are presentation-level types, not API contracts.
 */

import type { OhlcvBar } from '../../visualizations/TimeSeriesChart/types'

/** Date range presets for quick selection */
export type DatePreset = '1y' | '5y' | 'max'

/** Selected asset for the chart */
export interface ChartAsset {
  asset_id: string
  provider_symbol: string
  dataset_id: string
  latest_snapshot_date?: string | null
  latest_snapshot_row_count: number
}

/** Dataset metadata shown in the context header */
export interface ChartDatasetInfo {
  dataset_id: string
  name: string
  description: string
  dataset_type: string
  frequency: string
  price_adjustment?: string | null
  entity_type: string
  status: string
  total_assets: number
  coverage_start?: string | null
  coverage_end?: string | null
}

/** Complete chart state derived from OHLCV response */
export interface ChartData {
  bars: OhlcvBar[]
  coverage_start?: string | null
  coverage_end?: string | null
  snapshot_date: string
  row_count: number
  asset_id: string
  provider_symbol: string
  dataset_id: string
  frequency: string
  price_adjustment?: string | null
  currency?: string | null
  exchange_timezone: string
  truncated?: boolean | null
}
