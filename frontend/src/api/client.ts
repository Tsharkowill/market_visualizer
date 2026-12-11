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
export type ProviderClassification = components['schemas']['ProviderClassification']
export type Tag = components['schemas']['Tag']
export type TagCreate = components['schemas']['TagCreate']
export type TagUpdate = components['schemas']['TagUpdate']
export type Collection = components['schemas']['Collection']
export type CollectionCreate = components['schemas']['CollectionCreate']
export type CollectionUpdate = components['schemas']['CollectionUpdate']
export type CollectionWithItems = components['schemas']['CollectionWithItems']
export type CollectionItem = components['schemas']['CollectionItem']
export type AssetTagListResponse = components['schemas']['AssetTagListResponse']

// ── Workspace / Visualization Config types ─────────────────────────────────────

export type Panel = components['schemas']['Panel']
export type WorkspaceLayout = components['schemas']['WorkspaceLayout']
export type WorkspaceUpdate = components['schemas']['WorkspaceUpdate']

export interface Workspace {
  id: string
  name: string
  description: string | null
  schema_version: number
  layout: WorkspaceLayout
  created_at: string
  updated_at: string
}

export interface WorkspaceListResponse {
  workspaces: Workspace[]
  pagination: { total: number; limit: number; offset: number; has_more: boolean }
}

export interface VisualizationConfig {
  id: string
  title: string
  kind: string
  schema_version: number
  config: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface VizConfigListResponse {
  visualization_configs: VisualizationConfig[]
  pagination: { total: number; limit: number; offset: number; has_more: boolean }
}

// ── Analytics / Indicator types ────────────────────────────────────────────────

export interface IndicatorSpec {
  type: 'sma' | 'ema'
  window: number
}

export interface IndicatorOverlays {
  [key: string]: Array<number | null>
}

export interface OHLCVIndicatorResponse extends OHLCVResponse {
  overlays?: IndicatorOverlays
}
export type AssetTagAssignment = components['schemas']['AssetTagAssignment']

// ── Typed API helpers ────────────────────────────────────────────────────────

async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    // Try to extract the structured error envelope first
    const ct = response.headers.get('content-type') || ''
    if (ct.includes('application/json')) {
      const body = (await response.json()) as {
        error?: { code?: string; message?: string }
      }
      if (body.error?.code && body.error?.message) {
        throw new Error(`[${body.error.code}] ${body.error.message}`)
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
  const response = await fetch(`${API_BASE}/v1/datasets/${encodeURIComponent(datasetId)}`)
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
  if (params?.limit !== undefined) searchParams.set('limit', String(params.limit))
  if (params?.offset !== undefined) searchParams.set('offset', String(params.offset))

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

// ── Asset filter helpers ─────────────────────────────────────────────────────

export async function fetchAssetsFiltered(params: {
  dataset_id?: string
  q?: string | null
  limit?: number
  offset?: number
  exchange?: string | null
  currency?: string | null
  country?: string | null
  sector?: string | null
  industry?: string | null
  tag_slugs?: string | null
  collection_id?: string | null
}): Promise<PaginatedAssets> {
  const searchParams = new URLSearchParams()
  if (params?.dataset_id) searchParams.set('dataset_id', params.dataset_id)
  if (params?.q !== undefined && params.q !== null) searchParams.set('q', params.q)
  if (params?.limit !== undefined) searchParams.set('limit', String(params.limit))
  if (params?.offset !== undefined) searchParams.set('offset', String(params.offset))
  if (params?.exchange !== undefined && params.exchange !== null)
    searchParams.set('exchange', params.exchange)
  if (params?.currency !== undefined && params.currency !== null)
    searchParams.set('currency', params.currency)
  if (params?.country !== undefined && params.country !== null)
    searchParams.set('country', params.country)
  if (params?.sector !== undefined && params.sector !== null)
    searchParams.set('sector', params.sector)
  if (params?.industry !== undefined && params.industry !== null)
    searchParams.set('industry', params.industry)
  if (params?.tag_slugs !== undefined && params.tag_slugs !== null)
    searchParams.set('tag_slugs', params.tag_slugs)
  if (params?.collection_id !== undefined && params.collection_id !== null)
    searchParams.set('collection_id', params.collection_id)

  const qs = searchParams.toString()
  const url = `${API_BASE}/v1/assets${qs ? `?${qs}` : ''}`
  const response = await fetch(url)
  return parseResponse<PaginatedAssets>(response)
}

// ── Tag endpoints ────────────────────────────────────────────────────────────

export async function fetchTags(): Promise<Tag[]> {
  const response = await fetch(`${API_BASE}/v1/tags`)
  return parseResponse<Tag[]>(response)
}

export async function fetchAssetTags(assetId: string): Promise<Tag[]> {
  const response = await fetch(`${API_BASE}/v1/assets/${encodeURIComponent(assetId)}/tags`)
  const data: AssetTagListResponse = await parseResponse<AssetTagListResponse>(response)
  return data.tags
}

export async function createTag(name: string, description?: string): Promise<Tag> {
  const response = await fetch(`${API_BASE}/v1/tags`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, description }),
  })
  return parseResponse<Tag>(response)
}

export async function deleteTag(tagId: string): Promise<void> {
  const response = await fetch(`${API_BASE}/v1/tags/${encodeURIComponent(tagId)}`, {
    method: 'DELETE',
  })
  if (!response.ok) {
    const body = await parseResponse<{ error: { code: string; message: string } }>(response)
    throw new Error(`[${body.error.code}] ${body.error.message}`)
  }
}

export async function assignTagToAsset(assetId: string, tagId: string): Promise<AssetTagAssignment> {
  const response = await fetch(
    `${API_BASE}/v1/assets/${encodeURIComponent(assetId)}/tags/${encodeURIComponent(tagId)}`,
    {
      method: 'POST',
    },
  )
  return parseResponse<AssetTagAssignment>(response)
}

export async function removeTagFromAsset(assetId: string, tagId: string): Promise<void> {
  const response = await fetch(
    `${API_BASE}/v1/assets/${encodeURIComponent(assetId)}/tags/${encodeURIComponent(tagId)}`,
    {
      method: 'DELETE',
    },
  )
  if (!response.ok) {
    const body = await parseResponse<{ error: { code: string; message: string } }>(response)
    throw new Error(`[${body.error.code}] ${body.error.message}`)
  }
}

// ── Workspace endpoints ────────────────────────────────────────────────────────

export async function fetchWorkspaces(
  params?: { limit?: number; offset?: number },
): Promise<WorkspaceListResponse> {
  const searchParams = new URLSearchParams()
  if (params?.limit !== undefined) searchParams.set('limit', String(params.limit))
  if (params?.offset !== undefined) searchParams.set('offset', String(params.offset))

  const qs = searchParams.toString()
  const url = `${API_BASE}/v1/workspaces${qs ? `?${qs}` : ''}`
  const response = await fetch(url)
  return parseResponse<WorkspaceListResponse>(response)
}

export async function fetchWorkspace(wsId: string): Promise<Workspace> {
  const response = await fetch(`${API_BASE}/v1/workspaces/${encodeURIComponent(wsId)}`)
  return parseResponse<Workspace>(response)
}

export async function createWorkspace(
  name: string,
  layout: WorkspaceLayout,
  description?: string,
): Promise<Workspace> {
  const response = await fetch(`${API_BASE}/v1/workspaces`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, description, layout }),
  })
  return parseResponse<Workspace>(response)
}

export async function updateWorkspace(
  wsId: string,
  body: WorkspaceUpdate,
): Promise<Workspace> {
  const response = await fetch(`${API_BASE}/v1/workspaces/${encodeURIComponent(wsId)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  return parseResponse<Workspace>(response)
}

export async function deleteWorkspace(wsId: string): Promise<void> {
  const response = await fetch(`${API_BASE}/v1/workspaces/${encodeURIComponent(wsId)}`, {
    method: 'DELETE',
  })
  if (!response.ok) {
    const body = await parseResponse<{ error: { code: string; message: string } }>(response)
    throw new Error(`[${body.error.code}] ${body.error.message}`)
  }
}

// ── Visualization Config endpoints ─────────────────────────────────────────────

export async function fetchVizConfigs(
  params?: { limit?: number; offset?: number },
): Promise<VizConfigListResponse> {
  const searchParams = new URLSearchParams()
  if (params?.limit !== undefined) searchParams.set('limit', String(params.limit))
  if (params?.offset !== undefined) searchParams.set('offset', String(params.offset))

  const qs = searchParams.toString()
  const url = `${API_BASE}/v1/visualization-configs${qs ? `?${qs}` : ''}`
  const response = await fetch(url)
  return parseResponse<VizConfigListResponse>(response)
}

export async function fetchVizConfig(vizId: string): Promise<VisualizationConfig> {
  const response = await fetch(`${API_BASE}/v1/visualization-configs/${encodeURIComponent(vizId)}`)
  return parseResponse<VisualizationConfig>(response)
}

export async function createVizConfig(
  title: string,
  kind: string,
  config: Record<string, unknown>,
): Promise<VisualizationConfig> {
  const response = await fetch(
    `${API_BASE}/v1/visualization-configs?title=${encodeURIComponent(title)}&kind=${encodeURIComponent(kind)}&config=${encodeURIComponent(JSON.stringify(config))}`,
    {
      method: 'POST',
    },
  )
  return parseResponse<VisualizationConfig>(response)
}

export async function updateVizConfig(
  vizId: string,
  title?: string,
  config?: Record<string, unknown>,
): Promise<VisualizationConfig> {
  const searchParams = new URLSearchParams()
  if (title) searchParams.set('title', title)
  if (config) {
    searchParams.set('config', JSON.stringify(config))
  }

  const qs = searchParams.toString()
  const url = `${API_BASE}/v1/visualization-configs/${encodeURIComponent(vizId)}${qs ? `?${qs}` : ''}`
  const response = await fetch(url, { method: 'PUT' })
  return parseResponse<VisualizationConfig>(response)
}

export async function deleteVizConfig(vizId: string): Promise<void> {
  const response = await fetch(`${API_BASE}/v1/visualization-configs/${encodeURIComponent(vizId)}`, {
    method: 'DELETE',
  })
  if (!response.ok) {
    const body = await parseResponse<{ error: { code: string; message: string } }>(response)
    throw new Error(`[${body.error.code}] ${body.error.message}`)
  }
}

// ── Analytics / Indicators endpoints ───────────────────────────────────────────

export async function fetchIndicators(
  assetId: string,
  params: {
    dataset_id?: string
    start_date?: string | null
    end_date?: string | null
    overlays: IndicatorSpec[]
  },
): Promise<OHLCVIndicatorResponse> {
  const searchParams = new URLSearchParams()
  searchParams.set('asset_id', assetId)
  if (params?.dataset_id) searchParams.set('dataset_id', params.dataset_id)
  if (params?.start_date !== undefined && params.start_date !== null)
    searchParams.set('start_date', params.start_date)
  if (params?.end_date !== undefined && params.end_date !== null)
    searchParams.set('end_date', params.end_date)
  searchParams.set('overlays', JSON.stringify(params.overlays))

  const qs = searchParams.toString()
  const url = `${API_BASE}/v1/analytics/indicators${qs ? `?${qs}` : ''}`
  const response = await fetch(url, { method: 'POST' })
  return parseResponse<OHLCVIndicatorResponse>(response)
}

// ── Classification endpoints ─────────────────────────────────────────────────

export async function fetchClassifications(scheme?: string): Promise<ProviderClassification[]> {
  const searchParams = new URLSearchParams()
  if (scheme) searchParams.set('scheme', scheme)
  const qs = searchParams.toString()
  const response = await fetch(`${API_BASE}/v1/classifications${qs ? `?${qs}` : ''}`)
  const data = await parseResponse<{ classifications: ProviderClassification[] }>(response)
  return data.classifications
}

// ── Collection endpoints ─────────────────────────────────────────────────────

export async function fetchCollections(): Promise<Collection[]> {
  const response = await fetch(`${API_BASE}/v1/collections`)
  return parseResponse<Collection[]>(response)
}

export async function fetchCollectionWithItems(collectionId: string): Promise<CollectionWithItems> {
  const response = await fetch(`${API_BASE}/v1/collections/${encodeURIComponent(collectionId)}`)
  return parseResponse<CollectionWithItems>(response)
}

export async function createCollection(
  name: string,
  description?: string,
): Promise<Collection> {
  const response = await fetch(`${API_BASE}/v1/collections`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, description }),
  })
  return parseResponse<Collection>(response)
}

export async function addAssetToCollection(
  collectionId: string,
  assetId: string,
): Promise<CollectionItem> {
  const response = await fetch(
    `${API_BASE}/v1/collections/${encodeURIComponent(collectionId)}/items`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ asset_id: assetId }),
    },
  )
  return parseResponse<CollectionItem>(response)
}

export async function removeAssetFromCollection(
  collectionId: string,
  assetId: string,
): Promise<void> {
  const response = await fetch(
    `${API_BASE}/v1/collections/${encodeURIComponent(collectionId)}/items/${encodeURIComponent(assetId)}`,
    {
      method: 'DELETE',
    },
  )
  if (!response.ok) {
    const body = await parseResponse<{ error: { code: string; message: string } }>(response)
    throw new Error(`[${body.error.code}] ${body.error.message}`)
  }
}
