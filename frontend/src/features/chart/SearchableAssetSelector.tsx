import { useState, useMemo } from 'react'
import type { AssetInfo } from '../../api/client'

interface SearchableAssetSelectorProps {
  assets: AssetInfo[]
  selected: AssetInfo | null
  onSelect: (asset: AssetInfo) => void
  onQueryChange?: (query: string) => void
  disabled?: boolean
}

export function SearchableAssetSelector({
  assets,
  selected,
  onSelect,
  onQueryChange,
  disabled = false,
}: SearchableAssetSelectorProps) {
  const [query, setQuery] = useState('')

  const filtered = useMemo(() => {
    if (!query.trim()) return assets
    const lower = query.toLowerCase()
    return assets.filter(
      (a) =>
        a.asset_id.toLowerCase().includes(lower) ||
        a.provider_symbol.toLowerCase().includes(lower),
    )
  }, [assets, query])

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      <label htmlFor="asset-search" style={{ fontWeight: 600, fontSize: 13 }}>
        Asset
      </label>
      <input
        id="asset-search"
        data-testid="asset-search-input"
        type="text"
        placeholder="Search assets (e.g. AAPL, MSFT, .TO)..."
        value={query}
        onChange={(e) => {
          setQuery(e.target.value)
          onQueryChange?.(e.target.value)
        }}
        disabled={disabled}
        style={{
          padding: '8px 12px',
          borderRadius: 6,
          border: '1px solid #cbd5e1',
          fontSize: 14,
          minWidth: 240,
          outline: 'none',
        }}
      />
      <div
        data-testid="asset-dropdown"
        style={{
          maxHeight: 200,
          overflowY: 'auto',
          border: '1px solid #cbd5e1',
          borderRadius: 6,
          background: '#fff',
        }}
      >
        {filtered.length === 0 ? (
          <div
            data-testid="asset-no-results"
            style={{ padding: 12, color: '#94a3b8', fontSize: 13 }}
          >
            No matching assets
          </div>
        ) : (
          filtered.slice(0, 50).map((asset) => (
            <button
              key={asset.asset_id}
              data-testid={`asset-option-${asset.asset_id}`}
              onClick={() => onSelect(asset)}
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                width: '100%',
                padding: '8px 12px',
                border: 'none',
                borderBottom: '1px solid #f1f5f9',
                background:
                  selected?.asset_id === asset.asset_id ? '#e0f2fe' : 'transparent',
                cursor: 'pointer',
                textAlign: 'left',
                fontSize: 13,
              }}
              onMouseEnter={(e) => {
                if (selected?.asset_id !== asset.asset_id) {
                  (e.currentTarget as HTMLButtonElement).style.background = '#f8fafc'
                }
              }}
              onMouseLeave={(e) => {
                if (selected?.asset_id !== asset.asset_id) {
                  (e.currentTarget as HTMLButtonElement).style.background = 'transparent'
                }
              }}
            >
              <span style={{ fontFamily: 'monospace', fontWeight: 600 }}>
                {asset.provider_symbol}
              </span>
              <span style={{ color: '#64748b', fontSize: 11 }}>
                {asset.asset_id}
              </span>
            </button>
          ))
        )}
      </div>
      {filtered.length > 50 && (
        <div style={{ fontSize: 11, color: '#94a3b8' }}>
          Showing 50 of {filtered.length} assets. Refine your search.
        </div>
      )}
    </div>
  )
}
