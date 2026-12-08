import { render, screen } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import App from './App'

// Check if fetchAssets mock is being called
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

describe('App debug', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('shows that mock is set up correctly', () => {
    expect(fetchAssets).toBeDefined()
    expect(fetchAssets).toBeInstanceOf(Function)
    expect(fetchAssets).toHaveProperty('mockResolvedValue')
  })

  it('renders the chart view with mock setup', async () => {
    const MOCK_ASSETS = [{
      asset_id: 'yfinance:AAPL',
      provider_symbol: 'AAPL',
      dataset_id: 'yfinance-eq-ohlcv',
      latest_snapshot_date: '2025-01-15',
      latest_snapshot_row_count: 7000,
    }]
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

    fetchAssets.mockResolvedValue({
      assets: MOCK_ASSETS,
      pagination: { total: 1, limit: 1000, offset: 0, has_more: false },
    })
    fetchDatasetDetail.mockResolvedValue(MOCK_DATASET_DETAIL)

    console.log('fetchAssets mock:', fetchAssets.mock)
    console.log('fetchAssets calls:', fetchAssets.mock?.calls.length)

    const { container } = render(<App />)
    
    console.log('chart-view exists:', screen.queryByTestId('chart-view') ? 'yes' : 'no')
    console.log('chart-prompt exists:', screen.queryByTestId('chart-prompt') ? 'yes' : 'no')
    
    // Wait for async state to settle
    await new Promise(resolve => setTimeout(resolve, 100))
    
    console.log('After 100ms:')
    console.log('fetchAssets calls:', fetchAssets.mock?.calls.length)
    console.log('chart-prompt exists:', screen.queryByTestId('chart-prompt') ? 'yes' : 'no')
    
    expect(screen.getByTestId('chart-view')).toBeInTheDocument()
    expect(screen.queryByTestId('chart-prompt')).toBeInTheDocument()
  })
})
