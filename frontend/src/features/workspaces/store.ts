/**
 * Workspace store — localStorage persistence helpers.
 *
 * Provides functions to persist workspace state and panel configuration
 * across browser/app restarts.
 */

import { WORKSPACE_LOCAL_STORAGE_KEY } from './constants';

const VIS_CONFIGS_KEY = 'ws_visualization_configs';

// ── Active workspace id ──────────────────────────────────────────────────────

/**
 * Get the currently active workspace id from localStorage.
 */
export function getActiveWorkspaceId(): string | null {
  try {
    const raw = localStorage.getItem(WORKSPACE_LOCAL_STORAGE_KEY);
    return raw ?? null;
  } catch {
    return null;
  }
}

/**
 * Set the active workspace id in localStorage.
 */
export function setActiveWorkspaceId(wsId: string): void {
  try {
    localStorage.setItem(WORKSPACE_LOCAL_STORAGE_KEY, wsId);
  } catch {
    // localStorage may be unavailable (private mode, etc.)
  }
}

// ── Visualization configs ───────────────────────────────────────────────────

/**
 * Get all saved visualization configs from localStorage.
 */
export function getVisualizationConfigs(): Record<string, unknown> {
  try {
    const raw = localStorage.getItem(VIS_CONFIGS_KEY);
    if (!raw) return {};
    return JSON.parse(raw);
  } catch {
    return {};
  }
}

/**
 * Save a visualization config for a given panel id.
 */
export function saveVisualizationConfig(panelId: string, config: unknown): void {
  try {
    const all = getVisualizationConfigs();
    all[panelId] = config;
    localStorage.setItem(VIS_CONFIGS_KEY, JSON.stringify(all));
  } catch {
    // localStorage may be unavailable
  }
}

/**
 * Delete a visualization config for a given panel id.
 */
export function deleteVisualizationConfig(panelId: string): void {
  try {
    const all = getVisualizationConfigs();
    delete all[panelId];
    localStorage.setItem(VIS_CONFIGS_KEY, JSON.stringify(all));
  } catch {
    // localStorage may be unavailable
  }
}
