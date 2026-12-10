import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import App from './App'

// Mock the API client
vi.mock('./api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./api/client')>()
  return {
    ...actual,
    fetchAssets: vi.fn(),
    fetchDatasetDetail: vi.fn(),
    fetchOhlcv: vi.fn(),
  }
})

const { fetchAssets, fetchDatasetDetail } = await import('./api/client')

const MOCK_ASSETS = [
  {
    asset_id: 'yfinance:AAPL',
    provider_symbol: 'AAPL',
    dataset_id: 'yfinance-eq-ohlcv',
    latest_snapshot_date: '2025-01-15',
    latest_snapshot_row_count: 7000,
  },
]

const MOCK_DATASET_DETAIL = {
  dataset_id: 'yfinance-eq-ohlcv',
  name: 'YFinance Equity OHLCV',
  description: 'Daily OHLCV data from yfinance.',
  dataset_type: 'ohlcv',
  frequency: '1d',
  price_adjustment: 'split_and_dividend_adjusted',
  entity_type: 'equity',
  status: 'active',
  provenance: 'yfinance',
  currency: 'USD',
  coverage_start: '1980-01-02',
  coverage_end: '2025-01-15',
  fields: [],
  date_semantics: { timezone: 'America/New_York', trading_date_type: 'date' },
  availability: 'available',
  total_assets: 1,
  total_tickers_scanned: 1,
  empty_tickers: 0,
  snapshots_discovered: 1,
  diagnostics_summary: {},
}

describe('App', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(fetchAssets).mockResolvedValue({
      assets: MOCK_ASSETS,
      pagination: { total: 1, limit: 1000, offset: 0, has_more: false },
    })
    vi.mocked(fetchDatasetDetail).mockResolvedValue(MOCK_DATASET_DETAIL)
  })

  it('renders the explorer view by default', async () => {
    render(<App />)
    expect(screen.getByTestId('explorer-view')).toBeInTheDocument()
    expect(screen.getByTestId('explorer-search-input')).toBeInTheDocument()
  })

  it('renders the chart view when chart tab is clicked', async () => {
    render(<App />)
    // Default is explorer, switch to chart
    fireEvent.click(screen.getByTestId('tab-chart'))
    await waitFor(() => {
      expect(screen.getByTestId('chart-view')).toBeInTheDocument()
    })
    // Wait for async state to settle (fetches complete)
    await waitFor(() => {
      expect(screen.getByTestId('chart-prompt')).toBeInTheDocument()
    })
  })
})
