import { describe, expect, it } from 'vitest';
import {
  generatePanelId,
  formatDate,
  presetStartDate,
  buildOverlaySeries,
  DEFAULT_PANEL_COLORS,
} from './utils';

describe('workspace/utils', () => {
  it('generates unique panel ids', () => {
    const a = generatePanelId();
    expect(a.startsWith('panel-')).toBe(true);
    expect(generatePanelId()).not.toBe(a);
  });

  it('formats a Date as YYYY-MM-DD', () => {
    expect(formatDate(new Date('2024-03-05T00:00:00Z'))).toBe('2024-03-05');
  });

  it('computes preset start dates', () => {
    const today = new Date('2025-06-15T12:00:00Z');
    expect(presetStartDate('1Y', today)).toBe('2024-06-15');
    expect(presetStartDate('1M', today)).toBe('2025-05-15');
    expect(presetStartDate('5Y', today)).toBe('2020-06-15');
    expect(presetStartDate('MAX', today)).toBeNull();
  });

  it('builds overlay series aligned to trading dates with null warmup', () => {
    const series = buildOverlaySeries(['2025-01-01', '2025-01-02'], {
      sma_2: [null, 1.5],
      ema_3: [null, null],
    });
    expect(series).toHaveLength(2);
    expect(series[0].key).toBe('sma_2');
    expect(series[0].label).toBe('SMA(2)');
    expect(series[0].color).toBe(DEFAULT_PANEL_COLORS.sma);
    expect(series[0].values).toEqual([
      { trading_date: '2025-01-01', value: null },
      { trading_date: '2025-01-02', value: 1.5 },
    ]);
    expect(series[1].color).toBe(DEFAULT_PANEL_COLORS.ema);
  });

  it('returns no series when overlays are absent', () => {
    expect(buildOverlaySeries(['2025-01-01'], undefined)).toEqual([]);
  });
});
