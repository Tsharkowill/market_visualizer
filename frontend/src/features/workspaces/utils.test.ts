import { describe, expect, it } from 'vitest';
import { generatePanelId, formatDate, DEFAULT_PANEL_COLORS } from '../utils';

describe('workspace/utils', () => {
  describe('generatePanelId', () => {
    it('generates a unique panel id with timestamp', () => {
      const id = generatePanelId();
      expect(typeof id).toBe('string');
      expect(id.startsWith('panel-')).toBe(true);
      // Should contain a timestamp
      expect(id.split('-').length).toBeGreaterThanOrEqual(2);
    });

    it('generates different ids on consecutive calls', () => {
      const id1 = generatePanelId();
      const id2 = generatePanelId();
      expect(id1).not.toBe(id2);
    });
  });

  describe('formatDate', () => {
    it('formats a date string as YYYY-MM-DD', () => {
      const result = formatDate(new Date('2024-01-15'));
      expect(result).toBe('2024-01-15');
    });

    it('pads month and day correctly', () => {
      const result = formatDate(new Date('2024-03-05'));
      expect(result).toBe('2024-03-05');
    });
  });

  describe('DEFAULT_PANEL_COLORS', () => {
    it('has SMA and EMA colors defined', () => {
      expect(DEFAULT_PANEL_COLORS).toHaveProperty('sma');
      expect(DEFAULT_PANEL_COLORS).toHaveProperty('ema');
    });

    it('SMA color is amber', () => {
      expect(DEFAULT_PANEL_COLORS.sma).toBe('#f59e0b');
    });

    it('EMA color is violet', () => {
      expect(DEFAULT_PANEL_COLORS.ema).toBe('#8b5cf6');
    });
  });
});
