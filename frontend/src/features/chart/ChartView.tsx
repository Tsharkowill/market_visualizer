import { useState, useEffect, useCallback } from 'react'
import {
  fetchAssets,
  fetchDatasetDetail,
  fetchOhlcv,
  type AssetInfo,
} from '../../api/client'
import { TimeSeriesChartView } from '../../visualizations/TimeSeriesChart'
import type { OhlcvBar } from '../../visualizations/TimeSeriesChart/types'

import { SearchableAssetSelector } from './SearchableAssetSelector'
import { DateRangeControls } from './DateRangeControls'
import { AssetContextHeader } from './AssetContextHeader'
import type { DatePreset, ChartData, ChartDatasetInfo } from './types'

const DEFAULT_DATASET_ID = 'yfinance-eq-ohlcv'
const ASSET_PAGE_SIZE = 200

/** Compute sensible default date range (1 year back from today) */
function getDefaultRange(): { startDate: string; endDate: string } {
  const today = new Date()
  const end = formatDate(today)
  const oneYearAgo = new Date(today)
  oneYearAgo.setFullYear(oneYearAgo.getFullYear() - 1)
  const start = formatDate(oneYearAgo)
  return { startDate: start, endDate: end }
}

function formatDate(d: Date): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

/** Apply a date preset */
function applyPreset(preset: DatePreset): { startDate: string; endDate: string } {
  const today = new Date()
  const end = formatDate(today)
  const start = new Date(today)
  if (preset === '1y') start.setFullYear(start.getFullYear() - 1)
  else if (preset === '5y') start.setFullYear(start.getFullYear() - 5)
  // 'max' — earliest plausible date; the backend clamps to available data
  else start.setFullYear(1900, 0, 1)
  return { startDate: formatDate(start), endDate: end }
}

export function ChartView() {
  const [assets, setAssets] = useState<AssetInfo[]>([])
  const [datasetInfo, setDatasetInfo] = useState<ChartDatasetInfo | null>(null)
  const [selectedAsset, setSelectedAsset] = useState<AssetInfo | null>(null)
  const { startDate, endDate } = getDefaultRange()
  const [dateRange, setDateRange] = useState({ startDate, endDate })
  const [chartData, setChartData] = useState<ChartData | null>(null)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loadingAssets, setLoadingAssets] = useState(false)
  const [assetQuery, setAssetQuery] = useState('')
  const [assetsError, setAssetsError] = useState<string | null>(null)

  // Load dataset info on mount
  useEffect(() => {
    let cancelled = false
    fetchDatasetDetail(DEFAULT_DATASET_ID)
      .then((detailResp) => {
        if (cancelled) return
        setDatasetInfo({
          dataset_id: detailResp.dataset_id,
          name: detailResp.name,
          description: detailResp.description,
          dataset_type: detailResp.dataset_type,
          frequency: detailResp.frequency,
          price_adjustment: detailResp.price_adjustment,
          entity_type: detailResp.entity_type,
          status: detailResp.status,
          total_assets: detailResp.total_assets,
          coverage_start: detailResp.coverage_start,
          coverage_end: detailResp.coverage_end,
        })
      })
      .catch((err) => {
        if (cancelled) return
        setAssetsError(err instanceof Error ? err.message : 'Failed to load dataset')
      })
    return () => {
      cancelled = true
    }
  }, [])

  // Load (server-side searched, debounced) asset list
  useEffect(() => {
    let cancelled = false
    const timer = setTimeout(
      async () => {
        setLoadingAssets(true)
        try {
          const resp = await fetchAssets({
            dataset_id: DEFAULT_DATASET_ID,
            q: assetQuery.trim() || undefined,
            limit: ASSET_PAGE_SIZE,
          })
          if (cancelled) return
          setAssets(resp.assets)
          setAssetsError(null)
        } catch (err) {
          if (cancelled) return
          setAssetsError(err instanceof Error ? err.message : 'Failed to load assets')
        } finally {
          if (!cancelled) setLoadingAssets(false)
        }
      },
      assetQuery ? 250 : 0,
    )
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [assetQuery])

  // Fetch OHLCV when asset or date range changes
  const fetchOhlcvData = useCallback(async (asset: AssetInfo, start: string, end: string) => {
    setIsLoading(true)
    setError(null)
    try {
      const response = await fetchOhlcv(asset.asset_id, {
        dataset_id: DEFAULT_DATASET_ID,
        start_date: start,
        end_date: end,
      })
      const bars: OhlcvBar[] = response.bars.map((bar) => ({
        trading_date: bar.trading_date,
        open: bar.open,
        high: bar.high,
        low: bar.low,
        close: bar.close,
        volume: bar.volume,
        dividends: bar.dividends,
        stock_splits: bar.stock_splits,
      }))
      setChartData({
        bars,
        coverage_start: response.coverage.coverage_start,
        coverage_end: response.coverage.coverage_end,
        snapshot_date: response.coverage.snapshot_date,
        row_count: response.coverage.row_count,
        asset_id: response.asset_id,
        provider_symbol: response.provider_symbol,
        dataset_id: response.dataset_id,
        frequency: response.frequency,
        price_adjustment: response.price_adjustment,
        currency: response.currency,
        exchange_timezone: response.exchange_timezone,
        truncated: response.coverage.truncated,
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch OHLCV data')
      setChartData(null)
    } finally {
      setIsLoading(false)
    }
  }, [])

  const handleAssetSelect = useCallback(
    (asset: AssetInfo) => {
      setSelectedAsset(asset)
      fetchOhlcvData(asset, dateRange.startDate, dateRange.endDate)
    },
    [fetchOhlcvData, dateRange],
  )

  const handleDateChange = useCallback(
    (start: string, end: string) => {
      setDateRange({ startDate: start, endDate: end })
      if (selectedAsset) {
        fetchOhlcvData(selectedAsset, start, end)
      }
    },
    [fetchOhlcvData, selectedAsset],
  )

  const handlePresetSelect = useCallback(
    (preset: DatePreset) => {
      const { startDate: newStart, endDate: newEnd } = applyPreset(preset)
      setDateRange({ startDate: newStart, endDate: newEnd })
      if (selectedAsset) {
        fetchOhlcvData(selectedAsset, newStart, newEnd)
      }
    },
    [fetchOhlcvData, selectedAsset],
  )

  return (
    <div
      data-testid="chart-view"
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: 16,
        padding: 20,
        maxWidth: 1200,
        margin: '0 auto',
        width: '100%',
      }}
    >
      {/* Controls row */}
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: 24,
          alignItems: 'flex-start',
        }}
      >
        <SearchableAssetSelector
          assets={assets}
          selected={selectedAsset}
          onSelect={handleAssetSelect}
          onQueryChange={setAssetQuery}
          disabled={!!assetsError}
        />
        <DateRangeControls
          startDate={dateRange.startDate}
          endDate={dateRange.endDate}
          onStartDateChange={(d) => handleDateChange(d, dateRange.endDate)}
          onEndDateChange={(d) => handleDateChange(dateRange.startDate, d)}
          onPresetSelect={handlePresetSelect}
          disabled={!!assetsError || !selectedAsset}
        />
      </div>

      {/* Asset / dataset context */}
      <AssetContextHeader data={chartData} datasetInfo={datasetInfo} />

      {/* Chart area */}
      {chartData && chartData.bars.length > 0 && !error && (
        <TimeSeriesChartView
          data={chartData.bars}
          isLoading={isLoading}
          error={error}
          width={1000}
          height={450}
        />
      )}

      {/* No data available (not loading) */}
      {(!chartData || chartData.bars.length === 0) && !isLoading && !error && selectedAsset && (
        <div
          data-testid="chart-no-data"
          style={{
            padding: 32,
            textAlign: 'center',
            color: '#94a3b8',
            fontSize: 14,
          }}
        >
          No OHLCV data available for the selected date range.
        </div>
      )}

      {/* OHLCV / asset data loading error */}
      {error && (
        <div data-testid="chart-data-error" style={{ padding: 16, color: '#ef4444' }}>
          {error}
        </div>
      )}

      {/* Initial prompt */}
      {!selectedAsset && !isLoading && !error && !loadingAssets && (
        <div
          data-testid="chart-prompt"
          style={{
            padding: 32,
            textAlign: 'center',
            color: '#64748b',
            fontSize: 14,
          }}
        >
          Search and select an asset above to view its chart.
        </div>
      )}

      {/* Loading assets error */}
      {assetsError && (
        <div data-testid="assets-error" style={{ padding: 16, color: '#ef4444' }}>
          Failed to load asset list: {assetsError}
        </div>
      )}
    </div>
  )
}
