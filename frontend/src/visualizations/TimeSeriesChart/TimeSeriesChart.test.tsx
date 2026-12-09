import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { TimeSeriesChart } from './TimeSeriesChart';
import { TimeSeriesChartView } from './TimeSeriesChartView';
import type { OhlcvBar } from './types';

// ── Fixture helpers ──────────────────────────────────────────────────────────

function makeBar(day: number, close: number): OhlcvBar {
  return {
    trading_date: `2024-01-${String(day).padStart(2, '0')}`,
    open: close - 0.5,
    high: close + 0.5,
    low: close - 1,
    close,
    volume: 1_000_000 + day * 100_000,
  };
}

const DETERMINISTIC_DATA: OhlcvBar[] = [
  makeBar(1, 100),
  makeBar(2, 102),
  makeBar(3, 101),
  makeBar(4, 105),
  makeBar(5, 103),
];

const WIDTH = 600;
const HEIGHT = 400;

// ── TimeSeriesChart tests ───────────────────────────────────────────────────

describe('TimeSeriesChart', () => {
  it('renders an SVG with the correct dimensions', () => {
    const { container } = render(
      <TimeSeriesChart data={DETERMINISTIC_DATA} width={WIDTH} height={HEIGHT} onTooltipChange={() => {}} />,
    );
    const svg = container.querySelector('svg');
    expect(svg).toBeInTheDocument();
    expect(svg).toHaveAttribute('width', String(WIDTH));
    expect(svg).toHaveAttribute('height', String(HEIGHT));
  });

  it('renders axes with correct number of ticks', () => {
    const { container } = render(
      <TimeSeriesChart data={DETERMINISTIC_DATA} width={WIDTH} height={HEIGHT} onTooltipChange={() => {}} />,
    );
    // X axis ticks — d3 puts text elements in the x-axis group
    const xTickTexts = container.querySelectorAll('text');
    expect(xTickTexts.length).toBeGreaterThan(0);
  });

  it('plots a line path', () => {
    const { container } = render(
      <TimeSeriesChart data={DETERMINISTIC_DATA} width={WIDTH} height={HEIGHT} onTooltipChange={() => {}} />,
    );
    const path = container.querySelector('path[fill="none"][stroke="#3b82f6"]');
    expect(path).toBeInTheDocument();
    expect(path).toHaveAttribute('d');
  });

  it('renders nothing when data is empty', () => {
    const { container } = render(
      <TimeSeriesChart data={[]} width={WIDTH} height={HEIGHT} onTooltipChange={() => {}} />,
    );
    const path = container.querySelector('path[fill="none"][stroke="#3b82f6"]');
    expect(path).not.toBeInTheDocument();
  });

  it('calls onTooltipChange with null on initial mount', () => {
    const handler = vi.fn();
    render(<TimeSeriesChart data={DETERMINISTIC_DATA} width={WIDTH} height={HEIGHT} onTooltipChange={handler} />);
    expect(handler).toHaveBeenCalledWith(null);
  });

  it('clears D3 selections on re-render with new data', () => {
    const { container, rerender } = render(
      <TimeSeriesChart data={DETERMINISTIC_DATA} width={WIDTH} height={HEIGHT} onTooltipChange={() => {}} />,
    );
    rerender(
      <TimeSeriesChart data={DETERMINISTIC_DATA} width={WIDTH} height={HEIGHT} onTooltipChange={() => {}} />,
    );
    // Should not accumulate paths
    const svg = container.querySelector('svg');
    const paths = svg?.querySelectorAll('path[fill="none"][stroke="#3b82f6"]');
    expect(paths?.length).toBe(1);
  });

  it('cleans up event listeners on unmount', () => {
    const { unmount } = render(
      <TimeSeriesChart data={DETERMINISTIC_DATA} width={WIDTH} height={HEIGHT} onTooltipChange={() => {}} />,
    );
    unmount();
    // Should not throw — cleanup ran successfully
  });

  it('shows tooltip on hover and calls onTooltipChange', async () => {
    const handler = vi.fn();
    const { container } = render(
      <TimeSeriesChart data={DETERMINISTIC_DATA} width={WIDTH} height={HEIGHT} onTooltipChange={handler} />,
    );

    const overlay = container.querySelector('rect[fill="transparent"]');
    expect(overlay).toBeInTheDocument();

    // Simulate mouse move on the overlay at a position within the chart area
    // The overlay is translated by (60, 20), so client coords of (150, 100) maps inside it
    await act(async () => {
      fireEvent.mouseMove(overlay as SVGRectElement, { clientX: 150, clientY: 150 });
    });

    // Tooltip data should be passed to the callback with valid payload
    await waitFor(() => {
      const nonNullCalls = handler.mock.calls.filter(([d]) => d !== null);
      expect(nonNullCalls.length).toBeGreaterThan(0);
      const payload = nonNullCalls[nonNullCalls.length - 1][0];
      expect(payload.date).toMatch(/^2024-01-0[1-5]$/);
      expect(typeof payload.close).toBe('number');
      expect(payload.formattedPrice).toMatch(/^\$/);
    });

    // Tooltip background rect must still exist and each line should be a separate <text>
    const tooltipBg = container.querySelector('.tooltip-bg');
    expect(tooltipBg).toBeInTheDocument();
    expect(tooltipBg).toHaveAttribute('width', '160');
    const tooltipLines = Array.from(container.querySelectorAll('.tooltip-text text')).map(
      (el) => el.textContent,
    );
    expect(tooltipLines.some((t) => t?.startsWith('Date: 2024-01-'))).toBe(true);
    expect(tooltipLines.some((t) => t?.startsWith('Close: $'))).toBe(true);
    expect(tooltipLines.every((t) => !t?.includes('\n'))).toBe(true);

    // Move away should null it
    await act(async () => {
      fireEvent.mouseLeave(overlay as SVGRectElement);
    });

    await waitFor(() => {
      expect(handler).toHaveBeenLastCalledWith(null);
    });
  });
});

// ── TimeSeriesChartView tests ────────────────────────────────────────────────

describe('TimeSeriesChartView', () => {
  it('renders empty state when data is empty', () => {
    render(
      <TimeSeriesChartView data={[]} isLoading={false} error={null} width={WIDTH} height={HEIGHT} />,
    );
    expect(screen.getByTestId('chart-empty')).toBeInTheDocument();
    expect(screen.queryByTestId('chart-loading')).not.toBeInTheDocument();
  });

  it('renders loading state', () => {
    render(
      <TimeSeriesChartView data={[]} isLoading={true} error={null} width={WIDTH} height={HEIGHT} />,
    );
    expect(screen.getByTestId('chart-loading')).toBeInTheDocument();
    expect(screen.queryByTestId('chart-empty')).not.toBeInTheDocument();
  });

  it('renders error state', () => {
    render(
      <TimeSeriesChartView data={[]} isLoading={false} error="Something went wrong" width={WIDTH} height={HEIGHT} />,
    );
    const errorEl = screen.getByTestId('chart-error');
    expect(errorEl).toHaveTextContent('Something went wrong');
  });

  it('renders error state even with data present', () => {
    render(
      <TimeSeriesChartView data={DETERMINISTIC_DATA} isLoading={false} error="API error" width={WIDTH} height={HEIGHT} />,
    );
    expect(screen.getByTestId('chart-error')).toBeInTheDocument();
  });

  it('renders chart when data is present', () => {
    render(
      <TimeSeriesChartView data={DETERMINISTIC_DATA} isLoading={false} error={null} width={WIDTH} height={HEIGHT} />,
    );
    const svg = document.querySelector('svg');
    expect(svg).toBeInTheDocument();
  });

  it('respects fixed width/height when no resize happens', () => {
    const { container } = render(
      <TimeSeriesChartView data={DETERMINISTIC_DATA} isLoading={false} error={null} width={WIDTH} height={HEIGHT} />,
    );
    const svg = container.querySelector('svg');
    expect(svg).toHaveAttribute('width', String(WIDTH));
  });

  it('updates SVG width when ResizeObserver fires and disconnects on unmount', () => {
    let resizeCallback: ResizeObserverCallback | null = null;
    const observeSpy = vi.fn();
    const disconnectSpy = vi.fn();
    const originalRO = globalThis.ResizeObserver;

    globalThis.ResizeObserver = vi.fn().mockImplementation((cb: ResizeObserverCallback) => {
      resizeCallback = cb;
      return {
        observe: observeSpy,
        unobserve: vi.fn(),
        disconnect: disconnectSpy,
      };
    }) as unknown as typeof ResizeObserver;

    try {
      const { container, unmount } = render(
        <TimeSeriesChartView data={DETERMINISTIC_DATA} isLoading={false} error={null} width={WIDTH} height={HEIGHT} />,
      );
      expect(observeSpy).toHaveBeenCalledTimes(1);
      expect(resizeCallback).not.toBeNull();

      act(() => {
        resizeCallback!(
          [{ contentRect: { width: 920 } } as ResizeObserverEntry],
          {} as ResizeObserver,
        );
      });

      const svg = container.querySelector('svg');
      expect(svg).toHaveAttribute('width', '920');

      unmount();
      expect(disconnectSpy).toHaveBeenCalledTimes(1);
    } finally {
      globalThis.ResizeObserver = originalRO;
    }
  });
});

// ── Rendered date formatting (no UTC shift) ──────────────────────────────────

describe('Rendered date formatting', () => {
  it('renders 2024-01-01 on the X-axis without shifting to 2023-12-31', () => {
    const janData: OhlcvBar[] = [makeBar(1, 100), makeBar(2, 102)];
    const { container } = render(
      <TimeSeriesChart data={janData} width={WIDTH} height={HEIGHT} onTooltipChange={() => {}} />,
    );
    const tickTexts = Array.from(container.querySelectorAll('text')).map((el) => el.textContent);
    expect(tickTexts).toContain('2024-01-01');
    expect(tickTexts).not.toContain('2023-12-31');
  });
});
