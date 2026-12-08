import type { components } from './generated'

const API_BASE = '/api'

// ── Re-export generated types ────────────────────────────────────────────────

export type HealthResponse = components['schemas']['HealthResponse']
export type DatasetSummary = components['schemas']['DatasetSummary']
export type DatasetDetail = components['schemas']['DatasetDetail']
export type AssetInfo = components['schemas']['AssetInfo']
export type PaginatedAssets = components['schemas']['PaginatedAssets']
export type OHLCVResponse = components['schemas']['OHLCVResponse']
export type OHLCVBar = components['schemas']['OHLCVBar']
export type OHLCVCoverage = components['schemas']['OHLCVCoverage']

// ── Typed API helpers ────────────────────────────────────────────────────────

interface ApiError {
  code: string
  message: string
  details?: Record<string, unknown> | unknown[] | null
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    // Try to extract the structured error envelope first
    const ct = response.headers.get('content-type') || ''
    if (ct.includes('application/json')) {
      const body = await response.json()
      const err = body as { error?: ApiError }
      if (err.error) {
        throw new Error(`[${err.error.code}] ${err.error.message}`)
      }
    }
    throw new Error(`API error ${response.status}: ${response.statusText}`)
  }
  return response.json() as Promise<T>
}

// ── Dataset endpoints ────────────────────────────────────────────────────────

export async function fetchDatasets(): Promise<DatasetSummary[]> {
  const response = await fetch(`${API_BASE}/v1/datasets`)
  return parseResponse<DatasetSummary[]>(response)
}

export async function fetchDatasetDetail(datasetId: string): Promise<DatasetDetail> {
  const response = await fetch(`${API_BASE}/v1/datasets/${datasetId}`)
  return parseResponse<DatasetDetail>(response)
}

// ── Asset endpoints ──────────────────────────────────────────────────────────

export async function fetchAssets(params?: {
  dataset_id?: string
  q?: string | null
  limit?: number
  offset?: number
}): Promise<PaginatedAssets> {
  const searchParams = new URLSearchParams()
  if (params?.dataset_id) searchParams.set('dataset_id', params.dataset_id)
  if (params?.q !== undefined && params.q !== null) searchParams.set('q', params.q)
  if (params?.limit) searchParams.set('limit', String(params.limit))
  if (params?.offset) searchParams.set('offset', String(params.offset))

  const qs = searchParams.toString()
  const url = `${API_BASE}/v1/assets${qs ? `?${qs}` : ''}`
  const response = await fetch(url)
  return parseResponse<PaginatedAssets>(response)
}

// ── OHLCV endpoints ──────────────────────────────────────────────────────────

export async function fetchOhlcv(assetId: string, params?: {
  dataset_id?: string
  start_date?: string | null
  end_date?: string | null
  max_rows?: number | null
}): Promise<OHLCVResponse> {
  const searchParams = new URLSearchParams()
  if (params?.dataset_id) searchParams.set('dataset_id', params.dataset_id)
  if (params?.start_date !== undefined && params.start_date !== null)
    searchParams.set('start_date', params.start_date)
  if (params?.end_date !== undefined && params.end_date !== null)
    searchParams.set('end_date', params.end_date)
  if (params?.max_rows) searchParams.set('max_rows', String(params.max_rows))

  const qs = searchParams.toString()
  const url = `${API_BASE}/v1/assets/${encodeURIComponent(assetId)}/ohlcv${qs ? `?${qs}` : ''}`
  const response = await fetch(url)
  return parseResponse<OHLCVResponse>(response)
}
