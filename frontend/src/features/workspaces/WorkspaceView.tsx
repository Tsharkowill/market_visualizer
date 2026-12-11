/**
 * WorkspaceView — create, open, rename, delete, edit and manually save
 * workspaces. Workspaces persist in the backend (SQLite) as layout references
 * to visualization configs; no market data is stored.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import {
  createVizConfig,
  createWorkspace,
  deleteVizConfig,
  deleteWorkspace,
  fetchAssets,
  fetchVizConfig,
  fetchWorkspace,
  fetchWorkspaces,
  updateVizConfig,
  updateWorkspace,
  type AssetInfo,
  type VisualizationConfig,
  type Workspace,
} from '../../api/client';
import { WorkspacePanel } from './WorkspacePanel';
import {
  draftsFromWorkspace,
  newPanelDraft,
  toLayout,
  toVizConfig,
  type PanelDraft,
} from './panelModel';
import { movePanel, sortPanels } from './renderer';
import { getActiveWorkspaceId, setActiveWorkspaceId } from './store';

function AssetPicker({ onPick, label }: { onPick: (assetId: string) => void; label: string }) {
  const [q, setQ] = useState('');
  const [assets, setAssets] = useState<AssetInfo[]>([]);
  const [selected, setSelected] = useState('');

  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(() => {
      fetchAssets({ q: q || null, limit: 50 })
        .then((r) => {
          if (!cancelled) setAssets(r.assets);
        })
        .catch(() => {
          if (!cancelled) setAssets([]);
        });
    }, q ? 200 : 0);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [q]);

  return (
    <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }}>
      <input
        aria-label={`${label} search`}
        placeholder="Search assets…"
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      <select aria-label={`${label} asset`} value={selected} onChange={(e) => setSelected(e.target.value)}>
        <option value="">Select asset…</option>
        {assets.map((a) => (
          <option key={a.asset_id} value={a.asset_id}>
            {a.asset_id}
          </option>
        ))}
      </select>
      <button type="button" disabled={!selected} onClick={() => onPick(selected)}>
        {label}
      </button>
    </span>
  );
}

export function WorkspaceView() {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [active, setActive] = useState<Workspace | null>(null);
  const [name, setName] = useState('');
  const [columns, setColumns] = useState<1 | 2>(1);
  const [panels, setPanels] = useState<PanelDraft[]>([]);
  const [removedVizIds, setRemovedVizIds] = useState<string[]>([]);
  const [dirty, setDirty] = useState(false);
  const [newName, setNewName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const fail = (e: unknown) => setError(e instanceof Error ? e.message : String(e));

  const refreshList = useCallback(async () => {
    const resp = await fetchWorkspaces({ limit: 1000 });
    setWorkspaces(resp.workspaces);
    return resp.workspaces;
  }, []);

  const openRequestIdRef = useRef(0);

  const openWorkspace = useCallback(async (id: string) => {
    const requestId = ++openRequestIdRef.current;
    setError(null);
    setStatus(null);
    const ws = await fetchWorkspace(id);
    if (requestId !== openRequestIdRef.current) return;
    const vizById: Record<string, VisualizationConfig> = {};
    await Promise.all(
      ws.layout.panels.map(async (p) => {
        vizById[p.visualization_id] = await fetchVizConfig(p.visualization_id);
      }),
    );
    if (requestId !== openRequestIdRef.current) return;
    setActive(ws);
    setName(ws.name);
    setColumns(ws.layout.columns === 2 ? 2 : 1);
    setPanels(sortPanels(draftsFromWorkspace(ws.layout, vizById)));
    setRemovedVizIds([]);
    setDirty(false);
    setActiveWorkspaceId(ws.id);
  }, []);

  // Initial load: restore last-opened workspace.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const list = await refreshList();
        if (cancelled) return;
        const stored = getActiveWorkspaceId();
        const target = list.find((w) => w.id === stored) ?? list[0];
        if (target) await openWorkspace(target.id);
      } catch (e) {
        if (!cancelled) fail(e);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [refreshList, openWorkspace]);

  async function handleCreate(assetId: string) {
    if (!newName.trim()) {
      setError('Enter a workspace name first.');
      return;
    }
    setBusy(true);
    setError(null);
    let createdVizId: string | null = null;
    try {
      const draft = newPanelDraft(assetId, 0);
      const viz = await createVizConfig(draft.title, 'price_time_series', toVizConfig(draft));
      createdVizId = viz.id;
      const ws = await createWorkspace(
        newName.trim(),
        toLayout([{ ...draft, visualization_id: viz.id }], 1, {}),
      );
      createdVizId = null;
      setNewName('');
      await refreshList();
      await openWorkspace(ws.id);
    } catch (e) {
      if (createdVizId) {
        await deleteVizConfig(createdVizId).catch(() => {});
      }
      fail(e);
    } finally {
      setBusy(false);
    }
  }

  async function handleRename() {
    if (!active || !name.trim()) return;
    try {
      const ws = await updateWorkspace(active.id, { name: name.trim() });
      setActive(ws);
      await refreshList();
      setStatus('Renamed.');
    } catch (e) {
      fail(e);
    }
  }

  async function handleDelete() {
    if (!active) return;
    if (!window.confirm(`Delete workspace "${active.name}"?`)) return;
    try {
      const vizIds = Array.from(
        new Set([
          ...panels.map((p) => p.visualization_id).filter((v): v is string => !!v),
          ...removedVizIds,
        ]),
      );
      await deleteWorkspace(active.id);
      setActive(null);
      setPanels([]);
      setRemovedVizIds([]);
      setActiveWorkspaceId(null);
      await Promise.allSettled(vizIds.map((v) => deleteVizConfig(v)));
      const list = await refreshList();
      if (list[0]) await openWorkspace(list[0].id);
    } catch (e) {
      fail(e);
    }
  }

  async function handleSave() {
    if (!active) return;
    setBusy(true);
    setError(null);
    setStatus(null);
    const vizIds: Record<string, string> = {};
    try {
      for (const p of panels) {
        if (p.visualization_id) {
          await updateVizConfig(p.visualization_id, p.title, toVizConfig(p));
        } else {
          const viz = await createVizConfig(p.title, 'price_time_series', toVizConfig(p));
          vizIds[p.panel_id] = viz.id;
        }
      }
      if (Object.keys(vizIds).length > 0) {
        setPanels((ps) =>
          ps.map((p) => (vizIds[p.panel_id] ? { ...p, visualization_id: vizIds[p.panel_id] } : p)),
        );
      }
      await updateWorkspace(active.id, { layout: toLayout(panels, columns, vizIds) });
      // Remove orphaned configs only after the layout no longer references them.
      await Promise.allSettled(removedVizIds.map((v) => deleteVizConfig(v)));
      await openWorkspace(active.id);
      setStatus('Saved.');
    } catch (e) {
      if (Object.keys(vizIds).length > 0) {
        setPanels((ps) =>
          ps.map((p) => (vizIds[p.panel_id] ? { ...p, visualization_id: vizIds[p.panel_id] } : p)),
        );
      }
      fail(e);
    } finally {
      setBusy(false);
    }
  }

  function patchPanel(id: string, patch: Partial<PanelDraft>) {
    setPanels((ps) => ps.map((p) => (p.panel_id === id ? { ...p, ...patch } : p)));
    setDirty(true);
  }

  function removePanel(id: string) {
    const target = panels.find((p) => p.panel_id === id);
    if (target?.visualization_id) setRemovedVizIds((r) => [...r, target.visualization_id as string]);
    setPanels((ps) => ps.filter((p) => p.panel_id !== id).map((p, i) => ({ ...p, order: i })));
    setDirty(true);
  }

  return (
    <div style={{ display: 'flex', gap: 16, alignItems: 'flex-start' }}>
      <aside style={{ width: 240, display: 'flex', flexDirection: 'column', gap: 8 }}>
        <h3 style={{ margin: 0 }}>Workspaces</h3>
        {workspaces.length === 0 && <p style={{ fontSize: 13 }}>No workspaces yet.</p>}
        <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
          {workspaces.map((w) => (
            <li key={w.id}>
              <button
                type="button"
                onClick={() => openWorkspace(w.id).catch(fail)}
                style={{ width: '100%', textAlign: 'left', fontWeight: active?.id === w.id ? 700 : 400 }}
              >
                {w.name}
              </button>
            </li>
          ))}
        </ul>
        <fieldset style={{ display: 'flex', flexDirection: 'column', gap: 6 }} disabled={busy}>
          <legend>New workspace</legend>
          <input
            aria-label="New workspace name"
            placeholder="Name"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
          />
          <AssetPicker label="Create" onPick={handleCreate} />
        </fieldset>
      </aside>

      <main style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 12 }}>
        {error && (
          <div role="alert" style={{ color: '#b91c1c' }}>
            {error}
          </div>
        )}
        {status && <div role="status">{status}</div>}
        {!active && <p>Select or create a workspace.</p>}
        {active && (
          <>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              <input aria-label="Workspace name" value={name} onChange={(e) => setName(e.target.value)} />
              <button type="button" onClick={handleRename} disabled={!name.trim() || name === active.name}>
                Rename
              </button>
              <label>
                Columns{' '}
                <select
                  aria-label="Columns"
                  value={columns}
                  onChange={(e) => {
                    setColumns(Number(e.target.value) === 2 ? 2 : 1);
                    setDirty(true);
                  }}
                >
                  <option value={1}>1</option>
                  <option value={2}>2</option>
                </select>
              </label>
              <button type="button" onClick={handleSave} disabled={busy || !dirty}>
                Save workspace
              </button>
              {dirty && <span style={{ fontSize: 12, color: '#b45309' }}>Unsaved changes</span>}
              <button type="button" onClick={handleDelete} style={{ marginLeft: 'auto' }}>
                Delete workspace
              </button>
            </div>

            <div>
              <AssetPicker
                label="Add panel"
                onPick={(assetId) => {
                  setPanels((ps) => [...ps, newPanelDraft(assetId, ps.length)]);
                  setDirty(true);
                }}
              />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`, gap: 12 }}>
              {panels.map((p, i) => (
                <WorkspacePanel
                  key={p.panel_id}
                  panel={p}
                  index={i}
                  count={panels.length}
                  columns={columns}
                  canRemove={panels.length > 1}
                  onChange={(patch) => patchPanel(p.panel_id, patch)}
                  onMove={(d) => {
                    setPanels((ps) => movePanel(ps, i, d));
                    setDirty(true);
                  }}
                  onRemove={() => removePanel(p.panel_id)}
                />
              ))}
            </div>
          </>
        )}
      </main>
    </div>
  );
}
