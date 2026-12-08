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
  total_assets: 1,
  total_tickers_scanned: 1,
  empty_tickers: 0,
  snapshots_discovered: 1,
  diagnostics_summary: {},
}

describe('Error test debug 2', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('shows error when OHLCV API rejects', async () => {
    const mockError = new Error('[ASSET_NOT_FOUND] Asset not found')
    
    // Set up mock - make sure it returns a promise that rejects
    const rejectMock = vi.fn(() => Promise.reject(mockError))
    fetchOhlcv.mockImplementation(rejectMock)
    
    fetchAssets.mockResolvedValue({
      assets: MOCK_ASSETS,
      pagination: { total: 1, limit: 1000, offset: 0, has_more: false },
    })
    fetchDatasetDetail.mockResolvedValue(MOCK_DATASET_DETAIL)

    console.log('=== BEFORE RENDER ===')
    console.log('fetchOhlcv mock implementation:', typeof fetchOhlcv.mock?.implementation)
    console.log('fetchOhlcv calls before render:', fetchOhlcv.mock?.calls.length)

    const { container } = render(<ChartView />)

    console.log('=== AFTER RENDER ===')
    console.log('fetchOhlcv calls after render:', fetchOhlcv.mock?.calls.length)
    
    // Wait for assets to load
    await waitFor(() => {
      expect(screen.getByTestId('asset-option-yfinance:AAUC.TO')).toBeInTheDocument()
    })

    console.log('=== AFTER ASSETS LOADED ===')
    console.log('fetchOhlcv calls:', fetchOhlcv.mock?.calls.length)

    // Select AAUC.TO
    await act(async () => {
      fireEvent.click(screen.getByTestId('asset-option-yfinance:AAUC.TO'))
    })

    console.log('=== AFTER CLICK ===')
    console.log('fetchOhlcv calls:', fetchOhlcv.mock?.calls.length)
    console.log('fetchOhlcv last call:', fetchOhlcv.mock?.calls[fetchOhlcv.mock?.calls.length - 1])
    console.log('error element:', screen.queryByTestId('assets-error'))
    
    // The error should be in the DOM now
    const errorEl = screen.queryByTestId('assets-error')
    console.log('errorEl:', errorEl?.textContent || 'null')
    
    expect(errorEl).toBeInTheDocument()
    expect(errorEl?.textContent).toContain('ASSET_NOT_FOUND')
  })
})
