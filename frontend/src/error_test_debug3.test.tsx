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

describe('Error test debug 3', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('shows error when OHLCV API rejects', async () => {
    const mockError = new Error('[ASSET_NOT_FOUND] Asset not found')
    let caughtError: Error | null = null
    
    // Set up mock with a wrapper that logs
    fetchOhlcv.mockImplementation(async (...args: any[]) => {
      console.log('fetchOhlcv called with:', args)
      try {
        throw mockError
      } catch (e) {
        caughtError = e as Error
        console.log('throwing error:', (e as Error).message)
        throw e
      }
    })
    
    fetchAssets.mockResolvedValue({
      assets: MOCK_ASSETS,
      pagination: { total: 1, limit: 1000, offset: 0, has_more: false },
    })
    fetchDatasetDetail.mockResolvedValue(MOCK_DATASET_DETAIL)

    const { container } = render(<ChartView />)

    // Wait for assets to load
    await waitFor(() => {
      expect(screen.getByTestId('asset-option-yfinance:AAUC.TO')).toBeInTheDocument()
    })

    // Select AAUC.TO
    await act(async () => {
      fireEvent.click(screen.getByTestId('asset-option-yfinance:AAUC.TO'))
    })

    console.log('After click, caughtError:', caughtError?.message)
    console.log('After click, fetchOhlcv calls:', fetchOhlcv.mock?.calls.length)
    console.log('After click, error element:', screen.queryByTestId('assets-error')?.textContent || 'null')

    // Give React time to process the error state
    await act(async () => {
      await Promise.resolve()
    })
    
    console.log('After act Promise.resolve, error element:', screen.queryByTestId('assets-error')?.textContent || 'null')

    // Wait for error state to settle
    await waitFor(() => {
      const el = screen.queryByTestId('assets-error')
      console.log('waitFor found error:', el?.textContent || 'null')
      expect(el).toBeInTheDocument()
    }, { timeout: 3000 })
  })
})
