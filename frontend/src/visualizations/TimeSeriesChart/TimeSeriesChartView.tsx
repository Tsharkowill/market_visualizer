import { useEffect, useState } from 'react';
import { TimeSeriesChart } from './TimeSeriesChart';
import type { OhlcvBar, OverlaySeries, TooltipData } from './types';

export type { OhlcvBar, OverlaySeries, TooltipData } from './types';

export interface TimeSeriesChartViewProps {
  data: OhlcvBar[];
  isLoading: boolean;
  error: string | null;
  width?: number;
  height?: number;
  overlays?: OverlaySeries[];
}

export function TimeSeriesChartView({ data, isLoading, error, width = 800, height = 400, overlays }: TimeSeriesChartViewProps) {
  const [containerWidth, setContainerWidth] = useState(width);
  const [ref, setRef] = useState<HTMLDivElement | null>(null);

  // ResizeObserver
  useEffect(() => {
    const el = ref;
    if (!el) return;
    const observer = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const { width: w } = entry.contentRect;
        if (w > 0) setContainerWidth(w);
      }
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [ref]);

  const [tooltip, setTooltip] = useState<TooltipData | null>(null);

  return (
    <div
      ref={setRef}
      style={{
        position: 'relative',
        width: '100%',
        minHeight: height,
        display: 'flex',
        flexDirection: 'column',
        gap: 8,
      }}
    >
      {/* Tooltip overlay */}
      {tooltip && (
        <div
          data-testid="chart-tooltip"
          style={{
            position: 'absolute',
            top: 8,
            right: 16,
            background: '#1e293b',
            color: '#f1f5f9',
            borderRadius: 6,
            padding: '8px 12px',
            fontSize: 12,
            lineHeight: 1.5,
            pointerEvents: 'none',
            zIndex: 10,
            boxShadow: '0 2px 8px rgba(0,0,0,0.3)',
          }}
        >
          <div style={{ fontWeight: 600, marginBottom: 2 }}>
            {tooltip.date}
          </div>
          <div>Close: {tooltip.formattedPrice}</div>
          {tooltip.open !== undefined && (
            <div>
              O:{tooltip.open.toFixed(2)} H:{(tooltip.high ?? 0).toFixed(2)} L:{(tooltip.low ?? 0).toFixed(2)}
            </div>
          )}
          {tooltip.volume !== undefined && (
            <div>Vol: {tooltip.formattedVolume}</div>
          )}
          {tooltip.overlayValues && tooltip.overlayValues.length > 0 && (
            <div style={{ marginTop: 4, borderTop: '1px solid #334155', paddingTop: 4 }}>
              {tooltip.overlayValues.map((ov, i) => (
                <div key={i}>{ov}</div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Error state */}
      {error && (
        <div data-testid="chart-error" style={{ color: '#ef4444', padding: 16 }}>
          Error loading chart data: {error}
        </div>
      )}

      {/* Loading state */}
      {isLoading && !error && (
        <div data-testid="chart-loading" style={{ padding: 16, color: '#64748b' }}>
          Loading chart data...
        </div>
      )}

      {/* Chart */}
      <div style={{ flex: 1, minWidth: 0 }}>
        {data && data.length > 0 && !isLoading ? (
          <TimeSeriesChart
            data={data}
            width={containerWidth}
            height={Math.max(height - 40, 100)}
            onTooltipChange={setTooltip}
            overlays={overlays}
          />
        ) : !error && !isLoading ? (
          <div data-testid="chart-empty" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', color: '#94a3b8' }}>
            No data available
          </div>
        ) : null}
      </div>
    </div>
  );
}
