/**
 * Pure layout helpers for the ordered 1-or-2-column stack.
 *
 * Panels are rendered in `order` sequence into a CSS grid with `columns`
 * tracks; a panel with `span: 2` occupies a full row of a 2-column layout.
 */

export interface LayoutPanelLike {
  order: number;
  span: number;
}

/** Return panels sorted by `order`. */
export function sortPanels<P extends LayoutPanelLike>(panels: P[]): P[] {
  return [...panels].sort((a, b) => a.order - b.order);
}

/** Effective span for a panel given the layout column count. */
export function effectiveSpan(span: number, columns: number): number {
  return Math.min(Math.max(span, 1), columns);
}

/** Rewrite `order` as 0..n-1 following array position. */
export function renumber<P extends LayoutPanelLike>(panels: P[]): P[] {
  return panels.map((p, i) => ({ ...p, order: i }));
}

/** Move the panel at `index` by `delta` positions (clamped); returns renumbered panels. */
export function movePanel<P extends LayoutPanelLike>(panels: P[], index: number, delta: number): P[] {
  const list = sortPanels(panels);
  const target = index + delta;
  if (index < 0 || index >= list.length || target < 0 || target >= list.length) {
    return renumber(list);
  }
  const [item] = list.splice(index, 1);
  list.splice(target, 0, item);
  return renumber(list);
}
