import { vi } from 'vitest'
import * as apiClient from './api/client'

vi.mock('./api/client', async () => {
  const actual = await vi.importActual<typeof import('./api/client')>('./api/client')
  return {
    ...actual,
    fetchAssets: vi.fn(),
    fetchDatasetDetail: vi.fn(),
    fetchOhlcv: vi.fn(),
  }
})
