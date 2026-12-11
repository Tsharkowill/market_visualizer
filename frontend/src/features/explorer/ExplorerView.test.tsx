/**
 * ExplorerView tests — mocked API integration tests.
 * Uses real timers with async/await for predictable debounce timing.
 */
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ExplorerView } from './ExplorerView'

// ── Helpers ──────────────────────────────────────────────────────────────────

/**
 * Wait for the debounced fetch to complete.
 * The component uses a 250ms debounce, so we wait 300ms.
 */
function waitDebounce() {
  return act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 300))
  })
}

// ── Mocks ────────────────────────────────────────────────────────────────────

const mockFetchAssetsFiltered = vi.fn()
const mockFetchTags = vi.fn()
const mockFetchCollections = vi.fn()
const mockCreateTag = vi.fn()
const mockCreateCollection = vi.fn()
const mockAssignTagToAsset = vi.fn()
const mockAddAssetToCollection = vi.fn()

vi.mock('../../api/client', () => ({
  fetchAssetsFiltered: (...args: unknown[]) => mockFetchAssetsFiltered(...args),
  fetchTags: (...args: unknown[]) => mockFetchTags(...args),
  fetchCollections: (...args: unknown[]) => mockFetchCollections(...args),
  createTag: (...args: unknown[]) => mockCreateTag(...args),
  createCollection: (...args: unknown[]) => mockCreateCollection(...args),
  assignTagToAsset: (...args: unknown[]) => mockAssignTagToAsset(...args),
  addAssetToCollection: (...args: unknown[]) => mockAddAssetToCollection(...args),
}))

const TEST_ASSETS = [
  { asset_id: 'yfinance:AAPL', provider_symbol: 'AAPL', dataset_id: 'yfinance-eq-ohlcv', latest_snapshot_row_count: 5000 },
  { asset_id: 'yfinance:MSFT', provider_symbol: 'MSFT', dataset_id: 'yfinance-eq-ohlcv', latest_snapshot_row_count: 4800 },
  { asset_id: 'yfinance:GOOGL', provider_symbol: 'GOOGL', dataset_id: 'yfinance-eq-ohlcv', latest_snapshot_row_count: 4600 },
]

const TEST_TAGS = [
  { id: 'tech-stocks', name: 'Tech Stocks', slug: 'tech-stocks', description: 'Technology sector' },
  { id: 'dividend', name: 'Dividend', slug: 'dividend', description: 'Dividend paying' },
]

const TEST_COLLECTIONS = [
  { id: 'col-1', name: 'Watchlist', description: null, created_at: '2024-01-01T00:00:00Z', updated_at: '2024-01-01T00:00:00Z' },
]

beforeEach(() => {
  vi.clearAllMocks()
  mockFetchTags.mockResolvedValue(TEST_TAGS)
  mockFetchCollections.mockResolvedValue(TEST_COLLECTIONS)
  mockFetchAssetsFiltered.mockResolvedValue({
    assets: TEST_ASSETS,
    pagination: { total: 3, page: 1, per_page: 50 },
  })
  mockCreateTag.mockResolvedValue({ id: 'new-tag', name: 'New Tag', slug: 'new-tag', description: null })
  mockCreateCollection.mockResolvedValue({ id: 'col-2', name: 'New Collection', description: null, created_at: '2024-01-02T00:00:00Z', updated_at: '2024-01-02T00:00:00Z' })
  mockAssignTagToAsset.mockResolvedValue({ asset_id: 'yfinance:AAPL', tag_id: 'new-tag', created_at: '2024-01-02T00:00:00Z' })
  mockAddAssetToCollection.mockResolvedValue({ asset_id: 'yfinance:AAPL', position: 0, added_at: '2024-01-02T00:00:00Z' })
})

// ── Tests ────────────────────────────────────────────────────────────────────

describe('ExplorerView', () => {
  it('renders the explorer view with search input', async () => {
    render(<ExplorerView />)
    expect(screen.getByTestId('explorer-view')).toBeInTheDocument()
    expect(screen.getByTestId('explorer-search-input')).toBeInTheDocument()
    expect(screen.getByText('Market Explorer')).toBeInTheDocument()
    // Render table even before data loads
    expect(screen.getByTestId('asset-table')).toBeInTheDocument()
  })

  it('loads and displays assets after initial fetch', async () => {
    render(<ExplorerView />)
    await waitDebounce()
    await waitFor(() => {
      expect(screen.getByTestId('asset-row-yfinance:AAPL')).toBeInTheDocument()
    })
  })

  it('calls fetchAssetsFiltered with default params on mount', async () => {
    render(<ExplorerView />)
    await waitDebounce()
    await waitFor(() => {
      expect(mockFetchAssetsFiltered).toHaveBeenCalled()
    })
    const call = mockFetchAssetsFiltered.mock.calls[0][0]
    expect(call.limit).toBe(50)
    expect(call.offset).toBe(0)
  })

  it('searches assets when user types', async () => {
    render(<ExplorerView />)
    await waitDebounce()

    const searchInput = screen.getByTestId('explorer-search-input')
    fireEvent.change(searchInput, { target: { value: 'AAPL' } })

    await waitDebounce()
    await waitFor(() => {
      expect(mockFetchAssetsFiltered).toHaveBeenLastCalledWith(
        expect.objectContaining({ q: 'AAPL' }),
      )
    })
  })

  it('applies exchange filter', async () => {
    render(<ExplorerView />)
    await waitDebounce()

    // Open classification filters
    const classButton = screen.getByText(/Classifications/)
    fireEvent.click(classButton)
    await waitFor(() => {
      expect(screen.getByTestId('classification-filters')).toBeInTheDocument()
    })

    // Click NYSE filter
    const nyseChip = screen.getByTestId('filter-chip-nyse')
    fireEvent.click(nyseChip)

    await waitDebounce()
    await waitFor(() => {
      expect(mockFetchAssetsFiltered).toHaveBeenLastCalledWith(
        expect.objectContaining({ exchange: 'NYSE' }),
      )
    })
  })

  it('applies currency filter', async () => {
    render(<ExplorerView />)
    await waitDebounce()

    const classButton = screen.getByText(/Classifications/)
    fireEvent.click(classButton)
    await waitFor(() => {
      expect(screen.getByTestId('classification-filters')).toBeInTheDocument()
    })

    const usdChip = screen.getByTestId('filter-chip-usd')
    fireEvent.click(usdChip)

    await waitDebounce()
    await waitFor(() => {
      expect(mockFetchAssetsFiltered).toHaveBeenLastCalledWith(
        expect.objectContaining({ currency: 'USD' }),
      )
    })
  })

  it('applies tag filter', async () => {
    render(<ExplorerView />)
    await waitDebounce()

    // Open tags
    const tagsButton = screen.getByText(/Tags/)
    fireEvent.click(tagsButton)
    await waitFor(() => {
      expect(screen.getByTestId('tag-filters')).toBeInTheDocument()
    })

    // Click tag filter
    const techChip = screen.getByTestId('filter-chip-tech-stocks')
    fireEvent.click(techChip)

    await waitDebounce()
    await waitFor(() => {
      expect(mockFetchAssetsFiltered).toHaveBeenLastCalledWith(
        expect.objectContaining({ tag_slugs: 'tech-stocks' }),
      )
    })
  })

  it('applies collection filter', async () => {
    render(<ExplorerView />)
    await waitDebounce()

    // Open collections
    const collButton = screen.getByText(/Collections/)
    fireEvent.click(collButton)
    await waitFor(() => {
      expect(screen.getByTestId('collection-filters')).toBeInTheDocument()
    })

    // Click collection filter
    const watchlistChip = screen.getByTestId('filter-chip-watchlist')
    fireEvent.click(watchlistChip)

    await waitDebounce()
    await waitFor(() => {
      expect(mockFetchAssetsFiltered).toHaveBeenLastCalledWith(
        expect.objectContaining({ collection_id: 'col-1' }),
      )
    })
  })

  it('selects and deselects individual assets', async () => {
    render(<ExplorerView />)
    await waitDebounce()
    await waitFor(() => {
      expect(screen.getByTestId('asset-row-yfinance:AAPL')).toBeInTheDocument()
    })

    // Click checkbox
    const checkbox = screen.getByTestId('asset-checkbox-yfinance:AAPL')
    fireEvent.click(checkbox)

    // Selection info should appear
    await waitFor(() => {
      expect(screen.getByTestId('selection-info')).toBeInTheDocument()
      expect(screen.getByText('1 asset selected')).toBeInTheDocument()
    })

    // Click again to deselect
    fireEvent.click(checkbox)
    await waitFor(() => {
      expect(screen.queryByTestId('selection-info')).not.toBeInTheDocument()
    })
  })

  it('shows add-to-collection dialog when selection exists', async () => {
    render(<ExplorerView />)
    await waitDebounce()
    await waitFor(() => {
      expect(screen.getByTestId('asset-row-yfinance:AAPL')).toBeInTheDocument()
    })

    // Select an asset
    const checkbox = screen.getByTestId('asset-checkbox-yfinance:AAPL')
    fireEvent.click(checkbox)

    await waitFor(() => {
      expect(screen.getByTestId('btn-add-to-collection')).toBeInTheDocument()
    })

    // Click add to collection
    fireEvent.click(screen.getByTestId('btn-add-to-collection'))
    await waitFor(() => {
      expect(screen.getByTestId('add-to-collection-dialog')).toBeInTheDocument()
    })
  })

  it('shows create-tag dialog when clicking +Tag button', async () => {
    render(<ExplorerView />)
    await waitDebounce()
    await waitFor(() => {
      expect(screen.getByTestId('asset-row-yfinance:AAPL')).toBeInTheDocument()
    })

    // Click +Tag button
    fireEvent.click(screen.getByTestId('btn-add-tag-yfinance:AAPL'))
    await waitFor(() => {
      expect(screen.getByTestId('create-tag-dialog')).toBeInTheDocument()
    })

    expect(screen.getByTestId('tag-name-input')).toBeInTheDocument()
  })

  it('shows active filter pills', async () => {
    render(<ExplorerView />)
    await waitDebounce()

    // Apply an exchange filter
    const classButton = screen.getByText(/Classifications/)
    fireEvent.click(classButton)
    await waitFor(() => {
      expect(screen.getByTestId('classification-filters')).toBeInTheDocument()
    })

    const nyseChip = screen.getByTestId('filter-chip-nyse')
    fireEvent.click(nyseChip)

    await waitDebounce()
    await waitFor(() => {
      expect(screen.getByTestId('active-filters')).toBeInTheDocument()
    })

    // Check that a filter pill is shown
    expect(screen.getByText('Exchange: NYSE')).toBeInTheDocument()
  })

  it('loads more assets button appears when results exceed page size', async () => {
    mockFetchAssetsFiltered
      .mockResolvedValueOnce({
        assets: TEST_ASSETS.slice(0, 2),
        pagination: { total: 200, limit: 50, offset: 0, has_more: true },
      })
      .mockResolvedValueOnce({
        assets: TEST_ASSETS.slice(2, 4),
        pagination: { total: 200, limit: 50, offset: 50, has_more: true },
      })
    render(<ExplorerView />)
    await waitDebounce()

    await waitFor(() => {
      expect(screen.getByTestId('btn-load-more')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByTestId('btn-load-more'))
    await waitFor(() => {
      expect(mockFetchAssetsFiltered).toHaveBeenLastCalledWith(
        expect.objectContaining({ offset: 50 }),
      )
    })
  })

  it('shows empty state when no assets match', async () => {
    mockFetchAssetsFiltered.mockResolvedValue({
      assets: [],
      pagination: { total: 0, page: 1, per_page: 50 },
    })
    render(<ExplorerView />)
    await waitDebounce()

    await waitFor(() => {
      expect(screen.getByTestId('explorer-empty')).toBeInTheDocument()
    })
  })

  it('calls fetchAssetsFiltered with combined filters', async () => {
    render(<ExplorerView />)
    await waitDebounce()

    // Apply multiple filters
    const searchInput = screen.getByTestId('explorer-search-input')
    fireEvent.change(searchInput, { target: { value: 'AAPL' } })

    const classButton = screen.getByText(/Classifications/)
    fireEvent.click(classButton)
    await waitFor(() => {
      expect(screen.getByTestId('classification-filters')).toBeInTheDocument()
    })

    const usdChip = screen.getByTestId('filter-chip-usd')
    fireEvent.click(usdChip)

    const tagsButton = screen.getByText(/Tags/)
    fireEvent.click(tagsButton)
    await waitFor(() => {
      expect(screen.getByTestId('tag-filters')).toBeInTheDocument()
    })

    const techChip = screen.getByTestId('filter-chip-tech-stocks')
    fireEvent.click(techChip)

    await waitDebounce()
    await waitFor(() => {
      expect(mockFetchAssetsFiltered).toHaveBeenLastCalledWith(
        expect.objectContaining({
          q: 'AAPL',
          currency: 'USD',
          tag_slugs: 'tech-stocks',
        }),
      )
    })
  })

  it('clears all filters when search is cleared', async () => {
    render(<ExplorerView />)
    await waitDebounce()

    // Clear the search
    const searchInput = screen.getByTestId('explorer-search-input')
    fireEvent.change(searchInput, { target: { value: '' } })
    await waitDebounce()
    await waitFor(() => {
      expect(mockFetchAssetsFiltered).toHaveBeenLastCalledWith(
        expect.objectContaining({ q: undefined }),
      )
    })
  })
})
