import { describe, expect, it } from 'vitest';
import { renderWorkspaceLayout } from './renderer';

describe('workspace/renderer', () => {
  describe('renderWorkspaceLayout', () => {
    it('returns panels in column order for 1 column', () => {
      const panels = [
        { panel_id: 'p1', order: 0, span: 1 },
        { panel_id: 'p2', order: 1, span: 1 },
        { panel_id: 'p3', order: 2, span: 1 },
      ];
      const result = renderWorkspaceLayout(panels, 1);
      expect(result.columns).toEqual(1);
      expect(result.columnPanels[0]).toHaveLength(3);
      expect(result.columnPanels[0][0].panel.panel_id).toBe('p1');
      expect(result.columnPanels[0][1].panel.panel_id).toBe('p2');
      expect(result.columnPanels[0][2].panel.panel_id).toBe('p3');
    });

    it('distributes panels across 2 columns', () => {
      const panels = [
        { panel_id: 'p1', order: 0, span: 1 },
        { panel_id: 'p2', order: 1, span: 1 },
        { panel_id: 'p3', order: 2, span: 1 },
        { panel_id: 'p4', order: 3, span: 1 },
      ];
      const result = renderWorkspaceLayout(panels, 2);
      expect(result.columns).toEqual(2);
      // Even-indexed panels go to column 0, odd-indexed to column 1
      expect(result.columnPanels[0]).toHaveLength(2);
      expect(result.columnPanels[1]).toHaveLength(2);
      expect(result.columnPanels[0][0].panel.panel_id).toBe('p1');
      expect(result.columnPanels[0][1].panel.panel_id).toBe('p3');
      expect(result.columnPanels[1][0].panel.panel_id).toBe('p2');
      expect(result.columnPanels[1][1].panel.panel_id).toBe('p4');
    });

    it('handles span=2 panels by placing them in column 0', () => {
      const panels = [
        { panel_id: 'p1', order: 0, span: 2 },
        { panel_id: 'p2', order: 1, span: 1 },
        { panel_id: 'p3', order: 2, span: 1 },
      ];
      const result = renderWorkspaceLayout(panels, 2);
      expect(result.columns).toEqual(2);
      // p1 spans 2, so it's in col 0
      expect(result.columnPanels[0][0].panel.panel_id).toBe('p1');
      // p2 and p3 go to col 1
      expect(result.columnPanels[1][0].panel.panel_id).toBe('p2');
      expect(result.columnPanels[1][1].panel.panel_id).toBe('p3');
    });

    it('preserves panel order within each column', () => {
      const panels = [
        { panel_id: 'a', order: 0, span: 1 },
        { panel_id: 'b', order: 1, span: 1 },
        { panel_id: 'c', order: 2, span: 1 },
        { panel_id: 'd', order: 3, span: 1 },
        { panel_id: 'e', order: 4, span: 1 },
      ];
      const result = renderWorkspaceLayout(panels, 2);
      expect(result.columnPanels[0].map((p) => p.panel.panel_id)).toEqual(['a', 'c', 'e']);
      expect(result.columnPanels[1].map((p) => p.panel.panel_id)).toEqual(['b', 'd']);
    });

    it('returns empty columns for empty panel list', () => {
      const result = renderWorkspaceLayout([], 1);
      expect(result.columns).toEqual(1);
      expect(result.columnPanels).toHaveLength(1);
      expect(result.columnPanels[0]).toEqual([]);
    });
  });
});
