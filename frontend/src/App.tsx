import { useState } from 'react'
import { ChartView } from './features/chart'
import { ExplorerView } from './features/explorer'

export default function App() {
  const [activeTab, setActiveTab] = useState<'chart' | 'explorer'>('explorer')

  return (
    <div style={{ fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}>
      <div style={{ background: '#0f172a', color: '#f8fafc', padding: '0 20px' }}>
        <h1 style={{ margin: '16px 0 12px', fontSize: 20 }}>Market Visualizer</h1>
        <div style={{ display: 'flex', gap: 0 }}>
          <button
            data-testid="tab-explorer"
            onClick={() => setActiveTab('explorer')}
            style={{
              padding: '10px 20px', border: 'none', borderRadius: '8px 8px 0 0',
              background: activeTab === 'explorer' ? '#1e293b' : 'transparent',
              color: activeTab === 'explorer' ? '#f8fafc' : '#94a3b8',
              fontSize: 14, cursor: 'pointer', fontWeight: activeTab === 'explorer' ? 600 : 400,
            }}
          >
            Explorer
          </button>
          <button
            data-testid="tab-chart"
            onClick={() => setActiveTab('chart')}
            style={{
              padding: '10px 20px', border: 'none', borderRadius: '8px 8px 0 0',
              background: activeTab === 'chart' ? '#1e293b' : 'transparent',
              color: activeTab === 'chart' ? '#f8fafc' : '#94a3b8',
              fontSize: 14, cursor: 'pointer', fontWeight: activeTab === 'chart' ? 600 : 400,
            }}
          >
            Chart
          </button>
        </div>
      </div>
      <div style={{ marginTop: 16 }}>
        {activeTab === 'explorer' && <ExplorerView />}
        {activeTab === 'chart' && <ChartView />}
      </div>
    </div>
  )
}
