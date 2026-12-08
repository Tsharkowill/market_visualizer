import { describe, it, expect, vi, afterEach } from 'vitest'

describe('debug fetch', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('logs fetch URL', async () => {
    const logs: string[] = []
    vi.stubGlobal('fetch', vi.fn((url: string | URL) => {
      logs.push(url.toString())
      return { ok: false, status: 404 } as Response
    }))

    const API_BASE = '/api'
    const assetId = 'yfinance:AAPL'
    const qs = 'dataset_id=yfinance-eq-ohlcv'
    const url = `${API_BASE}/v1/assets/${encodeURIComponent(assetId)}/ohlcv?${qs}`
    
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    const _ = await fetch(url)
    
    expect(logs).toHaveLength(1)
    console.log('Fetch URL:', logs[0])
    console.log('includes /ohlcv:', logs[0].includes('/ohlcv'))
    console.log('includes /api/v1:', logs[0].includes('/api/v1'))
  })
})
