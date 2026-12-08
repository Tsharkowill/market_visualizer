import type { DatePreset } from './types'

interface DateRangeControlsProps {
  startDate: string
  endDate: string
  onStartDateChange: (date: string) => void
  onEndDateChange: (date: string) => void
  onPresetSelect: (preset: DatePreset) => void
  disabled?: boolean
}

const PRESETS: { label: string; value: DatePreset }[] = [
  { label: '1Y', value: '1y' },
  { label: '5Y', value: '5y' },
  { label: 'Max', value: 'max' },
]

export function DateRangeControls({
  startDate,
  endDate,
  onStartDateChange,
  onEndDateChange,
  onPresetSelect,
  disabled = false,
}: DateRangeControlsProps) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      <label style={{ fontWeight: 600, fontSize: 13 }}>Date Range</label>

      {/* Preset buttons */}
      <div data-testid="date-presets" style={{ display: 'flex', gap: 4 }}>
        {PRESETS.map((preset) => (
          <button
            key={preset.value}
            data-testid={`date-preset-${preset.value}`}
            onClick={() => onPresetSelect(preset.value)}
            disabled={disabled}
            style={{
              padding: '4px 12px',
              borderRadius: 4,
              border: '1px solid #cbd5e1',
              background: '#fff',
              cursor: 'pointer',
              fontSize: 12,
              fontWeight: 500,
              color: '#334155',
            }}
          >
            {preset.label}
          </button>
        ))}
      </div>

      {/* Date inputs */}
      <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          <label htmlFor="start-date" style={{ fontSize: 11, color: '#64748b' }}>
            Start
          </label>
          <input
            id="start-date"
            data-testid="date-start-input"
            type="date"
            value={startDate}
            onChange={(e) => onStartDateChange(e.target.value)}
            disabled={disabled}
            style={{
              padding: '6px 10px',
              borderRadius: 6,
              border: '1px solid #cbd5e1',
              fontSize: 13,
              outline: 'none',
              minWidth: 160,
            }}
          />
        </div>
        <span style={{ color: '#94a3b8', marginTop: 16 }}>-</span>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          <label htmlFor="end-date" style={{ fontSize: 11, color: '#64748b' }}>
            End
          </label>
          <input
            id="end-date"
            data-testid="date-end-input"
            type="date"
            value={endDate}
            onChange={(e) => onEndDateChange(e.target.value)}
            disabled={disabled}
            style={{
              padding: '6px 10px',
              borderRadius: 6,
              border: '1px solid #cbd5e1',
              fontSize: 13,
              outline: 'none',
              minWidth: 160,
            }}
          />
        </div>
      </div>
    </div>
  )
}
