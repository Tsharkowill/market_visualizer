import { render, screen, fireEvent, waitFor, act } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { ChartView } from './ChartView'
import { SearchableAssetSelector } from './SearchableAssetSelector'
import { DateRangeControls } from './DateRangeControls'
import { AssetContextHeader } from './AssetContextHeader'
import type { AssetInfo, OHLCVResponse, DatasetDetail } from '../../api/client'

// ── Mock data ────────────────────────────────────────────────────────────────

const MOCK_ASSETS: AssetInfo[] = [
  {
    asset_id: 'yfinance:AAPL',
    provider_symbol: 'AAPL',
    dataset_id: 'yfinance-eq-ohlcv',
    latest_snapshot_date: '2025-01-15',
    latest_snapshot_row_count: 7000,
  },
  {
    asset_id: 'yfinance:MSFT',
    provider_symbol: 'MSFT',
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

const MOCK_DATASET_DETAIL: DatasetDetail = {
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
  total_assets: 3,
  total_tickers_scanned: 3,
  empty_tickers: 0,
  snapshots_discovered: 3,
  diagnostics_summary: {},
}

function makeOhlcvResponse(assetId: string, barCount = 3): OHLCVResponse {
  const isTO = assetId.includes('.TO')
  const providerSymbol = assetId.includes(':') ? assetId.split(':')[1] : assetId
  const bars = Array.from({ length: barCount }, (_, i) => ({
    trading_date: `2024-06-${String(3 + i).padStart(2, '0')}`,
    open: 100 + i,
    high: 102 + i,
    low: 99 + i,
    close: 101 + i * 0.5,
    volume: 50_000_000 + i * 5_000_000,
    dividends: i === 2 ? 0.25 : 0,
    stock_splits: 0,
  }))
  return {
    asset_id: assetId,
    provider_symbol: providerSymbol,
    dataset_id: 'yfinance-eq-ohlcv',
    frequency: '1d',
    price_adjustment: 'split_and_dividend_adjusted',
    currency: isTO ? 'CAD' : 'USD',
    exchange_timezone: 'America/New_York',
    bars,
    coverage: {
      row_count: barCount,
      coverage_start: '2024-06-03',
      coverage_end: barCount > 1 ? '2024-06-05' : '2024-06-03',
      snapshot_date: '2025-01-15',
      truncated: false,
    },
  }
}

// ── SearchableAssetSelector tests ────────────────────────────────────────────

describe('SearchableAssetSelector', () => {
  it('displays all assets when no query', () => {
    render(
      <SearchableAssetSelector
        assets={MOCK_ASSETS}
        selected={null}
        onSelect={() => {}}
      />,
    )
    expect(screen.getByTestId('asset-option-yfinance:AAPL')).toBeInTheDocument()
    expect(screen.getByTestId('asset-option-yfinance:MSFT')).toBeInTheDocument()
    expect(screen.getByTestId('asset-option-yfinance:AAUC.TO')).toBeInTheDocument()
  })

  it('filters assets by query', () => {
    render(
      <SearchableAssetSelector
        assets={MOCK_ASSETS}
        selected={null}
        onSelect={() => {}}
      />,
    )
    const input = screen.getByTestId('asset-search-input')
    fireEvent.change(input, { target: { value: 'AAPL' } })
    expect(screen.getByTestId('asset-option-yfinance:AAPL')).toBeInTheDocument()
    expect(screen.queryByTestId('asset-option-yfinance:MSFT')).not.toBeInTheDocument()
    expect(screen.queryByTestId('asset-option-yfinance:AAUC.TO')).not.toBeInTheDocument()
  })

  it('selects an asset and calls onSelect', () => {
    const onSelect = vi.fn()
    render(
      <SearchableAssetSelector
        assets={MOCK_ASSETS}
        selected={null}
        onSelect={onSelect}
      />,
    )
    const button = screen.getByTestId('asset-option-yfinance:MSFT')
    fireEvent.click(button)
    expect(onSelect).toHaveBeenCalledWith(MOCK_ASSETS[1])
  })

  it('shows "No matching assets" when query has no results', () => {
    render(
      <SearchableAssetSelector
        assets={MOCK_ASSETS}
        selected={null}
        onSelect={() => {}}
      />,
    )
    const input = screen.getByTestId('asset-search-input')
    fireEvent.change(input, { target: { value: 'XYZXYZ' } })
    expect(screen.getByTestId('asset-no-results')).toBeInTheDocument()
  })

  it('highlights the selected asset', () => {
    render(
      <SearchableAssetSelector
        assets={MOCK_ASSETS}
        selected={MOCK_ASSETS[0]}
        onSelect={() => {}}
      />,
    )
    const selectedBtn = screen.getByTestId('asset-option-yfinance:AAPL')
    expect(selectedBtn).toHaveStyle({ background: '#e0f2fe' })
  })
})

// ── DateRangeControls tests ──────────────────────────────────────────────────

describe('DateRangeControls', () => {
  it('renders date inputs and presets', () => {
    render(
      <DateRangeControls
        startDate="2024-01-01"
        endDate="2024-12-31"
        onStartDateChange={() => {}}
        onEndDateChange={() => {}}
        onPresetSelect={() => {}}
      />,
    )
    expect(screen.getByTestId('date-start-input')).toHaveValue('2024-01-01')
    expect(screen.getByTestId('date-end-input')).toHaveValue('2024-12-31')
    expect(screen.getByTestId('date-preset-1y')).toBeInTheDocument()
    expect(screen.getByTestId('date-preset-5y')).toBeInTheDocument()
    expect(screen.getByTestId('date-preset-max')).toBeInTheDocument()
  })

  it('calls onStartDateChange when start date changes', () => {
    const onChange = vi.fn()
    render(
      <DateRangeControls
        startDate="2024-01-01"
        endDate="2024-12-31"
        onStartDateChange={onChange}
        onEndDateChange={() => {}}
        onPresetSelect={() => {}}
      />,
    )
    const input = screen.getByTestId('date-start-input')
    fireEvent.change(input, { target: { value: '2023-06-01' } })
    expect(onChange).toHaveBeenCalledWith('2023-06-01')
  })

  it('calls onEndDateChange when end date changes', () => {
    const onChange = vi.fn()
    render(
      <DateRangeControls
        startDate="2024-01-01"
        endDate="2024-12-31"
        onStartDateChange={() => {}}
        onEndDateChange={onChange}
        onPresetSelect={() => {}}
      />,
    )
    const input = screen.getByTestId('date-end-input')
    fireEvent.change(input, { target: { value: '2025-06-30' } })
    expect(onChange).toHaveBeenCalledWith('2025-06-30')
  })

  it('calls onPresetSelect when preset is clicked', () => {
    const onPreset = vi.fn()
    render(
      <DateRangeControls
        startDate="2024-01-01"
        endDate="2024-12-31"
        onStartDateChange={() => {}}
        onEndDateChange={() => {}}
        onPresetSelect={onPreset}
      />,
    )
    fireEvent.click(screen.getByTestId('date-preset-5y'))
    expect(onPreset).toHaveBeenCalledWith('5y')
  })
})

// ── AssetContextHeader tests ─────────────────────────────────────────────────

describe('AssetContextHeader', () => {
  it('renders context fields for an OHLCV response', () => {
    const mockData = makeOhlcvResponse('yfinance:AAPL', 100)
    render(<AssetContextHeader data={mockData} datasetInfo={MOCK_DATASET_DETAIL} />)
    expect(screen.getByTestId('asset-context-header')).toBeInTheDocument()
    expect(screen.getByText('yfinance:AAPL')).toBeInTheDocument()
    expect(screen.getByText('AAPL')).toBeInTheDocument()
    expect(screen.getByText('yfinance-eq-ohlcv')).toBeInTheDocument()
    expect(screen.getByText('1d')).toBeInTheDocument()
    expect(screen.getByText('USD')).toBeInTheDocument()
    expect(screen.getByText('100')).toBeInTheDocument()
  })

  it('renders nothing when both data and datasetInfo are null', () => {
    render(<AssetContextHeader data={null} datasetInfo={null} />)
    expect(screen.queryByTestId('asset-context-header')).not.toBeInTheDocument()
  })
})

// ── ChartView integration tests ──────────────────────────────────────────────

// Mock the API client module
vi.mock('../../api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../api/client')>()
  return {
    ...actual,
    fetchAssets: vi.fn(),
    fetchDatasetDetail: vi.fn(),
    fetchOhlcv: vi.fn(),
  }
})

// Import the mocked functions
const { fetchAssets, fetchDatasetDetail, fetchOhlcv } = await import('../../api/client')

describe('ChartView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders the search prompt when no asset is selected', async () => {
    vi.mocked(fetchAssets).mockResolvedValue({
      assets: MOCK_ASSETS,
      pagination: { total: 3, limit: 1000, offset: 0, has_more: false },
    })
    vi.mocked(fetchDatasetDetail).mockResolvedValue(MOCK_DATASET_DETAIL)

    render(<ChartView />)

    await waitFor(() => {
      expect(screen.getByTestId('chart-prompt')).toBeInTheDocument()
    })
  })

  it('selects an asset and fetches OHLCV data', async () => {
    vi.mocked(fetchAssets).mockResolvedValue({
      assets: MOCK_ASSETS,
      pagination: { total: 3, limit: 1000, offset: 0, has_more: false },
    })
    vi.mocked(fetchDatasetDetail).mockResolvedValue(MOCK_DATASET_DETAIL)
    vi.mocked(fetchOhlcv).mockResolvedValue(makeOhlcvResponse('yfinance:AAPL'))

    render(<ChartView />)

    // Wait for assets to load
    await waitFor(() => {
      expect(screen.getByTestId('asset-option-yfinance:AAPL')).toBeInTheDocument()
    })

    // Select AAPL
    await act(async () => {
      fireEvent.click(screen.getByTestId('asset-option-yfinance:AAPL'))
    })

    // Should show the context header (data + datasetInfo both set) and pass expected args
    await waitFor(() => {
      expect(screen.getByTestId('asset-context-header')).toBeInTheDocument()
    })
    expect(fetchOhlcv).toHaveBeenCalledWith('yfinance:AAPL', {
      dataset_id: 'yfinance-eq-ohlcv',
      start_date: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/),
      end_date: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/),
    })
  })

  it('ignores stale out-of-order fetchOhlcv responses', async () => {
    vi.mocked(fetchAssets).mockResolvedValue({
      assets: MOCK_ASSETS,
      pagination: { total: 3, limit: 1000, offset: 0, has_more: false },
    })
    vi.mocked(fetchDatasetDetail).mockResolvedValue(MOCK_DATASET_DETAIL)

    let resolveFirst!: (val: OHLCVResponse) => void
    let resolveSecond!: (val: OHLCVResponse) => void
    vi.mocked(fetchOhlcv)
      .mockImplementationOnce(
        () =>
          new Promise<OHLCVResponse>((r) => {
            resolveFirst = r
          }),
      )
      .mockImplementationOnce(
        () =>
          new Promise<OHLCVResponse>((r) => {
            resolveSecond = r
          }),
      )

    render(<ChartView />)
    await waitFor(() => {
      expect(screen.getByTestId('asset-option-yfinance:AAPL')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByTestId('asset-option-yfinance:AAPL'))
    fireEvent.click(screen.getByTestId('asset-option-yfinance:MSFT'))

    await act(async () => {
      resolveSecond(makeOhlcvResponse('yfinance:MSFT'))
    })
    await waitFor(() => {
      expect(screen.getByTestId('asset-context-header')).toHaveTextContent('yfinance:MSFT')
    })

    await act(async () => {
      resolveFirst(makeOhlcvResponse('yfinance:AAPL'))
    })
    expect(screen.getByTestId('asset-context-header')).toHaveTextContent('yfinance:MSFT')
    expect(screen.getByTestId('asset-context-header')).not.toHaveTextContent('yfinance:AAPL')
  })

  it('shows "No data available" for empty OHLCV range', async () => {
    vi.mocked(fetchAssets).mockResolvedValue({
      assets: MOCK_ASSETS,
      pagination: { total: 3, limit: 1000, offset: 0, has_more: false },
    })
    vi.mocked(fetchDatasetDetail).mockResolvedValue(MOCK_DATASET_DETAIL)
    vi.mocked(fetchOhlcv).mockResolvedValue({
      asset_id: 'yfinance:AAPL',
      provider_symbol: 'AAPL',
      dataset_id: 'yfinance-eq-ohlcv',
      frequency: '1d',
      price_adjustment: 'split_and_dividend_adjusted',
      currency: 'USD',
      exchange_timezone: 'America/New_York',
      bars: [],
      coverage: {
        row_count: 0,
        coverage_start: null,
        coverage_end: null,
        snapshot_date: '2025-01-15',
        truncated: false,
      },
    })

    render(<ChartView />)

    await waitFor(() => {
      expect(screen.getByTestId('asset-option-yfinance:AAPL')).toBeInTheDocument()
    })

    await act(async () => {
      fireEvent.click(screen.getByTestId('asset-option-yfinance:AAPL'))
    })

    await waitFor(() => {
      const noDataEl = screen.queryByTestId('chart-no-data')
      expect(noDataEl).toBeInTheDocument()
    })
  })

  it('shows error when OHLCV API rejects', async () => {
    vi.mocked(fetchAssets).mockResolvedValue({
      assets: MOCK_ASSETS,
      pagination: { total: 3, limit: 1000, offset: 0, has_more: false },
    })
    vi.mocked(fetchDatasetDetail).mockResolvedValue(MOCK_DATASET_DETAIL)
    vi.mocked(fetchOhlcv).mockRejectedValue(new Error('[ASSET_NOT_FOUND] Asset not found'))

    render(<ChartView />)

    await waitFor(() => {
      expect(screen.getByTestId('asset-option-yfinance:AAUC.TO')).toBeInTheDocument()
    })

    await act(async () => {
      fireEvent.click(screen.getByTestId('asset-option-yfinance:AAUC.TO'))
    })

    // Error message should be visible
    await waitFor(() => {
      expect(screen.getByText(/Asset not found/)).toBeInTheDocument()
    })
  })

  it('supports date preset selection triggering a new fetch', async () => {
    let callCount = 0
    vi.mocked(fetchAssets).mockResolvedValue({
      assets: MOCK_ASSETS,
      pagination: { total: 3, limit: 1000, offset: 0, has_more: false },
    })
    vi.mocked(fetchDatasetDetail).mockResolvedValue(MOCK_DATASET_DETAIL)
    vi.mocked(fetchOhlcv).mockImplementation(async () => {
      callCount++
      return makeOhlcvResponse('yfinance:AAPL')
    })

    render(<ChartView />)

    // Wait for assets to load
    await waitFor(() => {
      expect(screen.getByTestId('asset-option-yfinance:AAPL')).toBeInTheDocument()
    })

    // Select AAPL
    await act(async () => {
      fireEvent.click(screen.getByTestId('asset-option-yfinance:AAPL'))
    })

    // Wait for initial OHLCV fetch
    await waitFor(() => {
      expect(callCount).toBeGreaterThanOrEqual(1)
    })

    const initialCount = callCount

    // Click 5Y preset
    await act(async () => {
      fireEvent.click(screen.getByTestId('date-preset-5y'))
    })

    // Should have triggered a second OHLCV fetch with the new date range
    await waitFor(() => {
      expect(callCount).toBeGreaterThan(initialCount)
    })
  })

  it('renders a .TO asset and shows CAD currency in context header', async () => {
    vi.mocked(fetchAssets).mockResolvedValue({
      assets: MOCK_ASSETS,
      pagination: { total: 3, limit: 1000, offset: 0, has_more: false },
    })
    vi.mocked(fetchDatasetDetail).mockResolvedValue(MOCK_DATASET_DETAIL)
    vi.mocked(fetchOhlcv).mockImplementation(async (assetId: string) => {
      return makeOhlcvResponse(assetId)
    })

    render(<ChartView />)

    await waitFor(() => {
      expect(screen.getByTestId('asset-option-yfinance:AAUC.TO')).toBeInTheDocument()
    })

    await act(async () => {
      fireEvent.click(screen.getByTestId('asset-option-yfinance:AAUC.TO'))
    })

    await waitFor(() => {
      expect(screen.getByTestId('asset-context-header')).toBeInTheDocument()
      expect(screen.getByText('CAD')).toBeInTheDocument()
    })
  })
})
