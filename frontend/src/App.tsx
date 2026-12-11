import { useState } from 'react'
import { ChartView } from './features/chart'
import { ExplorerView } from './features/explorer'
import { WorkspaceView } from './features/workspaces/WorkspaceView'

export default function App() {
  const [activeTab, setActiveTab] = useState<'explorer' | 'chart' | 'workspaces'>('explorer')

  return (
    <div style={{ fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}>
      <div style={{ background: '#0f172a', color: '#f8fafc', padding: '0 20px' }}>
        <h1 style={{ margin: '16px 0 12px', fontSize: 20 }}>Market Visualizer</h1>
        <div style={{ display: 'flex', gap: 0 }}>
          {[
            { id: 'explorer' as const, label: 'Explorer' },
            { id: 'chart' as const, label: 'Chart' },
            { id: 'workspaces' as const, label: 'Workspaces' },
          ].map((tab) => (
            <button
              key={tab.id}
              data-testid={`tab-${tab.id}`}
              onClick={() => setActiveTab(tab.id)}
              style={{
                padding: '10px 20px', border: 'none', borderRadius: '8px 8px 0 0',
                background: activeTab === tab.id ? '#1e293b' : 'transparent',
                color: activeTab === tab.id ? '#f8fafc' : '#94a3b8',
                fontSize: 14, cursor: 'pointer', fontWeight: activeTab === tab.id ? 600 : 400,
              }}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>
      <div style={{ marginTop: 16 }}>
        {activeTab === 'explorer' && <ExplorerView />}
        {activeTab === 'chart' && <ChartView />}
        {activeTab === 'workspaces' && <WorkspaceView />}
      </div>
    </div>
  )
}
