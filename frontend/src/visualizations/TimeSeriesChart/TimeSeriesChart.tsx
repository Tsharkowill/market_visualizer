import { useEffect, useRef } from 'react';
import * as d3 from 'd3';
import type { OhlcvBar, OverlaySeries, TooltipData } from './types';

// ── Helpers ──────────────────────────────────────────────────────────────────

const MARGIN = { top: 20, right: 30, bottom: 50, left: 60 };

function parseLocalDate(dateStr: string): Date {
  // Parse YYYY-MM-DD as a local midnight to avoid UTC offset shifts.
  // d3.timeParse with '%Y-%m-%d' produces midnight UTC; we force local.
  const [year, month, day] = dateStr.split('-').map(Number);
  return new Date(year, month - 1, day);
}

function formatDate(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function formatPrice(value: number): string {
  return value.toLocaleString('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function formatVolume(value: number): string {
  if (value >= 1e9) return `${(value / 1e9).toFixed(2)}B`;
  if (value >= 1e6) return `${(value / 1e6).toFixed(2)}M`;
  if (value >= 1e3) return `${(value / 1e3).toFixed(2)}K`;
  return value.toLocaleString('en-US');
}

// ── Component ────────────────────────────────────────────────────────────────

interface TimeSeriesChartInnerProps {
  data: OhlcvBar[];
  width: number;
  height: number;
  onTooltipChange: (tooltip: TooltipData | null) => void;
  overlays?: OverlaySeries[];
}

export function TimeSeriesChart({ data, width, height, onTooltipChange, overlays }: TimeSeriesChartInnerProps) {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);

  // Reset tooltip when data or overlays change
  useEffect(() => {
    onTooltipChange(null);
  }, [data, overlays, onTooltipChange]);

  // Build chart
  useEffect(() => {
    if (!svgRef.current) return;

    const svg = d3.select(svgRef.current);
    svg.selectAll('*').remove();

    if (data.length === 0) {
      // Nothing to draw — the caller handles the empty state
      return;
    }

    const innerWidth = Math.max(0, width - MARGIN.left - MARGIN.right);
    const innerHeight = Math.max(0, height - MARGIN.top - MARGIN.bottom);

    const startDate = parseLocalDate(data[0].trading_date);
    const endDate = parseLocalDate(data[data.length - 1].trading_date);

    // ── Scales ──
    const xScale = d3
      .scaleTime()
      .domain([startDate, endDate])
      .range([0, innerWidth]);

    // Expand y-domain to include overlay values
    const allCloseValues = data.map((d) => d.close);
    const allOverlayValues =
      overlays
        ?.flatMap((o) => o.values.map((v) => v.value))
        .filter((v): v is number => v !== null) ?? [];
    const allValues = [...allCloseValues, ...allOverlayValues];

    const yScale = d3
      .scaleLinear()
      .domain([
        d3.min(allValues) ?? 0,
        d3.max(allValues) ?? 0,
      ])
      .nice()
      .range([innerHeight, 0]);

    // ── Axes ──
    const xAxis = svg
      .append('g')
      .attr('transform', `translate(${MARGIN.left},${MARGIN.top + innerHeight})`)
      .call(
        d3
          .axisBottom(xScale)
          .ticks(Math.min(data.length, 8))
          .tickFormat((d) => formatDate(d as Date)),
      );

    xAxis.selectAll('text').attr('transform', 'rotate(-35)').style('text-anchor', 'end');

    svg
      .append('g')
      .attr('transform', `translate(${MARGIN.left},${MARGIN.top})`)
      .call(d3.axisLeft(yScale).ticks(6).tickFormat((d) => formatPrice(d as number)));

    // ── Line ──
    const line = d3
      .line<OhlcvBar>()
      .x((d) => xScale(parseLocalDate(d.trading_date)))
      .y((d) => yScale(d.close))
      .curve(d3.curveMonotoneX);

    svg
      .append('path')
      .datum(data)
      .attr('transform', `translate(${MARGIN.left},${MARGIN.top})`)
      .attr('fill', 'none')
      .attr('stroke', '#3b82f6')
      .attr('stroke-width', 2)
      .attr('d', line);

    // ── Build overlay date map (shared for rendering + tooltip) ──
    const overlayDateMap = new Map<string, Map<string, number | null>>();
    for (const series of overlays ?? []) {
      const dateMap = new Map<string, number | null>();
      for (const v of series.values) {
        dateMap.set(v.trading_date, v.value);
      }
      overlayDateMap.set(series.key, dateMap);
    }

    // ── Overlay Lines (SMA/EMA) ──
    for (const series of overlays ?? []) {
      const overlayData = data
        .filter((d) => {
          const dateMap = overlayDateMap.get(series.key);
          return dateMap?.get(d.trading_date) !== undefined;
        })
        .map((d) => ({
          ...d,
          _overlayValue: overlayDateMap.get(series.key)!.get(d.trading_date) ?? null,
        }));

      const overlayLine = d3
        .line<(typeof overlayData)[0]>()
        .x((d) => xScale(parseLocalDate(d.trading_date)))
        .y((d) => yScale(d._overlayValue ?? 0))
        .defined((d) => d._overlayValue !== null)
        .curve(d3.curveMonotoneX);

      svg
        .append('path')
        .datum(overlayData)
        .attr('transform', `translate(${MARGIN.left},${MARGIN.top})`)
        .attr('fill', 'none')
        .attr('stroke', series.color)
        .attr('stroke-width', 1.5)
        .attr('stroke-dasharray', series.key.startsWith('sma') ? 'none' : '4,3')
        .attr('d', overlayLine as unknown as string);
    }

    // ── Hover overlay ──
    const overlay = svg
      .append('rect')
      .attr('transform', `translate(${MARGIN.left},${MARGIN.top})`)
      .attr('width', innerWidth)
      .attr('height', innerHeight)
      .attr('fill', 'transparent')
      .attr('pointer-events', 'all')
      .style('cursor', 'crosshair');

    // Vertical guide + tooltip container
    const tooltipG = svg
      .append('g')
      .attr('transform', `translate(${MARGIN.left},${MARGIN.top})`)
      .attr('class', 'tooltip-group')
      .style('display', 'none');

    tooltipG.append('line').attr('class', 'tooltip-line').attr('y1', 0).attr('y2', innerHeight).attr('stroke', '#94a3b8').attr('stroke-width', 1).attr('stroke-dasharray', '3,3');
    tooltipG.append('circle').attr('class', 'tooltip-dot').attr('r', 4).attr('fill', '#3b82f6');

    const tooltipText = tooltipG.append('g').attr('class', 'tooltip-text').style('display', 'none');
    tooltipText.append('rect').attr('class', 'tooltip-bg').attr('rx', 4).attr('ry', 4).attr('fill', '#1e293b').attr('opacity', 0.9);

    // ── Interaction ──
    const bisectDate = d3.bisector<OhlcvBar, Date>((d) => parseLocalDate(d.trading_date)).center;

    function handleMouse(event: MouseEvent) {
      const [mx] = d3.pointer(event, overlay.node() as SVGRectElement);
      const xDate = xScale.invert(mx);
      let d: OhlcvBar;
      if (data.length === 1) {
        d = data[0];
      } else {
        const i = bisectDate(data, xDate, 1);
        if (i <= 0) {
          d = data[0];
        } else if (i >= data.length) {
          d = data[data.length - 1];
        } else {
          const d0 = data[i - 1];
          const d1 = data[i];
          d =
            xDate.getTime() - parseLocalDate(d0.trading_date).getTime() >
            parseLocalDate(d1.trading_date).getTime() - xDate.getTime()
              ? d1
              : d0;
        }
      }

      const xPos = xScale(parseLocalDate(d.trading_date));
      const yPos = yScale(d.close);

      tooltipG.style('display', 'block');
      tooltipG.select('.tooltip-line').attr('x1', xPos).attr('x2', xPos);
      tooltipG.select('.tooltip-dot').attr('cx', xPos).attr('cy', yPos);

      const formattedPrice = formatPrice(d.close);
      const formattedVolume = d.volume ? formatVolume(d.volume) : undefined;
      const lines = [
        `Date: ${d.trading_date}`,
        `Close: ${formattedPrice}`,
        formattedVolume ? `Volume: ${formattedVolume}` : '',
      ].filter(Boolean);

      tooltipText.style('display', 'block');
      tooltipText.selectAll('text').remove();

      // Fixed tooltip sizing (jsdom doesn't support getComputedTextLength)
      const bgWidth = 160;
      const textHeight = lines.length * 14 + 8;

      tooltipText.select('.tooltip-bg').attr('width', bgWidth).attr('height', textHeight);

      // Render lines
      const startY = 14;
      lines.forEach((line, idx) => {
        tooltipText.append('text')
          .attr('x', 6)
          .attr('y', startY + idx * 14)
          .attr('font-size', idx === 0 ? 11 : 10)
          .attr('font-weight', idx === 0 ? 600 : 400)
          .attr('fill', idx === 0 ? '#f1f5f9' : '#94a3b8')
          .text(line);
      });

      // Position tooltip text
      let tx = xPos + 10;
      let ty = yPos - textHeight - 10;
      if (tx + bgWidth > innerWidth) tx = xPos - bgWidth - 10;
      if (ty < 0) ty = yPos + 10;
      tooltipText.attr('transform', `translate(${tx},${ty})`);

      const tooltipData: TooltipData = {
        date: d.trading_date,
        open: d.open,
        high: d.high,
        low: d.low,
        close: d.close,
        volume: d.volume,
        formattedPrice,
        formattedVolume,
        overlayValues: overlays
          ? overlays
              .map((o) => {
                const dateMap = overlayDateMap.get(o.key);
                const value = dateMap?.get(d.trading_date);
                return value !== undefined && value !== null
                  ? `${o.label}: ${formatPrice(value)}`
                  : null;
              })
              .filter((v): v is string => v !== null)
          : undefined,
      };
      onTooltipChange(tooltipData);
    }

    overlay.on('mousemove', (_event: MouseEvent) => handleMouse(_event));
    overlay.on('mouseleave', () => {
      tooltipG.style('display', 'none');
      tooltipText.style('display', 'none');
      onTooltipChange(null);
    });

    // Cleanup function
    const cleanup = () => {
      overlay.on('mousemove', null);
      overlay.on('mouseleave', null);
    };

    return cleanup;
  }, [data, width, height, onTooltipChange, overlays]);

  return (
    <div ref={containerRef} style={{ width, height, position: 'relative' }}>
      <svg ref={svgRef} width={width} height={height} style={{ display: 'block' }} />
    </div>
  );
}
