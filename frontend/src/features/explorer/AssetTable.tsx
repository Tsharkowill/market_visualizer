/**
 * AssetTable — displays the asset list with selection, tag, and collection actions.
 */
import type { AssetInfo } from '../../api/client'

interface AssetTableProps {
  assets: AssetInfo[]
  selectedAssets: Set<string>
  onToggleSelection: (assetId: string) => void
  onAddTag: (tagDialog: { open: boolean; assetId: string | null }) => void
  isLoading: boolean
}

export function AssetTable({
  assets,
  selectedAssets,
  onToggleSelection,
  onAddTag,
  isLoading,
}: AssetTableProps) {
  return (
    <div
      data-testid="asset-table"
      style={{
        border: '1px solid #e2e8f0',
        borderRadius: 8,
        overflow: 'hidden',
      }}
    >
      <table
        style={{
          width: '100%',
          borderCollapse: 'collapse',
          fontSize: 13,
        }}
      >
        <thead>
          <tr style={{ background: '#f1f5f9' }}>
            <th style={{ padding: '10px 12px', textAlign: 'left', width: 40, borderBottom: '1px solid #e2e8f0' }}>
              <input
                type="checkbox"
                data-testid="select-all-checkbox"
                checked={assets.length > 0 && assets.every((a) => selectedAssets.has(a.asset_id))}
                onChange={(e) => {
                  const shouldSelect = e.target.checked
                  assets.forEach((a) => {
                    if (selectedAssets.has(a.asset_id) !== shouldSelect) {
                      onToggleSelection(a.asset_id)
                    }
                  })
                }}
                style={{ cursor: 'pointer', width: 16, height: 16 }}
              />
            </th>
            <th style={{ padding: '10px 12px', textAlign: 'left', borderBottom: '1px solid #e2e8f0' }}>
              Symbol
            </th>
            <th style={{ padding: '10px 12px', textAlign: 'left', borderBottom: '1px solid #e2e8f0' }}>
              Asset ID
            </th>
            <th style={{ padding: '10px 12px', textAlign: 'right', borderBottom: '1px solid #e2e8f0' }}>
              Rows
            </th>
            <th style={{ padding: '10px 12px', textAlign: 'center', borderBottom: '1px solid #e2e8f0', width: 100 }}>
              Actions
            </th>
          </tr>
        </thead>
        <tbody>
          {isLoading ? (
            <tr>
              <td colSpan={5} style={{ padding: 24, textAlign: 'center', color: '#94a3b8' }}>
                Loading assets...
              </td>
            </tr>
          ) : assets.length === 0 ? (
            <tr>
              <td colSpan={5} style={{ padding: 24, textAlign: 'center', color: '#94a3b8' }}>
                No assets found
              </td>
            </tr>
          ) : (
            assets.map((asset) => (
              <tr
                key={asset.asset_id}
                data-testid={`asset-row-${asset.asset_id}`}
                style={{
                  background: selectedAssets.has(asset.asset_id) ? '#f0f9ff' : 'transparent',
                  transition: 'background 0.15s',
                }}
                onMouseEnter={(e) => {
                  if (!selectedAssets.has(asset.asset_id)) {
                    (e.currentTarget as HTMLTableRowElement).style.background = '#f8fafc'
                  }
                }}
                onMouseLeave={(e) => {
                  if (!selectedAssets.has(asset.asset_id)) {
                    (e.currentTarget as HTMLTableRowElement).style.background = 'transparent'
                  }
                }}
              >
                <td style={{ padding: '8px 12px', borderBottom: '1px solid #f1f5f9' }}>
                  <input
                    type="checkbox"
                    data-testid={`asset-checkbox-${asset.asset_id}`}
                    checked={selectedAssets.has(asset.asset_id)}
                    onChange={() => onToggleSelection(asset.asset_id)}
                    style={{ cursor: 'pointer', width: 16, height: 16 }}
                  />
                </td>
                <td style={{ padding: '8px 12px', fontFamily: 'monospace', fontWeight: 600, borderBottom: '1px solid #f1f5f9' }}>
                  {asset.provider_symbol}
                </td>
                <td style={{ padding: '8px 12px', color: '#64748b', fontSize: 12, borderBottom: '1px solid #f1f5f9' }}>
                  {asset.asset_id}
                </td>
                <td style={{ padding: '8px 12px', textAlign: 'right', color: '#94a3b8', borderBottom: '1px solid #f1f5f9' }}>
                  {asset.latest_snapshot_row_count.toLocaleString()}
                </td>
                <td style={{ padding: '8px 12px', textAlign: 'center', borderBottom: '1px solid #f1f5f9' }}>
                  <button
                    data-testid={`btn-add-tag-${asset.asset_id}`}
                    onClick={() => onAddTag({ open: true, assetId: asset.asset_id })}
                    style={{
                      padding: '3px 8px',
                      borderRadius: 4,
                      border: '1px solid #e2e8f0',
                      background: '#fff',
                      color: '#475569',
                      fontSize: 11,
                      cursor: 'pointer',
                    }}
                  >
                    + Tag
                  </button>
                </td>
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  )
}
