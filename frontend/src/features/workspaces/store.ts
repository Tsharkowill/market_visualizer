/**
 * Workspace UI preferences in localStorage.
 *
 * Only the id of the last-opened workspace is stored here. Workspaces and
 * visualization configs are persisted by the backend (SQLite).
 */

import { WORKSPACE_LOCAL_STORAGE_KEY } from './constants';

export function getActiveWorkspaceId(): string | null {
  try {
    return localStorage.getItem(WORKSPACE_LOCAL_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setActiveWorkspaceId(wsId: string | null): void {
  try {
    if (wsId === null) localStorage.removeItem(WORKSPACE_LOCAL_STORAGE_KEY);
    else localStorage.setItem(WORKSPACE_LOCAL_STORAGE_KEY, wsId);
  } catch {
    // localStorage may be unavailable (private mode, etc.)
  }
}
