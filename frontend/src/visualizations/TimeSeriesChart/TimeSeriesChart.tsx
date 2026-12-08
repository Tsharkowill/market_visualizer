import { useEffect, useRef } from 'react';
import * as d3 from 'd3';
import type { OhlcvBar, TooltipData } from './types';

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
}

export function TimeSeriesChart({ data, width, height, onTooltipChange }: TimeSeriesChartInnerProps) {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);

  // Reset tooltip when data changes
  useEffect(() => {
    onTooltipChange(null);
  }, [data, onTooltipChange]);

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

    const yScale = d3
      .scaleLinear()
      .domain([
        d3.min(data, (d) => d.close) ?? 0,
        d3.max(data, (d) => d.close) ?? 0,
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
    tooltipText.append('text').attr('class', 'tooltip-title').attr('fill', '#f1f5f9').attr('font-size', 11).attr('font-weight', 600);
    tooltipText.append('text').attr('class', 'tooltip-price').attr('fill', '#94a3b8').attr('font-size', 10);
    tooltipText.append('text').attr('class', 'tooltip-volume').attr('fill', '#94a3b8').attr('font-size', 10);

    // ── Interaction ──
    const bisectDate = d3.bisector<OhlcvBar, Date>((d) => parseLocalDate(d.trading_date)).center;

    function handleMouse(event: MouseEvent) {
      const [mx] = d3.pointer(event, overlay.node() as SVGRectElement);
      const xDate = xScale.invert(mx);
      const i = bisectDate(data, xDate, 1);
      if (i < 0 || i >= data.length) return;

      const d0 = data[i - 1];
      const d1 = data[i];
      const d = xDate.getTime() - parseLocalDate(d0.trading_date).getTime() > parseLocalDate(d1.trading_date).getTime() - xDate.getTime() ? d1 : d0;

      const xPos = xScale(parseLocalDate(d.trading_date));
      const yPos = yScale(d.close);

      tooltipG.style('display', 'block');
      tooltipG.select('.tooltip-line').attr('x1', xPos).attr('x2', xPos);
      tooltipG.select('.tooltip-dot').attr('cx', xPos).attr('cy', yPos);

      const formattedPrice = formatPrice(d.close);
      const formattedVolume = d.volume ? formatVolume(d.volume) : undefined;
      const titleText = `Date: ${d.trading_date}\nClose: ${formattedPrice}`;
      const priceText = formattedPrice;
      const volumeText = formattedVolume ? `Volume: ${formattedVolume}` : '';

      const lines = [titleText, priceText, volumeText].filter(Boolean);

      tooltipText.style('display', 'block');
      tooltipText.selectAll('*').remove();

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
  }, [data, width, height, onTooltipChange]);

  return (
    <div ref={containerRef} style={{ width, height, position: 'relative' }}>
      <svg ref={svgRef} width={width} height={height} style={{ display: 'block' }} />
    </div>
  );
}
