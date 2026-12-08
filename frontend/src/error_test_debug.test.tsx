import { render, screen, fireEvent, waitFor, act } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { ChartView } from './features/chart/ChartView'

// Mock the API client module
vi.mock('./api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./api/client')>()
  return {
    ...actual,
    fetchAssets: vi.fn(),
    fetchDatasetDetail: vi.fn(),
    fetchOhlcv: vi.fn(),
  }
})

const { fetchAssets, fetchDatasetDetail, fetchOhlcv } = await import('./api/client')

const MOCK_ASSETS = [
  {
    asset_id: 'yfinance:AAPL',
    provider_symbol: 'AAPL',
    dataset_id: 'yfinance-eq-ohlcv',
    latest_snapshot_date: '2025-01-15',
    latest_snapshot_row_count: 7000,
  },
  {
    asset_id: 'yfinance:AAUC.TO',
    provider_symbol: 'AAUC.TO',
    dataset_id: 'yfinance-eq-ohlcv',
    latest_snapshot_date: '2025-01-10',
    latest_snapshot_row_count: 3500,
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
  total_assets: 2,
  total_tickers_scanned: 2,
  empty_tickers: 0,
  snapshots_discovered: 2,
  diagnostics_summary: {},
}

describe('Error test debug', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('shows error when OHLCV API rejects', async () => {
    const mockError = new Error('[ASSET_NOT_FOUND] Asset not found')
    console.log('Setting up mock - fetchOhlcv.mockRejectedValue:', mockError.message)
    fetchAssets.mockResolvedValue({
      assets: MOCK_ASSETS,
      pagination: { total: 2, limit: 1000, offset: 0, has_more: false },
    })
    fetchDatasetDetail.mockResolvedValue(MOCK_DATASET_DETAIL)
    fetchOhlcv.mockRejectedValue(mockError)

    console.log('Rendering ChartView...')
    const { container } = render(<ChartView />)

    console.log('Waiting for assets...')
    await waitFor(() => {
      expect(screen.getByTestId('asset-option-yfinance:AAUC.TO')).toBeInTheDocument()
    })
    console.log('Assets loaded')

    console.log('Clicking AAUC.TO...')
    await act(async () => {
      fireEvent.click(screen.getByTestId('asset-option-yfinance:AAUC.TO'))
    })

    console.log('After click, checking fetchOhlcv calls:', fetchOhlcv.mock?.calls.length)
    console.log('After click, HTML:', container.innerHTML.substring(0, 500))

    // Check if error is in the DOM
    console.log('Looking for "Asset not found"...')
    const textElements = screen.getAllByRole('text') || []
    console.log('Text elements found:', textElements.length)

    // Wait for error state to settle
    await waitFor(() => {
      const el = screen.queryByText(/Asset not found/)
      console.log('Found "Asset not found" text:', el ? 'YES' : 'NO')
      expect(el).toBeInTheDocument()
    }, { timeout: 3000 })
  })
})
