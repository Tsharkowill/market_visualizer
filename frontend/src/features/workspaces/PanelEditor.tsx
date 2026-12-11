/**
 * PanelEditor — per-panel configuration UI.
 *
 * Renders asset selector, date range, and overlay configuration for a single
 * panel within a workspace.
 */

import { useState, useEffect } from 'react';
import { DEFAULT_PANEL_COLORS } from './utils';
import type { IndicatorSpec } from '../../api/client';
import type { OverlayType } from '../../visualizations/TimeSeriesChart/types';

const PANEL_OVERLAY_PRESETS: { type: OverlayType; window: number }[] = [
  { type: 'sma', window: 20 },
  { type: 'sma', window: 50 },
  { type: 'sma', window: 200 },
  { type: 'ema', window: 12 },
  { type: 'ema', window: 26 },
];

interface PanelEditorProps {
  panelId: string;
  title: string;
  assetId: string;
  datasetId: string;
  datePreset: string;
  startDate: string;
  endDate: string;
  overlays: IndicatorSpec[];
  isEditing: boolean;
  onStartEdit: () => void;
  onFinishEdit: () => void;
  onUpdateConfig: (config: Partial<Omit<PanelEditorProps, 'onStartEdit' | 'onFinishEdit' | 'onUpdateConfig'>>) => void;
  onRemove: () => void;
  onMoveUp: (() => void) | undefined;
  onMoveDown: (() => void) | undefined;
  canMoveUp: boolean;
  canMoveDown: boolean;
  onAddOverlay: (type: OverlayType, window: number) => void;
  onRemoveOverlay: (type: OverlayType, window: number) => void;
}

export function PanelEditor({
  title,
  assetId,
  datePreset,
  startDate,
  endDate,
  overlays,
  isEditing,
  onStartEdit,
  onFinishEdit,
  onUpdateConfig,
  onRemove,
  onMoveUp,
  onMoveDown,
  canMoveUp,
  canMoveDown,
  onAddOverlay,
  onRemoveOverlay,
}: PanelEditorProps) {
  const [localTitle, setLocalTitle] = useState(title);
  const [localAssetId, setLocalAssetId] = useState(assetId);
  const [localDatePreset, setLocalDatePreset] = useState(datePreset);
  const [localStartDate, setLocalStartDate] = useState(startDate);
  const [localEndDate, setLocalEndDate] = useState(endDate);

  // Sync local state with props when panel opens for editing
  useEffect(() => {
    if (isEditing) {
      setLocalTitle(title);
      setLocalAssetId(assetId);
      setLocalDatePreset(datePreset);
      setLocalStartDate(startDate);
      setLocalEndDate(endDate);
    }
  }, [isEditing, title, assetId, datePreset, startDate, endDate]);

  const handleSave = () => {
    onUpdateConfig({
      title: localTitle,
      assetId: localAssetId,
      datePreset: localDatePreset,
      startDate: localStartDate,
      endDate: localEndDate,
    });
    onFinishEdit();
  };

  const handleCancel = () => {
    // Reset to props values
    setLocalTitle(title);
    setLocalAssetId(assetId);
    setLocalDatePreset(datePreset);
    setLocalStartDate(startDate);
    setLocalEndDate(endDate);
    onFinishEdit();
  };

  const handleAddPreset = (type: OverlayType, window: number) => {
    onAddOverlay(type, window);
  };

  return (
    <div
      style={{
        background: 'white',
        borderRadius: 8,
        border: '1px solid #e2e8f0',
        overflow: 'hidden',
      }}
    >
      {/* Header */}
      <div
        style={{
          padding: '10px 16px',
          background: '#f8fafc',
          borderBottom: '1px solid #e2e8f0',
          display: 'flex',
          alignItems: 'center',
          gap: 8,
        }}
      >
        {/* Move buttons */}
        <button
          onClick={onMoveUp}
          disabled={!canMoveUp}
          title="Move up"
          style={{
            padding: '2px 6px',
            background: canMoveUp ? '#f1f5f9' : '#f8fafc',
            border: '1px solid #e2e8f0',
            borderRadius: 4,
            cursor: canMoveUp ? 'pointer' : 'default',
            fontSize: 12,
            color: canMoveUp ? '#475569' : '#cbd5e1',
            opacity: canMoveUp ? 1 : 0.5,
          }}
        >
          ▲
        </button>
        <button
          onClick={onMoveDown}
          disabled={!canMoveDown}
          title="Move down"
          style={{
            padding: '2px 6px',
            background: canMoveDown ? '#f1f5f9' : '#f8fafc',
            border: '1px solid #e2e8f0',
            borderRadius: 4,
            cursor: canMoveDown ? 'pointer' : 'default',
            fontSize: 12,
            color: canMoveDown ? '#475569' : '#cbd5e1',
            opacity: canMoveDown ? 1 : 0.5,
          }}
        >
          ▼
        </button>

        <span style={{ flex: 1 }}>
          {isEditing ? (
            <input
              type="text"
              value={localTitle}
              onChange={(e) => setLocalTitle(e.target.value)}
              placeholder="Panel title..."
              style={{
                width: '100%',
                padding: '4px 8px',
                fontSize: 14,
                fontWeight: 600,
                border: '1px solid #e2e8f0',
                borderRadius: 4,
                outline: 'none',
                boxSizing: 'border-box',
              }}
            />
          ) : (
            <span style={{ fontSize: 14, fontWeight: 600, color: '#1e293b' }}>
              {title || 'Untitled Panel'}
            </span>
          )}
        </span>

        {/* Action buttons */}
        {isEditing ? (
          <>
            <button
              onClick={handleSave}
              style={{
                padding: '4px 12px',
                background: '#10b981',
                color: 'white',
                border: 'none',
                borderRadius: 4,
                cursor: 'pointer',
                fontSize: 12,
                fontWeight: 500,
              }}
            >
              Save
            </button>
            <button
              onClick={handleCancel}
              style={{
                padding: '4px 12px',
                background: '#f1f5f9',
                color: '#475569',
                border: 'none',
                borderRadius: 4,
                cursor: 'pointer',
                fontSize: 12,
                fontWeight: 500,
              }}
            >
              Cancel
            </button>
          </>
        ) : (
          <>
            <button
              onClick={onStartEdit}
              style={{
                padding: '4px 12px',
                background: '#f1f5f9',
                color: '#475569',
                border: 'none',
                borderRadius: 4,
                cursor: 'pointer',
                fontSize: 12,
                fontWeight: 500,
              }}
            >
              Edit
            </button>
            <button
              onClick={onRemove}
              style={{
                padding: '4px 8px',
                background: 'transparent',
                color: '#ef4444',
                border: 'none',
                borderRadius: 4,
                cursor: 'pointer',
                fontSize: 12,
              }}
              title="Remove panel"
            >
              ✕
            </button>
          </>
        )}
      </div>

      {/* Config panel (only when editing) */}
      {isEditing && (
        <div style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 12 }}>
          {/* Asset selector */}
          <div>
            <label
              style={{
                display: 'block',
                fontSize: 12,
                fontWeight: 500,
                color: '#64748b',
                marginBottom: 4,
              }}
            >
              Asset
            </label>
            <input
              type="text"
              value={localAssetId}
              onChange={(e) => setLocalAssetId(e.target.value)}
              placeholder="e.g. AAPL, MSFT, TSLA"
              style={{
                width: '100%',
                padding: '6px 10px',
                fontSize: 13,
                border: '1px solid #e2e8f0',
                borderRadius: 6,
                outline: 'none',
                boxSizing: 'border-box',
              }}
            />
          </div>

          {/* Date preset */}
          <div>
            <label
              style={{
                display: 'block',
                fontSize: 12,
                fontWeight: 500,
                color: '#64748b',
                marginBottom: 4,
              }}
            >
              Date Range
            </label>
            <select
              value={localDatePreset}
              onChange={(e) => setLocalDatePreset(e.target.value)}
              style={{
                width: '100%',
                padding: '6px 10px',
                fontSize: 13,
                border: '1px solid #e2e8f0',
                borderRadius: 6,
                outline: 'none',
                background: 'white',
                boxSizing: 'border-box',
              }}
            >
              <option value="1M">1 Month</option>
              <option value="3M">3 Months</option>
              <option value="6M">6 Months</option>
              <option value="1Y">1 Year</option>
              <option value="5Y">5 Years</option>
              <option value="ALL">All</option>
              <option value="CUSTOM">Custom...</option>
            </select>
          </div>

          {/* Custom dates */}
          {localDatePreset === 'CUSTOM' && (
            <div style={{ display: 'flex', gap: 8 }}>
              <div style={{ flex: 1 }}>
                <label
                  style={{
                    display: 'block',
                    fontSize: 11,
                    color: '#94a3b8',
                    marginBottom: 2,
                  }}
                >
                  Start Date
                </label>
                <input
                  type="date"
                  value={localStartDate}
                  onChange={(e) => setLocalStartDate(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '6px 10px',
                    fontSize: 13,
                    border: '1px solid #e2e8f0',
                    borderRadius: 6,
                    outline: 'none',
                    boxSizing: 'border-box',
                  }}
                />
              </div>
              <div style={{ flex: 1 }}>
                <label
                  style={{
                    display: 'block',
                    fontSize: 11,
                    color: '#94a3b8',
                    marginBottom: 2,
                  }}
                >
                  End Date
                </label>
                <input
                  type="date"
                  value={localEndDate}
                  onChange={(e) => setLocalEndDate(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '6px 10px',
                    fontSize: 13,
                    border: '1px solid #e2e8f0',
                    borderRadius: 6,
                    outline: 'none',
                    boxSizing: 'border-box',
                  }}
                />
              </div>
            </div>
          )}

          {/* Overlays */}
          <div>
            <label
              style={{
                display: 'block',
                fontSize: 12,
                fontWeight: 500,
                color: '#64748b',
                marginBottom: 4,
              }}
            >
              Overlays
            </label>

            {/* Active overlays */}
            {overlays.length > 0 && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginBottom: 8 }}>
                {overlays.map((overlay) => (
                  <span
                    key={`${overlay.type}_${overlay.window}`}
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: 4,
                      padding: '2px 8px',
                      background: `${DEFAULT_PANEL_COLORS[overlay.type]}20`,
                      border: `1px solid ${DEFAULT_PANEL_COLORS[overlay.type]}40`,
                      borderRadius: 12,
                      fontSize: 12,
                      color: DEFAULT_PANEL_COLORS[overlay.type],
                    }}
                  >
                    {overlay.type.toUpperCase()} {overlay.window}
                    <button
                      onClick={() => onRemoveOverlay(overlay.type, overlay.window)}
                      style={{
                        background: 'transparent',
                        border: 'none',
                        color: DEFAULT_PANEL_COLORS[overlay.type],
                        cursor: 'pointer',
                        padding: 0,
                        fontSize: 12,
                        lineHeight: 1,
                      }}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            )}

            {/* Add preset overlays */}
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
              {PANEL_OVERLAY_PRESETS.map((preset) => {
                const isAdded = overlays.some(
                  (o) => o.type === preset.type && o.window === preset.window,
                );
                return (
                  <button
                    key={`${preset.type}_${preset.window}`}
                    onClick={() => handleAddPreset(preset.type, preset.window)}
                    disabled={isAdded}
                    style={{
                      padding: '3px 10px',
                      background: isAdded ? '#f1f5f9' : '#f8fafc',
                      border: `1px solid ${isAdded ? '#e2e8f0' : DEFAULT_PANEL_COLORS[preset.type]}40`,
                      borderRadius: 4,
                      cursor: isAdded ? 'default' : 'pointer',
                      fontSize: 12,
                      color: isAdded ? '#94a3b8' : DEFAULT_PANEL_COLORS[preset.type],
                      textDecoration: isAdded ? 'line-through' : 'none',
                    }}
                  >
                    + {preset.type.toUpperCase()} {preset.window}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
