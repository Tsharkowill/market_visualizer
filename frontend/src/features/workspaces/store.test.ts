import { describe, expect, it, beforeEach } from 'vitest';
import { WORKSPACE_LOCAL_STORAGE_KEY } from './constants';
import { getActiveWorkspaceId, setActiveWorkspaceId } from './store';

describe('workspace/store', () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it('returns null when no active workspace is set', () => {
    expect(getActiveWorkspaceId()).toBeNull();
  });

  it('persists and overwrites the active workspace id', () => {
    setActiveWorkspaceId('ws-123');
    expect(getActiveWorkspaceId()).toBe('ws-123');
    setActiveWorkspaceId('ws-456');
    expect(getActiveWorkspaceId()).toBe('ws-456');
  });

  it('clears the active workspace id with null', () => {
    setActiveWorkspaceId('ws-1');
    setActiveWorkspaceId(null);
    expect(getActiveWorkspaceId()).toBeNull();
  });

  it('uses a stable key and stores nothing else', () => {
    setActiveWorkspaceId('ws-1');
    expect(WORKSPACE_LOCAL_STORAGE_KEY).toBe('active_workspace_id');
    expect(localStorage.length).toBe(1);
  });
});
