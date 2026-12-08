import type { ChartDatasetInfo, ChartData } from './types'

interface AssetContextHeaderProps {
  data: ChartData | null
  datasetInfo: ChartDatasetInfo | null
}

export function AssetContextHeader({ data, datasetInfo }: AssetContextHeaderProps) {
  if (!data || !datasetInfo) return null

  return (
    <div
      data-testid="asset-context-header"
      style={{
        display: 'flex',
        flexWrap: 'wrap',
        gap: '12px 24px',
        padding: '12px 16px',
        background: '#f8fafc',
        borderRadius: 8,
        border: '1px solid #e2e8f0',
        fontSize: 12,
      }}
    >
      <ContextField label="Asset" value={data.asset_id} />
      <ContextField label="Symbol" value={data.provider_symbol} />
      <ContextField label="Dataset" value={data.dataset_id} />
      <ContextField label="Frequency" value={data.frequency} />
      <ContextField label="Adjustment" value={data.price_adjustment ?? 'N/A'} />
      <ContextField label="Currency" value={data.currency ?? 'N/A'} />
      <ContextField label="Timezone" value={data.exchange_timezone} />
      <ContextField label="Bars" value={String(data.row_count)} />
      <ContextField label="Snapshot" value={data.snapshot_date} />
      {(data.coverage_start || data.coverage_end) && (
        <ContextField
          label="Coverage"
          value={`${data.coverage_start ?? '?'} → ${data.coverage_end ?? '?'}`}
        />
      )}
      {data.truncated && <ContextField label="⚠" value="Truncated" />}
    </div>
  )
}

function ContextField({ label, value }: { label: string; value: string }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
      <span style={{ fontWeight: 600, color: '#64748b' }}>{label}</span>
      <span style={{ fontFamily: 'monospace', color: '#334155' }}>{value}</span>
    </div>
  )
}
