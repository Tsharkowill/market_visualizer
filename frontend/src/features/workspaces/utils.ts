/**
 * Shared utilities for the workspace feature.
 */

/** Generate a unique panel ID. */
export function generatePanelId(): string {
  return `panel_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
}

/** Default colors for overlay types. */
export const DEFAULT_PANEL_COLORS: Record<string, string> = {
  sma: '#f59e0b', // amber
  ema: '#8b5cf6', // violet
  overlay: '#10b981', // emerald
};

/**
 * Format a date for display.
 */
export function formatDate(dateStr: string): string {
  if (!dateStr) return '';
  try {
    const date = new Date(dateStr + 'T00:00:00');
    return date.toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    });
  } catch {
    return dateStr;
  }
}
