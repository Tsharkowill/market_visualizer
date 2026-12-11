import { describe, expect, it, beforeEach } from 'vitest';
import { WORKSPACE_LOCAL_STORAGE_KEY } from './constants';
import {
  getActiveWorkspaceId,
  setActiveWorkspaceId,
  getVisualizationConfigs,
  saveVisualizationConfig,
} from './store';

describe('workspace/store', () => {
  beforeEach(() => {
    // Clear localStorage before each test
    localStorage.clear();
  });

  describe('active workspace id', () => {
    it('returns null when no active workspace is set', () => {
      expect(getActiveWorkspaceId()).toBeNull();
    });

    it('returns the stored workspace id', () => {
      setActiveWorkspaceId('ws-123');
      expect(getActiveWorkspaceId()).toBe('ws-123');
    });

    it('persists across calls', () => {
      setActiveWorkspaceId('ws-456');
      expect(getActiveWorkspaceId()).toBe('ws-456');
      setActiveWorkspaceId('ws-789');
      expect(getActiveWorkspaceId()).toBe('ws-789');
    });
  });

  describe('localStorage key', () => {
    it('uses a stable key', () => {
      expect(WORKSPACE_LOCAL_STORAGE_KEY).toBe('active_workspace_id');
    });
  });

  describe('visualization configs', () => {
    it('returns empty object when no configs saved', () => {
      expect(getVisualizationConfigs()).toEqual({});
    });

    it('saves and retrieves a config', () => {
      const config = { panel_id: 'panel-1', asset_id: 'yfinance:AAPL' };
      saveVisualizationConfig('panel-1', config);
      const retrieved = getVisualizationConfigs();
      expect(retrieved['panel-1']).toEqual(config);
    });

    it('merges multiple configs', () => {
      saveVisualizationConfig('panel-1', { panel_id: 'panel-1' });
      saveVisualizationConfig('panel-2', { panel_id: 'panel-2' });
      const retrieved = getVisualizationConfigs();
      expect(retrieved['panel-1'].panel_id).toBe('panel-1');
      expect(retrieved['panel-2'].panel_id).toBe('panel-2');
    });

    it('updates existing config', () => {
      saveVisualizationConfig('panel-1', { panel_id: 'panel-1', value: 1 });
      saveVisualizationConfig('panel-1', { panel_id: 'panel-1', value: 2 });
      const retrieved = getVisualizationConfigs();
      expect(retrieved['panel-1'].value).toBe(2);
    });

    it('handles non-string keys gracefully', () => {
      const config = { panel_id: 'panel-numeric' };
      saveVisualizationConfig('123', config);
      const retrieved = getVisualizationConfigs();
      expect(retrieved['123']).toEqual(config);
    });
  });
});
