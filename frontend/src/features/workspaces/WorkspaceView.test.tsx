import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';

vi.mock('../../visualizations/TimeSeriesChart/TimeSeriesChartView', () => ({
  TimeSeriesChartView: ({ overlays }: { overlays?: { key: string }[] }) => (
    <div data-testid="chart">{(overlays ?? []).map((o) => o.key).join(',')}</div>
  ),
}));

vi.mock('../../api/client', () => ({
  fetchAssets: vi.fn(),
  fetchWorkspaces: vi.fn(),
  fetchWorkspace: vi.fn(),
  createWorkspace: vi.fn(),
  updateWorkspace: vi.fn(),
  deleteWorkspace: vi.fn(),
  fetchVizConfig: vi.fn(),
  createVizConfig: vi.fn(),
  updateVizConfig: vi.fn(),
  deleteVizConfig: vi.fn(),
  fetchIndicators: vi.fn(),
}));

import * as api from '../../api/client';
import { WorkspaceView } from './WorkspaceView';

const m = vi.mocked(api);

const WS = {
  id: 'ws1',
  name: 'My WS',
  description: null,
  schema_version: 1,
  created_at: '',
  updated_at: '',
  layout: {
    schema_version: 1,
    type: 'stack',
    columns: 1,
    panels: [{ panel_id: 'p1', visualization_id: 'v1', order: 0, span: 1, config: {} }],
  },
} as unknown as api.Workspace;

const VIZ = {
  id: 'v1',
  title: 'AAPL',
  kind: 'price_time_series',
  schema_version: 1,
  created_at: '',
  updated_at: '',
  config: {
    schema_version: 1,
    kind: 'price_time_series',
    dataset_id: 'yfinance-eq-ohlcv',
    asset_id: 'yfinance:AAPL',
    date_range: { preset: '1Y', start_date: null, end_date: null },
    overlays: [{ type: 'sma', window: 20 }],
  },
} as unknown as api.VisualizationConfig;

const page = { total: 1, limit: 1000, offset: 0, has_more: false };

beforeEach(() => {
  vi.resetAllMocks();
  localStorage.clear();
  m.fetchAssets.mockResolvedValue({
    assets: [{ asset_id: 'yfinance:MSFT', provider_symbol: 'MSFT', dataset_id: 'yfinance-eq-ohlcv' }],
    pagination: {},
  } as unknown as api.PaginatedAssets);
  m.fetchWorkspaces.mockResolvedValue({ workspaces: [WS], pagination: page });
  m.fetchWorkspace.mockResolvedValue(WS);
  m.fetchVizConfig.mockResolvedValue(VIZ);
  m.fetchIndicators.mockResolvedValue({
    bars: [{ trading_date: '2025-01-02', open: 1, high: 1, low: 1, close: 1, volume: 1 }],
    overlays: { sma_20: [null] },
  } as unknown as api.OHLCVIndicatorResponse);
  m.updateVizConfig.mockResolvedValue(VIZ);
  m.updateWorkspace.mockResolvedValue(WS);
  m.createVizConfig.mockResolvedValue({ ...VIZ, id: 'v2' });
  m.deleteVizConfig.mockResolvedValue(undefined);
});

describe('WorkspaceView', () => {
  it('restores a saved workspace with its panel config and overlays', async () => {
    render(<WorkspaceView />);
    expect(await screen.findByDisplayValue('My WS')).toBeInTheDocument();
    expect(await screen.findByDisplayValue('AAPL')).toBeInTheDocument();
    expect(m.fetchVizConfig).toHaveBeenCalledWith('v1');
    await waitFor(() => expect(screen.getByTestId('chart')).toHaveTextContent('sma_20'));
    expect(m.fetchIndicators).toHaveBeenCalledWith(
      'yfinance:AAPL',
      expect.objectContaining({ overlays: [{ type: 'sma', window: 20 }] }),
    );
  });

  it('adds an EMA overlay, adds a panel, and saves references only', async () => {
    render(<WorkspaceView />);
    await screen.findByDisplayValue('AAPL');

    fireEvent.change(screen.getByLabelText('Overlay type'), { target: { value: 'ema' } });
    fireEvent.change(screen.getByLabelText('Overlay window'), { target: { value: '50' } });
    fireEvent.click(screen.getByText('Add overlay'));

    await waitFor(() =>
      expect(m.fetchIndicators).toHaveBeenLastCalledWith(
        'yfinance:AAPL',
        expect.objectContaining({
          overlays: [
            { type: 'sma', window: 20 },
            { type: 'ema', window: 50 },
          ],
        }),
      ),
    );

    await waitFor(() => expect(screen.getByLabelText('Add panel asset')).toContainHTML('yfinance:MSFT'));
    fireEvent.change(screen.getByLabelText('Add panel asset'), { target: { value: 'yfinance:MSFT' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add panel' }));

    fireEvent.click(screen.getByText('Save workspace'));
    await waitFor(() => expect(m.updateWorkspace).toHaveBeenCalled());

    expect(m.updateVizConfig).toHaveBeenCalledWith(
      'v1',
      'AAPL',
      expect.objectContaining({
        overlays: [
          { type: 'sma', window: 20 },
          { type: 'ema', window: 50 },
        ],
      }),
    );
    expect(m.createVizConfig).toHaveBeenCalledTimes(1);
    const [wsId, body] = m.updateWorkspace.mock.calls[0];
    expect(wsId).toBe('ws1');
    const panels = (body.layout as unknown as { panels: Record<string, unknown>[] }).panels;
    expect(panels.map((p) => p.visualization_id)).toEqual(['v1', 'v2']);
    expect(JSON.stringify(body)).not.toContain('close');
  });

  it('shows the API error message when loading fails', async () => {
    m.fetchWorkspaces.mockRejectedValue(new Error('[INTERNAL_ERROR] boom'));
    render(<WorkspaceView />);
    expect(await screen.findByRole('alert')).toHaveTextContent('[INTERNAL_ERROR] boom');
  });

  it('creates a workspace with a first panel', async () => {
    m.fetchWorkspaces.mockResolvedValue({ workspaces: [], pagination: page });
    m.createWorkspace.mockResolvedValue(WS);
    render(<WorkspaceView />);
    await screen.findByText('No workspaces yet.');
    fireEvent.change(screen.getByLabelText('New workspace name'), { target: { value: 'Fresh' } });
    await waitFor(() => expect(screen.getByLabelText('Create asset')).toContainHTML('yfinance:MSFT'));
    fireEvent.change(screen.getByLabelText('Create asset'), { target: { value: 'yfinance:MSFT' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create' }));
    await waitFor(() => expect(m.createWorkspace).toHaveBeenCalled());
    expect(m.createWorkspace.mock.calls[0][0]).toBe('Fresh');
  });

  it('renames and deletes a workspace', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    m.updateWorkspace.mockResolvedValue({ ...WS, name: 'Renamed' });
    m.deleteWorkspace.mockResolvedValue(undefined);
    render(<WorkspaceView />);
    const input = await screen.findByDisplayValue('My WS');
    fireEvent.change(input, { target: { value: 'Renamed' } });
    fireEvent.click(screen.getByText('Rename'));
    await waitFor(() => expect(m.updateWorkspace).toHaveBeenCalledWith('ws1', { name: 'Renamed' }));

    m.fetchWorkspaces.mockResolvedValue({ workspaces: [], pagination: page });
    fireEvent.click(screen.getByText('Delete workspace'));
    await waitFor(() => expect(m.deleteWorkspace).toHaveBeenCalledWith('ws1'));
    expect(m.deleteVizConfig).toHaveBeenCalledWith('v1');
  });
});
