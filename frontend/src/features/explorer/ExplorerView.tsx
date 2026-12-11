/**
 * Market Explorer — initial asset discovery view.
 *
 * Features:
 * - Bounded search with pagination
 * - Classification filters (exchange, currency, country)
 * - Custom tag filters (AND logic)
 * - Collection filter
 * - Add selected assets to collections
 */
import { useState, useEffect, useCallback, useMemo, useRef } from 'react'
import {
  fetchAssetsFiltered,
  fetchTags,
  fetchCollections,
  createTag,
  createCollection,
  assignTagToAsset,
  addAssetToCollection,
  type AssetInfo,
  type Tag,
  type Collection,
} from '../../api/client'
import { FilterBar } from './FilterBar'
import { AssetTable } from './AssetTable'
import { CreateTagDialog, type TagDialogState } from './CreateTagDialog'
import { AddToCollectionDialog, type CollectionDialogState } from './AddToCollectionDialog'

const DEFAULT_DATASET_ID = 'yfinance-eq-ohlcv'
const PAGE_SIZE = 50

interface ExplorerViewState {
  assets: AssetInfo[]
  total: number
  isLoading: boolean
  error: string | null
  selectedAssets: Set<string>
  hasMore: boolean
  page: number
}

export function ExplorerView() {
  // ── Filter state ──────────────────────────────────────────────────────────
  const [searchQuery, setSearchQuery] = useState('')
  const [activeExchange, setActiveExchange] = useState<string | null>(null)
  const [activeCurrency, setActiveCurrency] = useState<string | null>(null)
  const [activeCountry, setActiveCountry] = useState<string | null>(null)
  const [activeTagSlugs, setActiveTagSlugs] = useState<string[]>([])
  const [activeCollectionId, setActiveCollectionId] = useState<string | null>(null)

  // ── Data state ────────────────────────────────────────────────────────────
  const [viewState, setViewState] = useState<ExplorerViewState>({
    assets: [],
    total: 0,
    isLoading: true,
    error: null,
    selectedAssets: new Set(),
    hasMore: true,
    page: 0,
  })
  const [allTags, setAllTags] = useState<Tag[]>([])
  const [allCollections, setAllCollections] = useState<Collection[]>([])

  // ── Dialog state ──────────────────────────────────────────────────────────
  const [tagDialog, setTagDialog] = useState<TagDialogState>({ open: false, assetId: null })
  const [collectionDialog, setCollectionDialog] = useState<CollectionDialogState>({ open: false, assetIds: [] })

  // ── Debounce ref ──────────────────────────────────────────────────────────
  const searchTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const isMountedRef = useRef(true)

  useEffect(() => {
    isMountedRef.current = true
    return () => {
      isMountedRef.current = false
      if (searchTimerRef.current) clearTimeout(searchTimerRef.current)
    }
  }, [])

  // ── Load tags & collections on mount ──────────────────────────────────────
  useEffect(() => {
    let cancelled = false
    const loadMetadata = async () => {
      try {
        const [tags, collections] = await Promise.all([fetchTags(), fetchCollections()])
        if (cancelled) return
        setAllTags(tags)
        setAllCollections(collections)
      } catch {
        // Non-fatal: explorer works without tags/collections
      }
    }
    loadMetadata()
    return () => { cancelled = true }
  }, [])

  // ── Fetch assets ──────────────────────────────────────────────────────────
  const requestIdRef = useRef(0)

  const fetchAssets = useCallback(async (page: number) => {
    if (searchTimerRef.current) clearTimeout(searchTimerRef.current)
    const requestId = ++requestIdRef.current
    if (page !== 0) {
      // For page navigation (not initial search), show loading
      setViewState((prev) => ({ ...prev, isLoading: true, page }))
    } else {
      setViewState((prev) => ({ ...prev, isLoading: true, page: 0, selectedAssets: new Set() }))
    }

    try {
      const resp = await fetchAssetsFiltered({
        dataset_id: DEFAULT_DATASET_ID,
        q: searchQuery.trim() || undefined,
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
        exchange: activeExchange,
        currency: activeCurrency,
        country: activeCountry,
        tag_slugs: activeTagSlugs.length > 0 ? activeTagSlugs.join(',') : undefined,
        collection_id: activeCollectionId,
      })
      if (!isMountedRef.current || requestId !== requestIdRef.current) return
      setViewState((prev) => {
        const total = typeof resp.pagination?.total === 'number'
          ? resp.pagination.total
          : resp.assets.length
        const hasMore =
          typeof resp.pagination?.has_more === 'boolean'
            ? resp.pagination.has_more
            : (page + 1) * PAGE_SIZE < total
        let nextAssets = resp.assets
        if (page !== 0) {
          const seen = new Set(prev.assets.map((a) => a.asset_id))
          nextAssets = [...prev.assets, ...resp.assets.filter((a) => !seen.has(a.asset_id))]
        }
        return {
          ...prev,
          assets: nextAssets,
          total,
          hasMore,
          isLoading: false,
          error: null,
        }
      })
    } catch (err) {
      if (!isMountedRef.current || requestId !== requestIdRef.current) return
      setViewState((prev) => ({
        ...prev,
        isLoading: false,
        error: err instanceof Error ? err.message : 'Failed to load assets',
        total: prev.total,
      }))
    }
  }, [searchQuery, activeExchange, activeCurrency, activeCountry, activeTagSlugs, activeCollectionId])

  // Debounce search queries
  useEffect(() => {
    searchTimerRef.current = setTimeout(() => {
      fetchAssets(0)
    }, 250)
    return () => {
      if (searchTimerRef.current) clearTimeout(searchTimerRef.current)
    }
  }, [fetchAssets])

  // ── Asset selection ───────────────────────────────────────────────────────
  const toggleAssetSelection = useCallback((assetId: string) => {
    setViewState((prev) => {
      const next = new Set(prev.selectedAssets)
      next.has(assetId) ? next.delete(assetId) : next.add(assetId)
      return { ...prev, selectedAssets: next }
    })
  }, [])

  const clearSelection = useCallback(() => {
    setViewState((prev) => ({ ...prev, selectedAssets: new Set() }))
  }, [])

  // ── Tag creation & assignment ─────────────────────────────────────────────
  const handleCreateTag = useCallback(
    async (name: string, assetId: string) => {
      const tag = await createTag(name)
      await assignTagToAsset(assetId, tag.id)
      // Refresh tags and asset list
      const tags = await fetchTags()
      setAllTags(tags)
      fetchAssets(0)
    },
    [fetchAssets],
  )

  const handleAssignExistingTag = useCallback(
    async (tagId: string, assetId: string) => {
      await assignTagToAsset(assetId, tagId)
      fetchAssets(0)
    },
    [fetchAssets],
  )

  // ── Collection creation ───────────────────────────────────────────────────
  const handleAddToCollection = useCallback(
    async (assetIds: string[], collectionId: string) => {
      for (const id of assetIds) {
        await addAssetToCollection(collectionId, id)
      }
      // Show success — selection cleared
      setViewState((prev) => ({ ...prev, selectedAssets: new Set() }))
      setCollectionDialog({ open: false, assetIds: [] })
    },
    [],
  )

  const handleCreateAndAdd = useCallback(
    async (name: string, assetIds: string[]) => {
      const collection = await createCollection(name)
      for (const id of assetIds) {
        await addAssetToCollection(collection.id, id)
      }
      // Refresh collections
      const collections = await fetchCollections()
      setAllCollections(collections)
      setViewState((prev) => ({ ...prev, selectedAssets: new Set() }))
      setCollectionDialog({ open: false, assetIds: [] })
    },
    [],
  )

  // ── Filter display ────────────────────────────────────────────────────────
  const activeFilters = useMemo(() => {
    const filters: { label: string; onRemove: () => void }[] = []
    if (activeExchange) filters.push({ label: `Exchange: ${activeExchange}`, onRemove: () => setActiveExchange(null) })
    if (activeCurrency) filters.push({ label: `Currency: ${activeCurrency}`, onRemove: () => setActiveCurrency(null) })
    if (activeCountry) filters.push({ label: `Country: ${activeCountry}`, onRemove: () => setActiveCountry(null) })
    for (const slug of activeTagSlugs) {
      const tag = allTags.find((t) => t.slug === slug)
      filters.push({ label: `Tag: ${tag?.name ?? slug}`, onRemove: () => setActiveTagSlugs((p) => p.filter((s) => s !== slug)) })
    }
    if (activeCollectionId) {
      const coll = allCollections.find((c) => c.id === activeCollectionId)
      filters.push({ label: `Collection: ${coll?.name ?? activeCollectionId}`, onRemove: () => setActiveCollectionId(null) })
    }
    return filters
  }, [activeExchange, activeCurrency, activeCountry, activeTagSlugs, activeCollectionId, allTags, allCollections])

  const clearAllFilters = useCallback(() => {
    setSearchQuery('')
    setActiveExchange(null)
    setActiveCurrency(null)
    setActiveCountry(null)
    setActiveTagSlugs([])
    setActiveCollectionId(null)
  }, [])

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <div
      data-testid="explorer-view"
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
      <h2 style={{ margin: 0, fontSize: 20, color: '#0f172a' }}>Market Explorer</h2>

      {/* Search + Filter bar */}
      <FilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        activeExchange={activeExchange}
        onExchangeChange={setActiveExchange}
        activeCurrency={activeCurrency}
        onCurrencyChange={setActiveCurrency}
        activeCountry={activeCountry}
        onCountryChange={setActiveCountry}
        activeTagSlugs={activeTagSlugs}
        onTagSlugsChange={setActiveTagSlugs}
        activeCollectionId={activeCollectionId}
        onCollectionChange={setActiveCollectionId}
        allTags={allTags}
        allCollections={allCollections}
      />

      {/* Active filter pills */}
      {activeFilters.length > 0 && (
        <div data-testid="active-filters" style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
          <span style={{ fontSize: 12, color: '#64748b' }}>Filters:</span>
          {activeFilters.map((f, i) => (
            <span
              key={i}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 4,
                padding: '2px 8px',
                borderRadius: 12,
                background: '#e0f2fe',
                color: '#0369a1',
                fontSize: 12,
              }}
            >
              {f.label}
              <button
                onClick={f.onRemove}
                style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: 14, color: '#0369a1', padding: 0 }}
                aria-label={`Remove filter: ${f.label}`}
              >
                ×
              </button>
            </span>
          ))}
          <button
            onClick={clearAllFilters}
            style={{ fontSize: 12, color: '#94a3b8', cursor: 'pointer', border: 'none', background: 'none', padding: 0 }}
          >
            Clear all
          </button>
        </div>
      )}

      {/* Selection info + actions */}
      {viewState.selectedAssets.size > 0 && (
        <div data-testid="selection-info" style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
          <span style={{ fontSize: 13, color: '#475569' }}>
            {viewState.selectedAssets.size} asset{viewState.selectedAssets.size > 1 ? 's' : ''} selected
          </span>
          <button
            data-testid="btn-add-to-collection"
            onClick={() =>
              setCollectionDialog({
                open: true,
                assetIds: Array.from(viewState.selectedAssets),
              })
            }
            style={{
              padding: '6px 14px',
              borderRadius: 6,
              border: '1px solid #3b82f6',
              background: '#3b82f6',
              color: '#fff',
              fontSize: 13,
              cursor: 'pointer',
            }}
          >
            Add to collection
          </button>
          <button
            data-testid="btn-clear-selection"
            onClick={clearSelection}
            style={{
              padding: '6px 14px',
              borderRadius: 6,
              border: '1px solid #cbd5e1',
              background: '#fff',
              color: '#475569',
              fontSize: 13,
              cursor: 'pointer',
            }}
          >
            Clear selection
          </button>
        </div>
      )}

      {/* Results count */}
      {!viewState.isLoading && viewState.assets.length > 0 && (
        <div style={{ fontSize: 12, color: '#64748b' }}>
          Showing {viewState.assets.length}
          {viewState.hasMore ? ` of ${viewState.total} assets (use filters to narrow)` : ' assets'}
        </div>
      )}

      {/* Error state */}
      {viewState.error && (
        <div data-testid="explorer-error" style={{ padding: 16, color: '#ef4444', background: '#fef2f2', borderRadius: 6 }}>
          {viewState.error}
        </div>
      )}

      {/* Asset table */}
      <AssetTable
        assets={viewState.assets}
        selectedAssets={viewState.selectedAssets}
        onToggleSelection={toggleAssetSelection}
        onAddTag={setTagDialog}
        isLoading={viewState.isLoading}
      />

      {/* Load more */}
      {viewState.hasMore && !viewState.isLoading && (
        <button
          data-testid="btn-load-more"
          onClick={() => fetchAssets(viewState.page + 1)}
          style={{
            padding: '8px 20px',
            borderRadius: 6,
            border: '1px solid #cbd5e1',
            background: '#f8fafc',
            color: '#475569',
            fontSize: 13,
            cursor: 'pointer',
            alignSelf: 'center',
          }}
        >
          Load more assets
        </button>
      )}

      {/* Empty state */}
      {!viewState.isLoading && viewState.assets.length === 0 && !viewState.error && (
        <div data-testid="explorer-empty" style={{ padding: 32, textAlign: 'center', color: '#94a3b8' }}>
          No assets match the current filters. Try broadening your search.
        </div>
      )}

      {/* ── Dialogs ─────────────────────────────────────────────────────────── */}
      <CreateTagDialog
        open={tagDialog.open}
        onClose={() => setTagDialog({ open: false, assetId: null })}
        assetId={tagDialog.assetId}
        existingTags={allTags}
        onCreate={handleCreateTag}
        onAssignExisting={handleAssignExistingTag}
      />
      <AddToCollectionDialog
        open={collectionDialog.open}
        assetIds={collectionDialog.assetIds}
        onClose={() => setCollectionDialog({ open: false, assetIds: [] })}
        collections={allCollections}
        onAddToCollection={handleAddToCollection}
        onCreateAndAdd={handleCreateAndAdd}
      />
    </div>
  )
}
