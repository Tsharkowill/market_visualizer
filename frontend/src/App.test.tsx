import { render, screen, waitFor } from '@testing-library/react'
import { describe, it, expect, vi } from 'vitest'
import App from './App'

describe('App', () => {
  it('renders health status from backend', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ status: 'ok', version: '0.1.0' }),
    }))

    render(<App />)

    await waitFor(() => {
      expect(screen.getByTestId('health-status')).toHaveTextContent('Status: ok')
    })
    expect(screen.getByTestId('health-version')).toHaveTextContent('Version: 0.1.0')
  })

  it('renders error when health check fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false,
      status: 500,
    }))

    render(<App />)

    await waitFor(() => {
      expect(screen.getByTestId('health-status').textContent).toContain('Error:')
    })
  })
})
