import { useEffect, useState } from 'react'
import { fetchHealth, type HealthResponse } from './api/client'

interface HealthStatus {
  status: string
  version: string
  error: string | null
}

export function HealthDisplay() {
  const [data, setData] = useState<HealthStatus>({
    status: 'loading',
    version: '',
    error: null,
  })

  useEffect(() => {
    let cancelled = false
    fetchHealth()
      .then((result: HealthResponse) => {
        if (!cancelled) {
          setData({ status: result.status, version: result.version, error: null })
        }
      })
      .catch((err: Error) => {
        if (!cancelled) {
          setData({ status: 'error', version: '', error: err.message })
        }
      })
    return () => { cancelled = true }
  }, [])

  if (data.error) {
    return (
      <div data-testid="health-display">
        <h2>Health Check</h2>
        <p data-testid="health-status" style={{ color: 'red' }}>
          Error: {data.error}
        </p>
      </div>
    )
  }

  if (data.status === 'loading') {
    return (
      <div data-testid="health-display">
        <h2>Health Check</h2>
        <p data-testid="health-status">Loading...</p>
      </div>
    )
  }

  return (
    <div data-testid="health-display">
      <h2>Health Check</h2>
      <p data-testid="health-status" style={{ color: data.status === 'ok' ? 'green' : 'inherit' }}>
        Status: {data.status}
      </p>
      <p data-testid="health-version">Version: {data.version}</p>
    </div>
  )
}

export default function App() {
  return (
    <div>
      <h1>Market Visualizer</h1>
      <HealthDisplay />
    </div>
  )
}
