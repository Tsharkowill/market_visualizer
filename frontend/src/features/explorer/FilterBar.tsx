/**
 * FilterBar — classification, tag, and collection filter controls for the Market Explorer.
 */
import { useState } from 'react'
import type { Tag, Collection } from '../../api/client'

interface FilterBarProps {
  searchQuery: string
  onSearchChange: (q: string) => void
  activeExchange: string | null
  onExchangeChange: (exchange: string | null) => void
  activeCurrency: string | null
  onCurrencyChange: (currency: string | null) => void
  activeCountry: string | null
  onCountryChange: (country: string | null) => void
  activeTagSlugs: string[]
  onTagSlugsChange: (slugs: string[]) => void
  activeCollectionId: string | null
  onCollectionChange: (id: string | null) => void
  allTags: Tag[]
  allCollections: Collection[]
}

const EXCHANGE_OPTIONS = ['NYSE', 'NASDAQ', 'TSX', 'TSXV', 'LSE', 'HKEX']
const CURRENCY_OPTIONS = ['USD', 'CAD', 'GBP', 'HKD']
const COUNTRY_OPTIONS = ['US', 'CA', 'GB', 'HK']

function FilterChip({
  label,
  active,
  onClick,
}: {
  label: string
  active: boolean
  onClick: () => void
}) {
  return (
    <button
      onClick={onClick}
      data-testid={`filter-chip-${label.toLowerCase().replace(/\s+/g, '-')}`}
      style={{
        padding: '3px 10px',
        borderRadius: 12,
        border: '1px solid',
        borderColor: active ? '#3b82f6' : '#cbd5e1',
        background: active ? '#dbeafe' : '#fff',
        color: active ? '#1d4ed8' : '#475569',
        fontSize: 12,
        cursor: 'pointer',
        whiteSpace: 'nowrap',
      }}
    >
      {label}
    </button>
  )
}

export function FilterBar({
  searchQuery,
  onSearchChange,
  activeExchange,
  onExchangeChange,
  activeCurrency,
  onCurrencyChange,
  activeCountry,
  onCountryChange,
  activeTagSlugs,
  onTagSlugsChange,
  activeCollectionId,
  onCollectionChange,
  allTags,
  allCollections,
}: FilterBarProps) {
  const [showClassifications, setShowClassifications] = useState(false)
  const [showTags, setShowTags] = useState(false)
  const [showCollections, setShowCollections] = useState(false)

  // Pre-computed active filter states
  const exchangeActive = activeExchange
  const currencyActive = activeCurrency
  const countryActive = activeCountry

  const toggleTag = (slug: string) => {
    onTagSlugsChange(activeTagSlugs.includes(slug) ? activeTagSlugs.filter((s) => s !== slug) : [...activeTagSlugs, slug])
  }

  const toggleExchange = (exchange: string) => {
    onExchangeChange(exchangeActive === exchange ? null : exchange)
  }

  const toggleCurrency = (currency: string) => {
    onCurrencyChange(currencyActive === currency ? null : currency)
  }

  const toggleCountry = (country: string) => {
    onCountryChange(countryActive === country ? null : country)
  }

  return (
    <div
      data-testid="filter-bar"
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: 8,
        padding: 12,
        background: '#f8fafc',
        borderRadius: 8,
        border: '1px solid #e2e8f0',
      }}
    >
      {/* Search input */}
      <input
        data-testid="explorer-search-input"
        type="text"
        placeholder="Search assets by symbol (e.g. AAPL, MSFT)..."
        value={searchQuery}
        onChange={(e) => onSearchChange(e.target.value)}
        style={{
          padding: '8px 12px',
          borderRadius: 6,
          border: '1px solid #cbd5e1',
          fontSize: 14,
          width: '100%',
          maxWidth: 400,
          outline: 'none',
          boxSizing: 'border-box',
        }}
      />

      {/* Classification filters */}
      <div>
        <button
          onClick={() => setShowClassifications(!showClassifications)}
          style={{
            fontSize: 12,
            color: '#64748b',
            cursor: 'pointer',
            border: 'none',
            background: 'none',
            padding: 0,
            marginBottom: 4,
          }}
        >
          Classifications {showClassifications ? '▾' : '▸'}
        </button>
        {showClassifications && (
          <div data-testid="classification-filters" style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
            <div>
              <div style={{ fontSize: 11, color: '#94a3b8', marginBottom: 2 }}>Exchange</div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                {EXCHANGE_OPTIONS.map((ex) => (
                  <FilterChip key={ex} label={ex} active={exchangeActive === ex} onClick={() => toggleExchange(ex)} />
                ))}
              </div>
            </div>
            <div style={{ marginLeft: 16 }}>
              <div style={{ fontSize: 11, color: '#94a3b8', marginBottom: 2 }}>Currency</div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                {CURRENCY_OPTIONS.map((c) => (
                  <FilterChip key={c} label={c} active={currencyActive === c} onClick={() => toggleCurrency(c)} />
                ))}
              </div>
            </div>
            <div style={{ marginLeft: 16 }}>
              <div style={{ fontSize: 11, color: '#94a3b8', marginBottom: 2 }}>Country</div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                {COUNTRY_OPTIONS.map((c) => (
                  <FilterChip key={c} label={c} active={countryActive === c} onClick={() => toggleCountry(c)} />
                ))}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Custom tags */}
      <div>
        <button
          onClick={() => setShowTags(!showTags)}
          style={{
            fontSize: 12,
            color: '#64748b',
            cursor: 'pointer',
            border: 'none',
            background: 'none',
            padding: 0,
            marginBottom: 4,
          }}
        >
          Tags ({activeTagSlugs.length}) {showTags ? '▾' : '▸'}
        </button>
        {showTags && (
          <div data-testid="tag-filters" style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
            {allTags.length === 0 ? (
              <span style={{ fontSize: 12, color: '#94a3b8' }}>No tags defined</span>
            ) : (
              allTags.map((tag) => (
                <FilterChip
                  key={tag.id}
                  label={tag.name}
                  active={activeTagSlugs.includes(tag.slug)}
                  onClick={() => toggleTag(tag.slug)}
                />
              ))
            )}
          </div>
        )}
      </div>

      {/* Collections */}
      <div>
        <button
          onClick={() => setShowCollections(!showCollections)}
          style={{
            fontSize: 12,
            color: '#64748b',
            cursor: 'pointer',
            border: 'none',
            background: 'none',
            padding: 0,
            marginBottom: 4,
          }}
        >
          Collections {showCollections ? '▾' : '▸'}
        </button>
        {showCollections && (
          <div data-testid="collection-filters" style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
            {allCollections.length === 0 ? (
              <span style={{ fontSize: 12, color: '#94a3b8' }}>No collections saved</span>
            ) : (
              allCollections.map((coll) => (
                <FilterChip
                  key={coll.id}
                  label={coll.name}
                  active={activeCollectionId === coll.id}
                  onClick={() => onCollectionChange(activeCollectionId === coll.id ? null : coll.id)}
                />
              ))
            )}
          </div>
        )}
      </div>
    </div>
  )
}
