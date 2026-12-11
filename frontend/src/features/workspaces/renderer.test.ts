import { describe, expect, it } from 'vitest';
import { effectiveSpan, movePanel, renumber, sortPanels } from './renderer';

const mk = (id: string, order: number, span = 1) => ({ id, order, span });

describe('workspace/renderer', () => {
  it('sorts panels by order', () => {
    const sorted = sortPanels([mk('b', 1), mk('c', 2), mk('a', 0)]);
    expect(sorted.map((p) => p.id)).toEqual(['a', 'b', 'c']);
  });

  it('clamps span to the column count', () => {
    expect(effectiveSpan(2, 1)).toBe(1);
    expect(effectiveSpan(2, 2)).toBe(2);
    expect(effectiveSpan(1, 2)).toBe(1);
  });

  it('renumbers order contiguously', () => {
    expect(renumber([mk('a', 5), mk('b', 9)]).map((p) => p.order)).toEqual([0, 1]);
  });

  it('moves a panel down and up with renumbering', () => {
    const panels = [mk('a', 0), mk('b', 1), mk('c', 2)];
    const down = movePanel(panels, 0, 1);
    expect(down.map((p) => p.id)).toEqual(['b', 'a', 'c']);
    expect(down.map((p) => p.order)).toEqual([0, 1, 2]);
    const up = movePanel(down, 2, -1);
    expect(up.map((p) => p.id)).toEqual(['b', 'c', 'a']);
  });

  it('ignores out-of-range moves', () => {
    const panels = [mk('a', 0), mk('b', 1)];
    expect(movePanel(panels, 0, -1).map((p) => p.id)).toEqual(['a', 'b']);
    expect(movePanel(panels, 1, 1).map((p) => p.id)).toEqual(['a', 'b']);
  });
});
