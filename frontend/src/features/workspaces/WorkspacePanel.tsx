/**
 * WorkspacePanel — one `price_time_series` panel: config controls + chart.
 * Overlays (SMA/EMA) are computed by the backend and drawn on the same axis.
 */

import { useEffect, useMemo, useState } from 'react';
import { fetchIndicators } from '../../api/client';
import { TimeSeriesChartView } from '../../visualizations/TimeSeriesChart/TimeSeriesChartView';
import type { OhlcvBar, OverlaySeries } from '../../visualizations/TimeSeriesChart/types';
import { MAX_OVERLAYS, type OverlayDraft, type PanelDraft } from './panelModel';
import { DATE_PRESETS, buildOverlaySeries, presetStartDate, type DatePresetValue } from './utils';

interface Props {
  panel: PanelDraft;
  index: number;
  count: number;
  columns: 1 | 2;
  canRemove: boolean;
  onChange: (patch: Partial<PanelDraft>) => void;
  onMove: (delta: number) => void;
  onRemove: () => void;
}

export function WorkspacePanel({ panel, index, count, columns, canRemove, onChange, onMove, onRemove }: Props) {
  const [bars, setBars] = useState<OhlcvBar[]>([]);
  const [series, setSeries] = useState<OverlaySeries[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [newType, setNewType] = useState<'sma' | 'ema'>('sma');
  const [newWindow, setNewWindow] = useState(50);

  const overlayKey = JSON.stringify(panel.overlays);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    const hasExplicitDates = Boolean(panel.start_date && panel.end_date);
    fetchIndicators(panel.asset_id, {
      dataset_id: panel.dataset_id,
      start_date: hasExplicitDates ? panel.start_date : presetStartDate(panel.preset),
      end_date: hasExplicitDates ? panel.end_date : null,
      overlays: JSON.parse(overlayKey) as OverlayDraft[],
    })
      .then((res) => {
        if (cancelled) return;
        const data = res.bars as unknown as OhlcvBar[];
        setBars(data);
        setSeries(
          buildOverlaySeries(
            data.map((b) => b.trading_date),
            res.overlays,
          ),
        );
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setBars([]);
          setSeries([]);
          setError(e instanceof Error ? e.message : String(e));
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [panel.asset_id, panel.dataset_id, panel.preset, panel.start_date, panel.end_date, overlayKey]);

  const exists = useMemo(
    () => panel.overlays.some((o) => o.type === newType && o.window === newWindow),
    [panel.overlays, newType, newWindow],
  );

  function addOverlay() {
    if (!Number.isInteger(newWindow) || newWindow < 1 || exists || panel.overlays.length >= MAX_OVERLAYS) return;
    onChange({ overlays: [...panel.overlays, { type: newType, window: newWindow }] });
  }

  return (
    <section
      data-testid={`panel-${panel.panel_id}`}
      style={{
        gridColumn: columns === 2 && panel.span === 2 ? 'span 2' : 'span 1',
        border: '1px solid #e2e8f0',
        borderRadius: 8,
        padding: 12,
        display: 'flex',
        flexDirection: 'column',
        gap: 8,
        minWidth: 0,
      }}
    >
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
        <input
          aria-label="Panel title"
          value={panel.title}
          onChange={(e) => onChange({ title: e.target.value })}
          style={{ fontWeight: 600, padding: '4px 8px' }}
        />
        <span style={{ fontSize: 12, color: '#64748b' }}>{panel.asset_id}</span>
        <select
          aria-label="Date range"
          value={panel.preset}
          onChange={(e) =>
            onChange({
              preset: e.target.value as DatePresetValue,
              start_date: null,
              end_date: null,
            })
          }
        >
          {DATE_PRESETS.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
        {columns === 2 && (
          <label style={{ fontSize: 12 }}>
            <input
              type="checkbox"
              checked={panel.span === 2}
              onChange={(e) => onChange({ span: e.target.checked ? 2 : 1 })}
            />{' '}
            Full width
          </label>
        )}
        <span style={{ marginLeft: 'auto', display: 'flex', gap: 4 }}>
          <button type="button" aria-label="Move panel up" disabled={index === 0} onClick={() => onMove(-1)}>
            ↑
          </button>
          <button type="button" aria-label="Move panel down" disabled={index === count - 1} onClick={() => onMove(1)}>
            ↓
          </button>
          <button type="button" aria-label="Remove panel" disabled={!canRemove} onClick={onRemove}>
            Remove
          </button>
        </span>
      </div>

      <div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap', fontSize: 12 }}>
        Overlays:
        {panel.overlays.map((o) => (
          <span key={`${o.type}_${o.window}`} style={{ background: '#f1f5f9', borderRadius: 4, padding: '2px 6px' }}>
            {o.type.toUpperCase()}({o.window}){' '}
            <button
              type="button"
              aria-label={`Remove ${o.type.toUpperCase()} ${o.window}`}
              onClick={() =>
                onChange({ overlays: panel.overlays.filter((x) => !(x.type === o.type && x.window === o.window)) })
              }
            >
              ×
            </button>
          </span>
        ))}
        <select aria-label="Overlay type" value={newType} onChange={(e) => setNewType(e.target.value as 'sma' | 'ema')}>
          <option value="sma">SMA</option>
          <option value="ema">EMA</option>
        </select>
        <input
          aria-label="Overlay window"
          type="number"
          min={1}
          value={newWindow}
          onChange={(e) => setNewWindow(Number(e.target.value))}
          style={{ width: 64 }}
        />
        <button
          type="button"
          onClick={addOverlay}
          disabled={!Number.isInteger(newWindow) || newWindow < 1 || exists || panel.overlays.length >= MAX_OVERLAYS}
        >
          Add overlay
        </button>
      </div>

      <TimeSeriesChartView data={bars} isLoading={loading} error={error} height={300} overlays={series} />
    </section>
  );
}
