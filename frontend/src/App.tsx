import { ChartView } from './features/chart'

export default function App() {
  return (
    <div style={{ fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}>
      <h1 style={{ padding: '16px 20px', margin: 0, background: '#0f172a', color: '#f8fafc' }}>
        Market Visualizer
      </h1>
      <ChartView />
    </div>
  )
}
